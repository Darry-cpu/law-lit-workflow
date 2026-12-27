# -*- coding: utf-8 -*-
"""知网论文 PDF/CAJ 下载工具（撞码即停、单批/单日硬上限与全局限速、精准状态分类、清单断点续下、可选 CDP）。

特性：
1. 官方域名白名单校验：仅放行知网官方域名（kns.cnki.net 及 *.cnki.net）带 v 参数的摘要页。
2. 精准状态分类：区分 `success`、`auth_required`（含 CARSI/SSO/fsso 重定向与未登录标记）、
   `captcha_blocked`（腾讯滑块可见性 + 可见安全验证文案）、`rate_limited`（频控文案）、
   `permission_denied`（权限不足/未订购/付费跳转）、`no_download_button`（无对应下载按钮）、
   `caj_only`、`download_failed`、`invalid_page`、`batch_limit_reached`、`daily_limit_reached`、
   `skipped_after_block`，并对落地 PDF 做 `%PDF-` 文件头与非空校验。
3. 撞码/频控/未登录整批立即停止：遇到第一篇 `captcha_blocked`、`rate_limited` 或 `auth_required`
   立刻停止本批剩余下载，绝不继续请求后续篇目，也绝不切多浏览器反复重试；默认不自动弹出桌面标签页。
4. 双重硬刹车与全局限速：默认单批硬上限 500 篇（`CNKI_BATCH_LIMIT` / `--batch-limit`）、单日硬上限
   3000 次（`CNKI_DAILY_LIMIT` / `--daily-limit`，达 100 次软提醒），配合进程内全局共享限速器控频。
5. 清单与断点续下：每次自动在保存目录写出 `download_manifest.json`，有未完成项时生成
   `failed_urls.txt`，可直接 `--file failed_urls.txt` 续下。

用法：
    python download.py --file urls.txt --out "<本次任务子文件夹>"
    python download.py --file "<任务子文件夹>/failed_urls.txt" --out "<任务子文件夹>"
    python download.py --file urls.txt --browser msedge --format auto
    python download.py --file urls.txt --cdp-url http://127.0.0.1:9222 --out "<目标目录>"
    python download.py --list-browsers
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ABSTRACT_RE = re.compile(r"(?:^|/)kcms2/article/abstract\?(?:[^#]*&)?v=[^&#]+", re.I)
CNKI_ALLOWED_DOMAINS = ("kns.cnki.net", "cnki.net")
MANIFEST_SCHEMA = "cnki-dl.manifest.v1"
QUOTA_SCHEMA = "cnki-search-dl.quota.v1"
DEFAULT_WARNING_THRESHOLD = 100
DEFAULT_BATCH_LIMIT = 500
DEFAULT_DAILY_LIMIT = 3000
DEFAULT_RATE_LIMIT_RPS = 1.0
DEFAULT_DESKTOP_OPEN_MAX_TABS = 5
DEFAULT_DESKTOP_OPEN_INTERVAL = 0.5
_PROFILE_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_LOCK_TIMEOUT_SECONDS = 3.0
_STALE_LOCK_SECONDS = 30.0

PROFILE_FILES = [
    "Local State",
    "Default/Network/Cookies",
    "Default/Preferences",
    "Last Version",
]
PDF_SELECTORS = [
    "#pdfDown",
    ".btn-dlpdf a",
    "text=PDF下载",
    "text=PDF 下载",
    "a:has-text('PDF下载')",
]
CAJ_SELECTORS = [
    "#cajDown",
    ".btn-dlcaj a",
    "text=CAJ下载",
    "text=CAJ 下载",
    "a:has-text('CAJ下载')",
]
CAPTCHA_TITLE_KEYWORDS = ("安全验证", "验证码", "滑块", "人机验证")
RATE_LIMIT_TITLE_KEYWORDS = ("访问过于频繁", "操作过于频繁", "访问受限", "请求过于频繁", "下载频率过高")
RISK_KEYWORDS = CAPTCHA_TITLE_KEYWORDS + RATE_LIMIT_TITLE_KEYWORDS
VISIBLE_CAPTCHA_MARKERS = (
    "请完成安全验证",
    "拖动下方拼图完成验证",
    "拖动滑块",
    "人机验证",
    "请点击下方图片完成验证",
)
VISIBLE_RATE_LIMIT_MARKERS = (
    "访问过于频繁",
    "操作过于频繁",
    "请求过于频繁",
    "访问受限",
    "下载过于频繁",
    "下载频率过高",
)
VISIBLE_VERIFICATION_MARKERS = VISIBLE_CAPTCHA_MARKERS + VISIBLE_RATE_LIMIT_MARKERS
VISIBLE_PERMISSION_MARKERS = (
    "无下载权限",
    "没有下载权限",
    "权限不足",
    "不在订购范围内",
    "机构未订购",
    "该机构未购买",
    "未购买该库",
    "余额不足",
    "请充值",
    "付费下载",
    "IP不在授权范围",
    "仅限校内",
)
AUTH_REDIRECT_HOSTS = ("fsso.cnki.net", "login.cnki.net", "passport.cnki.net", "carsi.edu.cn")
AUTH_REDIRECT_PATH_HINTS = ("/idp/", "/sso/", "/cas/login", "/shibboleth", "/oauth/authorize", "/login/login")
PAYMENT_REDIRECT_HOSTS = ("pay.cnki.net", "cashier.cnki.net", "order.cnki.net")
PAYMENT_REDIRECT_PATH_HINTS = ("/pay/", "/orderpay", "/recharge", "/purchase")


class RiskControlError(RuntimeError):
    """命中知网安全验证/滑块验证码时抛出，触发整批立即停止。"""


class RateLimitError(RuntimeError):
    """命中知网频控/访问受限时抛出，触发整批立即停止。"""


class NotLoggedInError(RuntimeError):
    """检测到未登录标记或 CARSI/SSO 认证跳转时抛出，触发整批立即停止。"""


class PermissionDeniedError(RuntimeError):
    """检测到机构未订购、权限不足或跳转付费/充值页时抛出（单独分类，不按验证码处理）。"""


class NoDownloadButtonError(RuntimeError):
    """页面正常且已登录，但无对应格式的下载按钮时抛出（单独分类，不按验证码处理）。"""


class CajOnlyError(RuntimeError):
    """文献在知网仅提供 CAJ 格式而无 PDF 下载按钮时抛出。"""


class DownloadFailedError(RuntimeError):
    """点击下载按钮后超时或未能落地，且非验证码/频控/未登录/权限不足原因时抛出。"""


class _GlobalRateLimiter:
    """进程内全局共享限速器（单调时钟 + 线程锁）。"""

    def __init__(self, rps: float = DEFAULT_RATE_LIMIT_RPS) -> None:
        self._min_interval = 1.0 / max(0.01, float(rps))
        self._lock = threading.Lock()
        self._last_ts: float | None = None

    def acquire(self) -> float:
        with self._lock:
            now = time.monotonic()
            slept = 0.0
            if self._last_ts is not None:
                elapsed = now - self._last_ts
                if elapsed < self._min_interval:
                    wait_s = self._min_interval - elapsed
                    time.sleep(wait_s)
                    slept = wait_s
                    now = time.monotonic()
            self._last_ts = now
            return slept


def _resolve_rps() -> float:
    raw = (os.environ.get("CNKI_RATE_LIMIT_RPS") or "").strip()
    if not raw:
        return DEFAULT_RATE_LIMIT_RPS
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_RATE_LIMIT_RPS
    except ValueError:
        return DEFAULT_RATE_LIMIT_RPS


_SHARED_RATE_LIMITER = _GlobalRateLimiter(_resolve_rps())


def acquire_rate_limit() -> float:
    return _SHARED_RATE_LIMITER.acquire()


@dataclass
class DownloadRecord:
    url: str
    status: str
    path: str = ""
    size_bytes: int = 0
    engine: str = ""
    error: str = ""
    retryable: bool = False

    def to_manifest_item(self) -> dict[str, object]:
        data = asdict(self)
        data.pop("retryable", None)
        return data


@dataclass(frozen=True)
class QuotaDecision:
    allowed: bool
    date: str
    used: int
    warning_threshold: int | None
    daily_limit: int | None
    warning_reached: bool
    remaining: int | None
    reason: str = ""


def get_cnki_home() -> Path:
    return Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))


def get_default_out_dir() -> Path:
    return Path(os.environ.get("CNKI_DL_OUT") or (Path.home() / "Downloads" / "知网文献"))


def resolve_profile_dir(profile_name: str | None = None) -> Path:
    """动态解析知网浏览器档案目录（尊重 CNKI_MCP_HOME 与 profiles/config.json）。"""
    home_dir = get_cnki_home()
    profiles_dir = home_dir / "profiles"
    if profile_name and _PROFILE_NAME_RE.match(profile_name.strip()):
        return profiles_dir / profile_name.strip()

    cfg_path = profiles_dir / "config.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            configured = data.get("default_profile")
            if isinstance(configured, str) and _PROFILE_NAME_RE.match(configured):
                return profiles_dir / configured
        except (OSError, json.JSONDecodeError):
            pass

    if profiles_dir.is_dir():
        dirs = sorted(p.name for p in profiles_dir.iterdir() if p.is_dir() and _PROFILE_NAME_RE.match(p.name))
        if "default" in dirs:
            return profiles_dir / "default"
        if dirs:
            return profiles_dir / dirs[0]
    return profiles_dir / "default"


def is_valid_cnki_url(url: str) -> bool:
    """校验链接必须属于知网官方域名（kns.cnki.net 及 *.cnki.net 官方子域名）且为带 v 参数的摘要页。"""
    try:
        parsed = urlparse((url or "").strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    domain_ok = (host in CNKI_ALLOWED_DOMAINS) or host.endswith(".cnki.net")
    if not domain_ok:
        return False
    path_and_query = f"{parsed.path}?{parsed.query}" if parsed.query else parsed.path
    return bool(ABSTRACT_RE.search(path_and_query))


def is_auth_redirect_url(url: str) -> bool:
    """判断页面是否被重定向到知网登录页、fsso 或高校 CARSI/SSO 统一身份认证页。"""
    try:
        parsed = urlparse((url or "").strip())
    except ValueError:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    path = (parsed.path or "").lower()
    if any(host == h or host.endswith(f".{h}") for h in AUTH_REDIRECT_HOSTS):
        return True
    if any(hint in path for hint in AUTH_REDIRECT_PATH_HINTS):
        return True
    return False


def is_payment_redirect_url(url: str) -> bool:
    """判断页面是否跳转到知网付费/充值/无权限购买页。"""
    try:
        parsed = urlparse((url or "").strip())
    except ValueError:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    path = (parsed.path or "").lower()
    if any(host == h or host.endswith(f".{h}") for h in PAYMENT_REDIRECT_HOSTS):
        return True
    if any(hint in path for hint in PAYMENT_REDIRECT_PATH_HINTS):
        return True
    return False


def _parse_positive_int_env(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val > 0 else default
    except ValueError:
        return default


def resolve_batch_limit(override: int | None = None) -> int:
    """解析单批下载硬上限（默认 500 篇）。"""
    if override is not None:
        if override <= 0:
            raise ValueError(f"batch_limit must be >= 1, got {override}")
        return override
    return _parse_positive_int_env("CNKI_BATCH_LIMIT", DEFAULT_BATCH_LIMIT)


def resolve_daily_limit(override: int | None = None) -> int:
    """解析单日下载硬上限（默认 3000 次）。"""
    if override is not None:
        if override <= 0:
            raise ValueError(f"daily_limit must be >= 1, got {override}")
        return override
    return _parse_positive_int_env("CNKI_DAILY_LIMIT", DEFAULT_DAILY_LIMIT)


def get_today_quota_usage() -> tuple[str, int, int, int]:
    """返回 `(今日日期, 今日下载尝试次数, 软提醒阈值, 单日硬上限)`（只读）。"""
    today = datetime.date.today().isoformat()
    qpath = get_cnki_home() / "download_quota.json"
    used = 0
    if qpath.is_file():
        try:
            data = json.loads(qpath.read_text(encoding="utf-8"))
            entry = (data.get("days") or {}).get(today) if isinstance(data, dict) else None
            if isinstance(entry, dict) and isinstance(entry.get("attempts"), int) and entry["attempts"] >= 0:
                used = entry["attempts"]
        except (OSError, json.JSONDecodeError):
            pass
    warn_th = _parse_positive_int_env("CNKI_DAILY_WARN", DEFAULT_WARNING_THRESHOLD)
    hard_lim = resolve_daily_limit()
    return today, used, warn_th, hard_lim


@contextmanager
def _quota_lock(quota_path: Path):
    lock_path = quota_path.with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
    acquired = False
    try:
        while True:
            try:
                fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, f"{os.getpid()}\n".encode("ascii"))
                finally:
                    os.close(fd)
                acquired = True
                break
            except FileExistsError:
                try:
                    if time.time() - lock_path.stat().st_mtime > _STALE_LOCK_SECONDS:
                        lock_path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.02)
            except OSError:
                break
        yield acquired
    finally:
        if acquired:
            lock_path.unlink(missing_ok=True)


def check_and_record_attempt(
    *,
    daily_limit: int | None = None,
) -> QuotaDecision:
    """检查单日硬上限（默认 3000）并原子记录一次本地下载尝试。"""
    today = datetime.date.today().isoformat()
    qpath = get_cnki_home() / "download_quota.json"
    eff_warn = _parse_positive_int_env("CNKI_DAILY_WARN", DEFAULT_WARNING_THRESHOLD)
    eff_limit = resolve_daily_limit(daily_limit)

    with _quota_lock(qpath):
        data: dict = {"schema": QUOTA_SCHEMA, "days": {}}
        if qpath.is_file():
            try:
                loaded = json.loads(qpath.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("days"), dict):
                    data = loaded
            except (OSError, json.JSONDecodeError):
                pass
        days = data.setdefault("days", {})
        entry = days.get(today)
        used = int(entry.get("attempts", 0)) if isinstance(entry, dict) else 0

        if used >= eff_limit:
            return QuotaDecision(
                allowed=False,
                date=today,
                used=used,
                warning_threshold=eff_warn,
                daily_limit=eff_limit,
                warning_reached=(used >= eff_warn),
                remaining=0,
                reason=f"已达到本地单日下载硬上限（{used}/{eff_limit}），为避免触发知网会员协议风控/账号冻结已自动停止。",
            )

        new_used = used + 1
        days[today] = {"attempts": new_used, "updated_at": datetime.datetime.now().isoformat(timespec="seconds")}
        if len(days) > 30:
            keep = sorted(days.keys())[-30:]
            data = {"schema": QUOTA_SCHEMA, "days": {k: days[k] for k in keep}}

        tmp = qpath.with_name(f"{qpath.name}.tmp-{os.getpid()}-{threading.get_ident()}")
        try:
            qpath.parent.mkdir(parents=True, exist_ok=True)
            with tmp.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, qpath)
        except OSError:
            return QuotaDecision(
                allowed=False,
                date=today,
                used=used,
                warning_threshold=eff_warn,
                daily_limit=eff_limit,
                warning_reached=False,
                remaining=0,
                reason=f"无法写入本地下载计数账本（{qpath}），按硬上限保护策略已安全中止。",
            )
        finally:
            tmp.unlink(missing_ok=True)

    return QuotaDecision(
        allowed=True,
        date=today,
        used=new_used,
        warning_threshold=eff_warn,
        daily_limit=eff_limit,
        warning_reached=(new_used >= eff_warn),
        remaining=max(0, eff_limit - new_used),
    )


def _browser_dir_candidates() -> list[Path]:
    cands: list[Path] = []
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            cands.append(Path(local_app) / "ms-playwright")
        cands.append(Path.home() / "AppData" / "Local" / "ms-playwright")
        for drv in "CDEFG":
            cands.append(Path(f"{drv}:/ms-playwright"))
    elif sys.platform == "darwin":
        cands.append(Path.home() / "Library" / "Caches" / "ms-playwright")
    else:
        xdg = os.environ.get("XDG_CACHE_HOME")
        if xdg:
            cands.append(Path(xdg) / "ms-playwright")
        cands.append(Path.home() / ".cache" / "ms-playwright")
    return cands


def _expected_chromium_revision() -> str | None:
    """从当前已安装的 playwright 包内读取 browsers.json，获取其精确期望的 chromium 版本号。"""
    try:
        import playwright

        pw_root = Path(playwright.__file__).resolve().parent
        bjson = pw_root / "driver" / "package" / "browsers.json"
        if bjson.is_file():
            data = json.loads(bjson.read_text(encoding="utf-8"))
            for item in data.get("browsers", []):
                if item.get("name") == "chromium" and item.get("revision"):
                    return str(item["revision"])
    except Exception:  # noqa: BLE001
        pass
    return None


def diagnose_playwright_browsers() -> dict[str, Any]:
    """诊断 Playwright 期望的 Chromium 修订号与本机各缓存目录的匹配/错位情况。"""
    expected_rev = _expected_chromium_revision()
    expected_dir_name = f"chromium-{expected_rev}" if expected_rev else None
    env_val = (os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()

    seen: set[str] = set()
    all_bases: list[Path] = []
    if env_val:
        p = Path(env_val)
        seen.add(str(p).lower())
        all_bases.append(p)
    for base in _browser_dir_candidates():
        key = str(base).lower()
        if key not in seen:
            seen.add(key)
            all_bases.append(base)

    matched_dir: Path | None = None
    mismatched_caches: list[tuple[Path, list[str]]] = []
    for base in all_bases:
        try:
            if not base.is_dir():
                continue
            revs = sorted(p.name for p in base.glob("chromium-*") if p.is_dir())
            if expected_dir_name:
                if (base / expected_dir_name).is_dir():
                    if matched_dir is None:
                        matched_dir = base
                elif revs:
                    mismatched_caches.append((base, revs))
            elif revs and matched_dir is None:
                matched_dir = base
        except OSError:
            continue

    return {
        "expected_revision": expected_rev,
        "env_path": env_val or None,
        "matched_dir": matched_dir,
        "mismatched_caches": mismatched_caches,
    }


def _find_playwright_python() -> Path | None:
    """扫描本机已安装 playwright 的 Python 解释器（覆盖 cnki-venv / uv tools / PATH 中知网 CLI 同级环境 / ~/.cnki-mcp）。"""
    rel_py = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    roots: list[Path] = []
    if os.environ.get("CNKI_MCP_VENV"):
        roots.append(Path(os.environ["CNKI_MCP_VENV"]))
    roots.append(Path.home() / ".law-lit-workflow" / "cnki-venv")

    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / "uv" / "tools" / "cnki-search-dl-mcp")
        roots.append(Path(appdata) / "uv" / "tools" / "cnki-mcp")
    roots.append(Path.home() / ".local" / "share" / "uv" / "tools" / "cnki-search-dl-mcp")
    roots.append(Path.home() / ".local" / "share" / "uv" / "tools" / "cnki-mcp")
    roots.append(Path.home() / ".cnki-mcp")
    roots.append(Path.home() / ".cnki-mcp" / ".venv")
    roots.append(Path.home() / ".cnki-mcp" / "venv")

    for cli_name in ("cnki-search-dl-mcp", "cnki-mcp"):
        hit = shutil.which(cli_name)
        if hit:
            exe_p = Path(hit).resolve()
            if exe_p.parent.name.lower() in ("scripts", "bin"):
                roots.append(exe_p.parent.parent)

    cur_exe = str(Path(sys.executable).resolve()).lower()
    seen: set[str] = set()
    for root in roots:
        py = root / rel_py
        try:
            if not py.is_file():
                continue
            key = str(py.resolve()).lower()
            if key == cur_exe or key in seen:
                continue
            seen.add(key)
            # 快速确认该虚拟环境确实安装了 playwright 包
            has_pw = (root / "Lib" / "site-packages" / "playwright").is_dir() or any(
                (root / "lib").glob("python*/site-packages/playwright")
            )
            if has_pw:
                return py
        except OSError:
            continue
    return None


def ensure_browser_path() -> Path | None:
    """回填 PLAYWRIGHT_BROWSERS_PATH：精确匹配当前 playwright 期望的 chromium-<rev> 目录。"""
    expected_rev = _expected_chromium_revision()
    expected_dir_name = f"chromium-{expected_rev}" if expected_rev else None

    env_val = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_val and Path(env_val).exists():
        env_p = Path(env_val)
        if not expected_dir_name or (env_p / expected_dir_name).is_dir():
            return env_p

    cands = _browser_dir_candidates()
    if expected_dir_name:
        for base in cands:
            try:
                if (base / expected_dir_name).is_dir():
                    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base)
                    return base
            except OSError:
                continue
        return None

    for base in cands:
        try:
            if base.is_dir() and any(base.glob("chromium-*")):
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base)
                return base
        except OSError:
            continue
    return None


def _winreg_app_path(exe_name: str) -> Path | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                key_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}"
                with winreg.OpenKey(hive, key_path) as k:
                    val, _ = winreg.QueryValueEx(k, None)
                    if val and Path(val).is_file():
                        return Path(val)
            except OSError:
                continue
    except Exception:  # noqa: BLE001
        pass
    return None


def detect_desktop_browsers() -> dict[str, Path]:
    """动态探测本机已安装的桌面现有浏览器（支持 Windows / macOS / Linux）。"""
    found: dict[str, Path] = {}
    pf = os.environ.get("PROGRAMFILES")
    pf86 = os.environ.get("PROGRAMFILES(X86)")
    local_app = os.environ.get("LOCALAPPDATA")

    mac_edge = Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
    mac_chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    mac_firefox = Path("/Applications/Firefox.app/Contents/MacOS/firefox")

    specs = [
        (
            "msedge",
            ["msedge", "microsoft-edge", "microsoft-edge-stable"],
            "msedge.exe",
            [
                *(
                    Path(p) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
                    for p in (pf86, pf, local_app)
                    if p
                ),
                mac_edge,
            ],
        ),
        (
            "chrome",
            ["chrome", "google-chrome", "google-chrome-stable", "chromium"],
            "chrome.exe",
            [
                *(
                    Path(p) / "Google" / "Chrome" / "Application" / "chrome.exe"
                    for p in (pf, pf86, local_app)
                    if p
                ),
                mac_chrome,
            ],
        ),
        (
            "firefox",
            ["firefox"],
            "firefox.exe",
            [
                *(
                    Path(p) / "Mozilla Firefox" / "firefox.exe"
                    for p in (pf, pf86, local_app)
                    if p
                ),
                mac_firefox,
            ],
        ),
    ]

    for key, which_names, reg_exe, rel_paths in specs:
        picked: Path | None = None
        for w in which_names:
            hit = shutil.which(w)
            if hit and Path(hit).is_file():
                picked = Path(hit)
                break
        if picked is None:
            picked = _winreg_app_path(reg_exe)
        if picked is None:
            for p in rel_paths:
                if p.is_file():
                    picked = p
                    break
        if picked is not None:
            found[key] = picked
    return found


def build_browser_plan(
    preferred: str,
    browser_exe: str | None = None,
    desktop_browsers: dict[str, Path] | None = None,
    has_playwright_chromium: bool = True,
    cdp_url: str | None = None,
) -> list[dict]:
    """构建有序浏览器尝试链：支持 CDP 直连，不锁死 Playwright 内置浏览器，遇风控依次切换桌面浏览器。"""
    if cdp_url:
        return [{"name": f"CDP 现有浏览器({cdp_url})", "kind": "cdp", "value": cdp_url}]

    desktop = desktop_browsers if desktop_browsers is not None else detect_desktop_browsers()
    pref = (preferred or "auto").strip().lower()
    plan: list[dict] = []

    if browser_exe:
        plan.append({"name": f"自定义桌面浏览器({Path(browser_exe).name})", "kind": "exe", "value": browser_exe})
        return plan

    if pref == "system":
        plan.append({"name": "系统默认桌面浏览器", "kind": "system", "value": None})
        return plan

    def add_channel(ch: str) -> None:
        if ch in desktop and not any(x["kind"] == "channel" and x["value"] == ch for x in plan):
            plan.append({"name": f"桌面 {ch}", "kind": "channel", "value": ch})

    def add_pw() -> None:
        if has_playwright_chromium and not any(x["kind"] == "playwright" for x in plan):
            plan.append({"name": "Playwright 内置 Chromium", "kind": "playwright", "value": None})

    if pref in ("msedge", "edge"):
        add_channel("msedge")
        add_channel("chrome")
        add_pw()
    elif pref == "chrome":
        add_channel("chrome")
        add_channel("msedge")
        add_pw()
    elif pref == "playwright":
        add_pw()
        add_channel("msedge")
        add_channel("chrome")
    else:
        add_pw()
        add_channel("msedge")
        add_channel("chrome")

    return plan


def open_urls_in_desktop_browser(
    urls: list[str],
    desktop_browsers: dict[str, Path] | None = None,
    preferred: str = "auto",
    *,
    max_tabs: int = DEFAULT_DESKTOP_OPEN_MAX_TABS,
    interval: float = DEFAULT_DESKTOP_OPEN_INTERVAL,
) -> str:
    """显式开启 `--open-in-desktop` 时的桌面浏览器辅助打开：限制最多打开 `max_tabs` 个标签页并带间隔。"""
    desktop = desktop_browsers if desktop_browsers is not None else detect_desktop_browsers()
    chosen_key: str | None = None
    order = ["msedge", "chrome", "firefox"]
    if preferred in desktop:
        order = [preferred] + [k for k in order if k != preferred]
    for k in order:
        if k in desktop:
            chosen_key = k
            break

    safe_limit = max(1, int(max_tabs))
    to_open = urls[:safe_limit]
    safe_interval = max(0.0, float(interval))

    if chosen_key:
        exe = str(desktop[chosen_key])
        for idx, u in enumerate(to_open):
            subprocess.Popen([exe, u], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if idx + 1 < len(to_open) and safe_interval > 0:
                time.sleep(safe_interval)
        extra = f"（已限制仅打开前 {len(to_open)}/{len(urls)} 条）" if len(urls) > len(to_open) else ""
        return f"桌面 {chosen_key}（{exe}）{extra}"

    for idx, u in enumerate(to_open):
        webbrowser.open_new_tab(u)
        if idx + 1 < len(to_open) and safe_interval > 0:
            time.sleep(safe_interval)
    extra = f"（已限制仅打开前 {len(to_open)}/{len(urls)} 条）" if len(urls) > len(to_open) else ""
    return f"系统默认桌面浏览器{extra}"


def _copy_locked_tolerant(src: Path, dst: Path, attempts: int = 3) -> bool:
    for i in range(attempts):
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            return True
        except OSError:
            time.sleep(0.5 * (i + 1))
    return False


def _sqlite_hotcopy(src: Path, dst: Path, attempts: int = 3) -> bool:
    uri = f"file:{src.as_posix()}?mode=ro&immutable=1"
    for i in range(attempts):
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                dst.unlink()
            src_conn = sqlite3.connect(uri, uri=True, timeout=5)
            try:
                dst_conn = sqlite3.connect(str(dst))
                try:
                    with dst_conn:
                        src_conn.backup(dst_conn)
                finally:
                    dst_conn.close()
            finally:
                src_conn.close()
            return True
        except Exception:  # noqa: BLE001
            time.sleep(0.5 * (i + 1))
    return False


def is_profile_in_use(profile_dir: Path | None = None) -> bool:
    """统一探测 Chromium 档案单例锁（lockfile / SingletonLock）与 Cookies 写锁。"""
    target = profile_dir or resolve_profile_dir()
    singleton_unix = target / "SingletonLock"
    if sys.platform != "win32" and (singleton_unix.is_symlink() or singleton_unix.exists()):
        return True

    for rel in ("lockfile", "Default/Network/Cookies"):
        probe = target / rel
        if probe.exists():
            try:
                with open(probe, "r+b"):
                    pass
            except OSError:
                return True
    return False


def prepare_profile(profile_dir: Path | None = None) -> tuple[Path, list[str]]:
    target = profile_dir or resolve_profile_dir()
    tmp = Path(tempfile.mkdtemp(prefix="cnki_dl_"))
    failed: list[str] = []
    if not target.exists():
        return tmp, ["<档案目录不存在>" + str(target)]
    for rel in PROFILE_FILES:
        src = target / rel
        if not src.exists():
            continue
        dst = tmp / rel
        if rel.endswith("Cookies"):
            ok = _copy_locked_tolerant(src, dst) or _sqlite_hotcopy(src, dst)
        else:
            ok = _copy_locked_tolerant(src, dst)
        if not ok:
            failed.append(rel)
    return tmp, failed


def _safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*“”‘’]', "_", name).strip() or "未命名"


def validate_downloaded_file(path: Path) -> None:
    """校验落地文件非空且 PDF 文件头为真实 %PDF-（精准区分验证/频控/未登录/权限不足 HTML 伪装）。"""
    if not path.is_file() or path.stat().st_size == 0:
        path.unlink(missing_ok=True)
        raise RiskControlError("下载落地文件为空（0 字节），可能触发了知网拦截。")

    sample = path.read_bytes()[:4096]
    head = sample[:64]
    if path.suffix.lower() == ".pdf" and not head.startswith(b"%PDF-"):
        head_lower = head.lstrip().lower()
        path.unlink(missing_ok=True)
        if head_lower.startswith((b"<!doctype", b"<html", b"<script")):
            text = sample.decode("utf-8", errors="ignore")
            if any(k in text for k in VISIBLE_RATE_LIMIT_MARKERS):
                raise RateLimitError("下载返回了频控提示 HTML 页面而非真实 PDF。")
            if any(k in text for k in VISIBLE_PERMISSION_MARKERS):
                raise PermissionDeniedError("下载返回了权限不足/付费提示 HTML 页面而非真实 PDF。")
            if any(k in text for k in ("登录", "fsso", "CARSI", "统一身份认证")):
                raise NotLoggedInError("下载返回了登录认证 HTML 页面而非真实 PDF，请先完成机构登录。")
            raise RiskControlError("下载返回了 HTML 页面而非真实 PDF（可能命中安全验证/验证码）。")
        raise DownloadFailedError("下载文件头不是合法 %PDF- 格式，已自动清理无效文件。")


_JS_IS_VISUALLY_ON_SCREEN = """
const isVisuallyOnScreen = (el) => {
    if (!el || el.nodeType !== 1) return false;
    const vw = window.innerWidth || document.documentElement.clientWidth || 1280;
    const vh = window.innerHeight || document.documentElement.clientHeight || 800;
    const r = el.getBoundingClientRect();
    if (!r || r.width <= 0 || r.height <= 0) return false;
    if (r.bottom <= 0 || r.right <= 0 || r.top >= vh || r.left >= vw) return false;
    if (r.top < -5000 || r.left < -5000) return false;
    let cur = el;
    while (cur && cur.nodeType === 1) {
        const st = window.getComputedStyle(cur);
        if (!st) break;
        if (st.display === 'none' || st.visibility === 'hidden' || st.visibility === 'collapse') {
            return false;
        }
        const op = parseFloat(st.opacity);
        if (!Number.isNaN(op) && op <= 0.01) {
            return false;
        }
        const cr = cur.getBoundingClientRect();
        if (cr && (cr.top < -5000 || cr.left < -5000)) {
            return false;
        }
        if ((st.overflow === 'hidden' || st.overflowY === 'hidden' || st.overflow === 'clip') && cr && (cr.width <= 0 || cr.height <= 0)) {
            return false;
        }
        cur = cur.parentElement;
    }
    return true;
};
"""


def _has_visible_markers(page, markers: tuple[str, ...]) -> bool:
    """统一基于视口相交 + 祖先 opacity/display/visibility 判定文案是否真实可见（杜绝离屏/opacity:0 隐藏模板误报）。"""
    if not markers:
        return False
    try:
        return bool(
            page.evaluate(
                f"""(markers) => {{
                    {_JS_IS_VISUALLY_ON_SCREEN}
                    if (!document.body) return false;
                    const skipTags = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE']);
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    let node;
                    while ((node = walker.nextNode())) {{
                        const txt = (node.nodeValue || '').trim();
                        if (!txt) continue;
                        const parent = node.parentElement;
                        if (!parent || skipTags.has(parent.tagName)) continue;
                        if (!markers.some((m) => txt.includes(m))) continue;
                        if (isVisuallyOnScreen(parent)) return true;
                    }}
                    return false;
                }}""",
                list(markers),
            )
        )
    except Exception:  # noqa: BLE001
        return False


def has_visible_tencent_captcha(page) -> bool:
    """使用与文案判定完全一致的视口相交 + 祖先 opacity 标准检测腾讯滑块验证码是否真实显示在屏幕上。"""
    try:
        return bool(
            page.evaluate(
                f"""() => {{
                    {_JS_IS_VISUALLY_ON_SCREEN}
                    const cap = document.querySelector('#tcaptcha_transform_dy');
                    return isVisuallyOnScreen(cap);
                }}"""
            )
        )
    except Exception:  # noqa: BLE001
        return False


def has_visible_captcha_text(page) -> bool:
    return _has_visible_markers(page, VISIBLE_CAPTCHA_MARKERS)


def has_visible_rate_limit_text(page) -> bool:
    return _has_visible_markers(page, VISIBLE_RATE_LIMIT_MARKERS)


def has_visible_permission_denied(page) -> bool:
    return _has_visible_markers(page, VISIBLE_PERMISSION_MARKERS)


def has_visible_verification_text(page) -> bool:
    """仅检测实际可见的验证/频控文案，避免隐藏验证码 DOM 误报。"""
    return has_visible_captcha_text(page) or has_visible_rate_limit_text(page)


def is_not_logged_in(page) -> bool:
    """检测知网详情页是否明确标注未登录状态。"""
    try:
        return bool(
            page.evaluate(
                """() => !!(
                    document.querySelector('.downloadlink.icon-notlogged')
                    || document.querySelector('[class*="notlogged"]')
                )"""
            )
        )
    except Exception:  # noqa: BLE001
        return False


def _has_any_selector(page, selectors: list[str]) -> bool:
    for sel in selectors:
        try:
            if page.locator(sel).count() > 0:
                return True
        except Exception:  # noqa: BLE001
            continue
    return False


def _check_page_block_or_permission(page, *, stage: str = "打开页面") -> None:
    current_url = str(getattr(page, "url", "") or "")
    if is_auth_redirect_url(current_url):
        raise NotLoggedInError(f"{stage}后跳转至登录/CARSI/SSO 认证页（{current_url.split('?')[0]}），请先完成机构登录。")
    if is_payment_redirect_url(current_url):
        raise PermissionDeniedError(f"{stage}后跳转至付费/充值页（{current_url.split('?')[0]}），当前账号或机构无该文献下载权限。")
    if has_visible_tencent_captcha(page) or has_visible_captcha_text(page):
        raise RiskControlError(f"{stage}后检测到知网可见安全验证或腾讯滑块验证码")
    if has_visible_rate_limit_text(page):
        raise RateLimitError(f"{stage}后检测到知网频控/访问过于频繁提示")
    if has_visible_permission_denied(page):
        raise PermissionDeniedError(f"{stage}后页面显示无下载权限/未订购或需付费下载")


def download_one(page, url: str, out_dir: Path, *, file_format: str = "pdf") -> Path:
    from playwright.sync_api import TimeoutError as PwTimeout

    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)

    _check_page_block_or_permission(page, stage="打开摘要页")

    title = page.title() or ""
    if any(k in title for k in RATE_LIMIT_TITLE_KEYWORDS):
        raise RateLimitError(f"页面命中知网频控限制（标题：{title}）")
    if any(k in title for k in CAPTCHA_TITLE_KEYWORDS):
        raise RiskControlError(f"页面命中知网安全验证/验证码（标题：{title}）")
    if not title or "404" in title or "Error" in title:
        raise RuntimeError(f"摘要页打开异常（标题：{title or '空白'}）")

    if is_not_logged_in(page):
        raise NotLoggedInError("知网页面显示未登录（.icon-notlogged）。请先运行 setup_cnki_mcp.py --login 或在浏览器中完成机构登录。")

    fmt = (file_format or "pdf").strip().lower()
    if fmt == "caj":
        tagged_selectors = [(s, ".caj") for s in CAJ_SELECTORS]
    elif fmt == "auto":
        tagged_selectors = [(s, ".pdf") for s in PDF_SELECTORS] + [(s, ".caj") for s in CAJ_SELECTORS]
    else:
        tagged_selectors = [(s, ".pdf") for s in PDF_SELECTORS]

    if fmt == "pdf" and not _has_any_selector(page, PDF_SELECTORS) and _has_any_selector(page, CAJ_SELECTORS):
        raise CajOnlyError("该文献在知网仅提供 CAJ 格式，无 PDF 下载按钮（可传 --format caj 下载 CAJ）")

    visible_buttons: list[tuple[Any, str]] = []
    for sel, default_ext in tagged_selectors:
        loc = page.locator(sel).first
        try:
            if loc.count() > 0 and loc.is_visible():
                visible_buttons.append((loc, default_ext))
        except Exception:  # noqa: BLE001
            continue

    if not visible_buttons:
        _check_page_block_or_permission(page, stage="检索下载按钮")
        raise NoDownloadButtonError(f"摘要页已正常打开但未找到可见的 {fmt.upper()} 下载按钮（该文献可能无对应全文或暂未开放下载）。")

    last_err: Exception | None = None
    for loc, default_ext in visible_buttons:
        try:
            with page.expect_download(timeout=20000) as dl_info:
                loc.click()
            d = dl_info.value
            filename = _safe_filename(d.suggested_filename or f"论文{default_ext}")
            if not filename.lower().endswith((".pdf", ".caj")):
                filename += default_ext
            out = out_dir / filename
            n = 1
            while out.exists():
                out = out.with_name(f"{out.stem}_{n}{out.suffix}")
                n += 1
            d.save_as(str(out))
            validate_downloaded_file(out)
            return out
        except (RiskControlError, RateLimitError, NotLoggedInError, PermissionDeniedError, DownloadFailedError):
            raise
        except PwTimeout as e:
            last_err = e
            _check_page_block_or_permission(page, stage="点击下载")
        except Exception as e:  # noqa: BLE001
            last_err = e
            _check_page_block_or_permission(page, stage="点击下载")

    _check_page_block_or_permission(page, stage="点击下载")
    raise DownloadFailedError(f"点击 {fmt.upper()} 下载按钮后未收到文件响应（最后错误：{last_err}）")


def write_download_manifest(
    out_dir: Path,
    records: list[DownloadRecord],
    *,
    file_format: str,
    browser_chain: list[str],
    state: str = "completed",
    total_expected: int | None = None,
    started_at: str | None = None,
    write_failed_file: bool = True,
) -> tuple[Path, Path | None]:
    """写出 download_manifest.json（支持运行中增量 state=running 与终态 state=completed）及 failed_urls.txt。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    status_counts: dict[str, int] = {}
    for rec in records:
        status_counts[rec.status] = status_counts.get(rec.status, 0) + 1

    succeeded = status_counts.get("success", 0)
    failed_records = [r for r in records if r.status != "success"]
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    total_count = total_expected if total_expected is not None else len(records)
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "state": state,
        "pid": os.getpid(),
        "started_at": started_at or now_iso,
        "updated_at": now_iso,
        "generated_at": now_iso,
        "out_dir": str(out_dir),
        "file_format": file_format,
        "browser_chain": browser_chain,
        "summary": {
            "total": total_count,
            "processed": len(records),
            "succeeded": succeeded,
            "failed": len(failed_records),
            "status_counts": status_counts,
        },
        "items": [r.to_manifest_item() for r in records],
    }

    manifest_path = out_dir / "download_manifest.json"
    tmp_manifest = manifest_path.with_name(f"{manifest_path.name}.tmp-{os.getpid()}")
    try:
        tmp_manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp_manifest, manifest_path)
    finally:
        tmp_manifest.unlink(missing_ok=True)

    if not write_failed_file:
        return manifest_path, None

    failed_path = out_dir / "failed_urls.txt"
    if failed_records:
        lines = [
            f"# 未自动完成链接（共 {len(failed_records)} 条，可直接用 --file failed_urls.txt 续下）",
            *[r.url for r in failed_records],
        ]
        failed_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return manifest_path, failed_path

    failed_path.unlink(missing_ok=True)
    return manifest_path, None


def _download_urls_on_page(
    page,
    engine_name: str,
    urls: list[str],
    out_dir: Path,
    delay: float,
    file_format: str,
    *,
    batch_limit: int | None = None,
    daily_limit: int | None = None,
    warned_state: dict[str, bool] | None = None,
    browser_chain: list[str] | None = None,
    started_at: str | None = None,
) -> list[DownloadRecord]:
    records: list[DownloadRecord] = []
    warned = warned_state if warned_state is not None else {"printed": False}
    eff_batch_limit = resolve_batch_limit(batch_limit)
    eff_daily_limit = resolve_daily_limit(daily_limit)
    eff_chain = browser_chain if browser_chain is not None else [engine_name]
    batch_started = started_at or datetime.datetime.now().isoformat(timespec="seconds")

    def _flush_progress() -> None:
        try:
            write_download_manifest(
                out_dir,
                records,
                file_format=file_format,
                browser_chain=eff_chain,
                state="running",
                total_expected=len(urls),
                started_at=batch_started,
                write_failed_file=False,
            )
        except OSError:
            pass

    _flush_progress()

    def _stop_batch(trigger_url: str, status: str, err_msg: str, remaining_urls: list[str]) -> None:
        print(f"    [整批立即中止/{status}] {err_msg}", file=sys.stderr, flush=True)
        records.append(DownloadRecord(url=trigger_url, status=status, engine=engine_name, error=err_msg, retryable=False))
        if remaining_urls:
            stop_reason = f"前序文献触发 {status}，已按安全策略立即停止本批剩余 {len(remaining_urls)} 篇"
            print(f"    [已停止剩余 {len(remaining_urls)} 篇] 绝不继续请求或切浏览器重试。", file=sys.stderr, flush=True)
            for rem_url in remaining_urls:
                records.append(DownloadRecord(url=rem_url, status="skipped_after_block", engine=engine_name, error=stop_reason, retryable=False))
        _flush_progress()

    for i, url in enumerate(urls, 1):
        if (i - 1) >= eff_batch_limit:
            reason = f"已达到单批下载硬上限（{eff_batch_limit} 篇），为避免触发知网会员协议风控已自动停止本批剩余下载。"
            print(f"  [单批上限中止] {reason}", file=sys.stderr, flush=True)
            for rem_url in urls[i - 1 :]:
                records.append(DownloadRecord(url=rem_url, status="batch_limit_reached", engine=engine_name, error=reason, retryable=False))
            _flush_progress()
            break

        quota = check_and_record_attempt(daily_limit=eff_daily_limit)
        if quota.warning_reached and not warned["printed"]:
            print(
                f"  [日频提醒] 今日本地累计知网下载尝试已达 {quota.used}/{quota.daily_limit} 次"
                f"（软提醒阈值 {quota.warning_threshold}），请注意控制频率。",
                file=sys.stderr,
                flush=True,
            )
            warned["printed"] = True
        if not quota.allowed:
            print(f"  [单日上限中止] {quota.reason}", file=sys.stderr, flush=True)
            for rem_url in urls[i - 1 :]:
                records.append(
                    DownloadRecord(
                        url=rem_url,
                        status="daily_limit_reached",
                        engine=engine_name,
                        error=quota.reason,
                        retryable=False,
                    )
                )
            _flush_progress()
            break

        acquire_rate_limit()
        print(f"  [{engine_name}] [{i}/{len(urls)}] 正在下载...", flush=True)
        try:
            out = download_one(page, url, out_dir, file_format=file_format)
            size = out.stat().st_size
            print(f"    成功：{out}（{size:,} 字节）", flush=True)
            records.append(DownloadRecord(url=url, status="success", path=str(out), size_bytes=size, engine=engine_name))
        except NotLoggedInError as e:
            _stop_batch(url, "auth_required", str(e), urls[i:])
            break
        except RateLimitError as e:
            _stop_batch(url, "rate_limited", str(e), urls[i:])
            break
        except RiskControlError as e:
            _stop_batch(url, "captcha_blocked", str(e), urls[i:])
            break
        except PermissionDeniedError as e:
            print(f"    权限不足(permission_denied)：{e}", file=sys.stderr, flush=True)
            records.append(DownloadRecord(url=url, status="permission_denied", engine=engine_name, error=str(e), retryable=False))
        except NoDownloadButtonError as e:
            print(f"    无下载按钮(no_download_button)：{e}", file=sys.stderr, flush=True)
            records.append(DownloadRecord(url=url, status="no_download_button", engine=engine_name, error=str(e), retryable=False))
        except CajOnlyError as e:
            print(f"    仅CAJ(caj_only)：{e}", file=sys.stderr, flush=True)
            records.append(DownloadRecord(url=url, status="caj_only", engine=engine_name, error=str(e), retryable=False))
        except DownloadFailedError as e:
            print(f"    下载失败(download_failed)：{e}", file=sys.stderr, flush=True)
            records.append(DownloadRecord(url=url, status="download_failed", engine=engine_name, error=str(e), retryable=False))
        except Exception as e:  # noqa: BLE001
            err_str = str(e)
            status = "invalid_page" if "摘要页打开异常" in err_str else "error"
            print(f"    失败({status})：{err_str}", file=sys.stderr, flush=True)
            records.append(DownloadRecord(url=url, status=status, engine=engine_name, error=err_str, retryable=False))
        _flush_progress()
        if i < len(urls) and delay > 0:
            time.sleep(delay)
    return records


def _try_download_batch_with_engine(
    engine: dict,
    urls: list[str],
    out_dir: Path,
    profile: Path,
    delay: float,
    file_format: str = "pdf",
    *,
    batch_limit: int | None = None,
    daily_limit: int | None = None,
    warned_state: dict[str, bool] | None = None,
    headless: bool = False,
    browser_chain: list[str] | None = None,
    started_at: str | None = None,
) -> list[DownloadRecord]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        if engine["kind"] == "cdp":
            browser = p.chromium.connect_over_cdp(engine["value"])
            if browser.contexts:
                ctx = browser.contexts[0]
                owns_ctx = False
            else:
                ctx = browser.new_context(locale="zh-CN")
                owns_ctx = True
            page = ctx.new_page()
            try:
                return _download_urls_on_page(
                    page,
                    engine["name"],
                    urls,
                    out_dir,
                    delay,
                    file_format,
                    batch_limit=batch_limit,
                    daily_limit=daily_limit,
                    warned_state=warned_state,
                    browser_chain=browser_chain,
                    started_at=started_at,
                )
            finally:
                try:
                    if not page.is_closed():
                        page.close()
                except Exception:  # noqa: BLE001
                    pass
                if owns_ctx:
                    try:
                        ctx.close()
                    except Exception:  # noqa: BLE001
                        pass

        launch_kwargs: dict = {
            "headless": bool(headless),
            "viewport": {"width": 1280, "height": 800},
            "locale": "zh-CN",
        }
        if engine["kind"] == "channel":
            launch_kwargs["channel"] = engine["value"]
        elif engine["kind"] == "exe":
            launch_kwargs["executable_path"] = engine["value"]

        ctx = p.chromium.launch_persistent_context(str(profile), **launch_kwargs)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            return _download_urls_on_page(
                page,
                engine["name"],
                urls,
                out_dir,
                delay,
                file_format,
                batch_limit=batch_limit,
                daily_limit=daily_limit,
                warned_state=warned_state,
                browser_chain=browser_chain,
                started_at=started_at,
            )
        finally:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知网论文 PDF/CAJ 下载（撞码即停、单批/单日硬上限与全局限速、清单续下与可选 CDP）")
    parser.add_argument("urls", nargs="*", help="文章摘要页 URL")
    parser.add_argument("--file", "-f", help="包含 URL 的文本文件，每行一个（可直接传 failed_urls.txt 续下）")
    parser.add_argument("--out", "-o", default=str(get_default_out_dir()), help="保存目录（默认 ~/Downloads/知网文献）")
    parser.add_argument("--profile", default=None, help="知网浏览器档案名（默认读取 config.json）")
    parser.add_argument("--format", choices=["pdf", "caj", "auto"], default="pdf", help="下载格式（默认 pdf）")
    parser.add_argument("--delay", type=float, default=5.0, help="每篇之间的间隔秒数（默认 5）")
    parser.add_argument(
        "--browser",
        default=os.environ.get("CNKI_DL_BROWSER", "auto"),
        choices=["auto", "playwright", "msedge", "edge", "chrome", "system"],
        help="首选浏览器（默认 auto：Playwright 内置与桌面 Edge/Chrome 自动分级尝试）",
    )
    parser.add_argument("--browser-exe", default=None, help="可选：指定本机任意桌面浏览器可执行文件路径")
    parser.add_argument(
        "--cdp-url",
        default=os.environ.get("CNKI_CDP_URL"),
        help="可选：通过 CDP 直连已启动调试端口的现有浏览器（如 http://127.0.0.1:9222）",
    )
    parser.add_argument("--batch-limit", type=int, default=None, help="单批下载硬上限（默认 500 篇；也可设 CNKI_BATCH_LIMIT）")
    parser.add_argument("--daily-limit", type=int, default=None, help="本地单日下载尝试硬上限（默认 3000 次，达 100 次软提醒；也可设 CNKI_DAILY_LIMIT）")
    parser.add_argument("--no-fallback", action="store_true", help="禁用浏览器启动失败时自动切换其他本地桌面浏览器")
    parser.add_argument(
        "--open-in-desktop",
        action="store_true",
        help="显式开启：遇验证码/频控中止时，用桌面浏览器打开受阻链接（默认关闭，且最多打开 5 个标签页并带间隔）",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=os.environ.get("CNKI_DL_HEADLESS", "").strip().lower() in ("1", "true", "yes"),
        help="可选：以无头模式运行浏览器（默认有界面以降低知网风控触发率；也可设 CNKI_DL_HEADLESS=1）",
    )
    parser.add_argument("--list-browsers", action="store_true", help="仅探测并列出本机可用浏览器后退出")
    args = parser.parse_args(argv)

    if args.delay < 0:
        parser.error("--delay 不能为负数")
    if args.batch_limit is not None and args.batch_limit < 1:
        parser.error("--batch-limit 必须为正整数（>= 1）")
    if args.daily_limit is not None and args.daily_limit < 1:
        parser.error("--daily-limit 必须为正整数（>= 1）")

    desktop_browsers = detect_desktop_browsers()
    browser_dir = ensure_browser_path()

    if args.list_browsers:
        print(f"Playwright 浏览器目录：{browser_dir or '未检测到'}")
        if desktop_browsers:
            print("已探测到的桌面现有浏览器：")
            for k, v in desktop_browsers.items():
                print(f"  - {k}: {v}")
        else:
            print("未探测到常见桌面浏览器（仍可使用系统默认 webbrowser 兜底）")
        return 0

    urls: list[str] = [u.strip() for u in args.urls if u.strip()]
    if args.file:
        urls += [
            line.strip()
            for line in Path(args.file).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    if not urls:
        parser.error("请至少提供一个文章 URL")

    bad = [u for u in urls if not is_valid_cnki_url(u)]
    if bad:
        print("以下链接非知网官方域名（kns.cnki.net / *.cnki.net）或非摘要页路径，已拒绝跳过：", file=sys.stderr)
        for u in bad:
            print(f"  {u}", file=sys.stderr)
        urls = [u for u in urls if is_valid_cnki_url(u)]
    urls = list(dict.fromkeys(urls))
    if not urls:
        print("没有可用的知网官方摘要页 URL", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.browser == "system" and not args.cdp_url:
        used = open_urls_in_desktop_browser(urls, desktop_browsers=desktop_browsers)
        print(f"已调用 {used} 打开全部 {len(urls)} 个知网摘要页。")
        print(f"请在浏览器窗口完成验证/下载后，将文件归入本次任务目录：{out_dir}")
        return 0

    # 若当前 Python 未装 playwright，自动扫描并委托给本机已装 playwright 的虚拟环境（cnki-venv / uv tools / PATH 中知网 CLI 环境）
    import importlib.util

    if importlib.util.find_spec("playwright") is None and os.environ.get("_CNKI_DL_REEXEC") != "1":
        venv_py = _find_playwright_python()
        if venv_py is not None:
            print(f"[自动切换解释器] 当前 Python 未安装 playwright，已委托给：{venv_py}", flush=True)
            re_env = os.environ.copy()
            re_env["_CNKI_DL_REEXEC"] = "1"
            re_argv = list(argv) if argv is not None else sys.argv[1:]
            return subprocess.run([str(venv_py), str(Path(__file__).resolve()), *re_argv], env=re_env).returncode
        print(
            "当前 Python 未安装 playwright，且未探测到已装 playwright 的知网虚拟环境（cnki-venv / uv tools）。\n"
            "处理办法：请运行 `python scripts/setup_cnki_mcp.py --install`，或显式使用已装 playwright 的 Python 解释器运行本脚本。",
            file=sys.stderr,
        )
        return 3

    plan = build_browser_plan(
        preferred=args.browser,
        browser_exe=args.browser_exe,
        desktop_browsers=desktop_browsers,
        has_playwright_chromium=(browser_dir is not None),
        cdp_url=args.cdp_url,
    )
    if args.no_fallback and plan:
        plan = plan[:1]

    if not plan:
        print("未检测到可用的 Playwright 或桌面 Chromium 浏览器。", file=sys.stderr)
        if args.open_in_desktop:
            used = open_urls_in_desktop_browser(urls, desktop_browsers=desktop_browsers)
            print(f"已自动回退至 {used} 打开全部 {len(urls)} 篇链接，请人工下载后归入：{out_dir}")
            return 1
        return 3

    chain_names = [e["name"] for e in plan]
    print("本次浏览器尝试链：" + " → ".join(chain_names), flush=True)

    mcp_profile = resolve_profile_dir(args.profile)
    use_temp_profile = False
    if args.cdp_url:
        profile = mcp_profile
        print(f"CDP 直连模式：{args.cdp_url}（复用现有浏览器会话，不占用档案锁）", flush=True)
    elif is_profile_in_use(mcp_profile):
        profile, copy_failed = prepare_profile(mcp_profile)
        use_temp_profile = True
        if copy_failed:
            print("档案文件被占用，以下登录信息未能复制：", file=sys.stderr)
            for item in copy_failed:
                print(f"  {item}", file=sys.stderr)
            print("处理办法：先在知网检索侧调用 logout 释放档案，再重试下载。", file=sys.stderr)
        else:
            print("档案被占用，已改用临时副本；若提示未登录，请先 logout 再下载。", file=sys.stderr)
    else:
        profile = mcp_profile
        print(f"直接使用原档案：{profile}", flush=True)

    all_records: list[DownloadRecord] = []
    warned_state = {"printed": False}
    launched = False
    last_launch_error = ""
    batch_started = datetime.datetime.now().isoformat(timespec="seconds")

    try:
        for idx, engine in enumerate(plan):
            if idx > 0:
                print(f"\n上一浏览器启动异常，切换至【{engine['name']}】尝试启动...", flush=True)
            try:
                all_records = _try_download_batch_with_engine(
                    engine=engine,
                    urls=urls,
                    out_dir=out_dir,
                    profile=profile,
                    delay=args.delay,
                    file_format=args.format,
                    batch_limit=args.batch_limit,
                    daily_limit=args.daily_limit,
                    warned_state=warned_state,
                    headless=args.headless,
                    browser_chain=chain_names,
                    started_at=batch_started,
                )
                launched = True
                # 只要浏览器成功启动并执行，绝不再切换其他浏览器重试（撞码/频控/未登录已整批停止）
                break
            except Exception as exc:  # noqa: BLE001
                last_launch_error = str(exc)
                print(f"  引擎【{engine['name']}】启动或连接异常：{exc}", file=sys.stderr, flush=True)
    finally:
        if use_temp_profile:
            shutil.rmtree(profile, ignore_errors=True)

    if not launched:
        all_records = [
            DownloadRecord(
                url=u,
                status="error",
                engine=chain_names[-1] if chain_names else "",
                error=last_launch_error or "所有浏览器引擎均未能启动",
                retryable=False,
            )
            for u in urls
        ]

    manifest_path, failed_path = write_download_manifest(
        out_dir,
        all_records,
        file_format=args.format,
        browser_chain=chain_names,
        state="completed",
        total_expected=len(urls),
        started_at=batch_started,
    )

    block_urls = [r.url for r in all_records if r.status in ("captcha_blocked", "rate_limited", "auth_required")]
    if block_urls and args.open_in_desktop:
        used = open_urls_in_desktop_browser(block_urls, desktop_browsers=desktop_browsers, preferred=args.browser)
        print(
            f"\n已按显式参数 --open-in-desktop 调用【{used}】打开受阻链接（共 {len(block_urls)} 条）。\n"
            f"请在桌面浏览器中人工完成验证/登录后，再使用 failed_urls.txt 续下或归入本次任务目录：{out_dir}",
            flush=True,
        )

    succeeded_records = [r for r in all_records if r.status == "success"]
    all_failures = [r for r in all_records if r.status != "success"]
    unresolved_count = len(all_failures)
    print(f"\n完成：自动下载成功 {len(succeeded_records)} 篇，未自动完成 {unresolved_count} 篇，保存位置：{out_dir}")
    print(f"下载清单：{manifest_path}")
    if failed_path is not None:
        print(f"失败续下列表：{failed_path}（可直接用 --file 续下）")
    for rec in all_failures:
        print(f"  未完成URL [{rec.status}]: {rec.url} | 原因: {rec.error}", file=sys.stderr)
    return 0 if succeeded_records and unresolved_count == 0 else (1 if succeeded_records else 3)


if __name__ == "__main__":
    sys.exit(main())
