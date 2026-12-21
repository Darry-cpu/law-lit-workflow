# -*- coding: utf-8 -*-
"""知网论文 PDF 下载工具（支持多浏览器自动探测与风控分级回退，不锁死 Playwright 内置浏览器）。

特性：
1. 官方域名白名单校验：仅放行知网官方域名（kns.cnki.net 及 *.cnki.net）摘要页。
2. 不锁死 Playwright 内置 Chromium：自动探测本机已安装的桌面浏览器（Microsoft Edge、
   Google Chrome、自定义 --browser-exe 或系统默认桌面浏览器），即使未安装 Playwright
   内置浏览器也可直接调用桌面现有浏览器。
3. 风控分级回退：当自动化浏览器遭遇知网安全验证、验证码、访问受限或无下载按钮等风控时，
   自动切换其他已安装桌面浏览器通道重试；仍受限时（开启 --open-in-desktop），直接调用
   桌面现有浏览器打开失败链接，复用用户日常登录态并由用户人工完成验证与下载。

用法：
    python download.py --file urls.txt --out "<本次任务子文件夹>"
    python download.py --file urls.txt --browser msedge --open-in-desktop
    python download.py --file urls.txt --browser chrome --out "<目标目录>"
    python download.py --list-browsers
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

CNKI_MCP_HOME = Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))
MCP_PROFILE = CNKI_MCP_HOME / "profiles" / "default"
DEFAULT_OUT = Path(os.environ.get("CNKI_DL_OUT") or (Path.home() / "Downloads" / "知网文献"))
PROFILE_FILES = [
    "Local State",
    "Default/Network/Cookies",
    "Default/Network/Cookies-journal",
    "Default/Preferences",
    "Last Version",
]
ABSTRACT_RE = re.compile(r"kcms2/article/abstract\?v=")
CNKI_ALLOWED_DOMAINS = ("kns.cnki.net", "cnki.net")
PDF_SELECTORS = ["text=PDF下载", "text=PDF 下载", "a:has-text('PDF下载')"]
RISK_KEYWORDS = ("安全验证", "验证码", "滑块", "访问过于频繁", "操作过于频繁", "访问受限", "人机验证")


class RiskControlError(RuntimeError):
    """命中知网安全验证/风控或下载受限时抛出，触发切换桌面浏览器回退。"""


def is_valid_cnki_url(url: str) -> bool:
    """校验链接必须属于知网官方域名（kns.cnki.net 及 *.cnki.net 官方子域名）且为摘要页路径。"""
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


def _browser_dir_candidates() -> list[Path]:
    cands: list[Path] = []
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        cands.append(Path(local_app) / "ms-playwright")
    cands.append(Path.home() / "AppData" / "Local" / "ms-playwright")
    for drv in "CDEFG":
        cands.append(Path(f"{drv}:/ms-playwright"))
    return cands


def _expected_chromium_revision() -> str | None:
    """从当前已安装的 playwright 包内读取 browsers.json，获取其精确期望的 chromium 版本号。"""
    try:
        import json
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


def ensure_browser_path() -> Path | None:
    """回填 PLAYWRIGHT_BROWSERS_PATH：优先精确匹配当前 playwright 期望的 chromium-<rev> 目录。"""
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
    """动态探测本机已安装的桌面现有浏览器（不写死盘符路径）。"""
    found: dict[str, Path] = {}
    pf = os.environ.get("PROGRAMFILES")
    pf86 = os.environ.get("PROGRAMFILES(X86)")
    local_app = os.environ.get("LOCALAPPDATA")

    specs = [
        (
            "msedge",
            ["msedge", "microsoft-edge", "microsoft-edge-stable"],
            "msedge.exe",
            [
                Path(p) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
                for p in (pf86, pf, local_app)
                if p
            ],
        ),
        (
            "chrome",
            ["chrome", "google-chrome", "google-chrome-stable"],
            "chrome.exe",
            [
                Path(p) / "Google" / "Chrome" / "Application" / "chrome.exe"
                for p in (pf, pf86, local_app)
                if p
            ],
        ),
        (
            "firefox",
            ["firefox"],
            "firefox.exe",
            [
                Path(p) / "Mozilla Firefox" / "firefox.exe"
                for p in (pf, pf86, local_app)
                if p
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
) -> list[dict]:
    """构建有序浏览器尝试链：不锁死 Playwright 内置浏览器，遇风控或缺失时依次切换桌面浏览器。

    每项为 {"name": 显示名, "kind": "playwright"|"channel"|"exe"|"system", "value": ...}。
    """
    desktop = desktop_browsers if desktop_browsers is not None else detect_desktop_browsers()
    pref = (preferred or "auto").strip().lower()
    plan: list[dict] = []

    if browser_exe:
        plan.append({"name": f"自定义桌面浏览器({Path(browser_exe).name})", "kind": "exe", "value": browser_exe})
        return plan

    if pref == "system":
        plan.append({"name": "系统默认桌面浏览器", "kind": "system", "value": None})
        return plan

    # 指定单一通道时将其排在首位，同时保留其余可用桌面浏览器作遇风控回退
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
        # auto 模式：优先 Playwright（复现 cnki-mcp 同源档案稳定性），若缺失或触发风控自动切换桌面 Edge / Chrome
        add_pw()
        add_channel("msedge")
        add_channel("chrome")

    return plan


def open_urls_in_desktop_browser(
    urls: list[str],
    desktop_browsers: dict[str, Path] | None = None,
    preferred: str = "auto",
) -> str:
    """风控兜底：直接调用本机现有桌面浏览器打开失败的知网摘要页，复用用户日常登录态人工下载。"""
    desktop = desktop_browsers if desktop_browsers is not None else detect_desktop_browsers()
    chosen_key: str | None = None
    order = ["msedge", "chrome", "firefox"]
    if preferred in desktop:
        order = [preferred] + [k for k in order if k != preferred]
    for k in order:
        if k in desktop:
            chosen_key = k
            break

    if chosen_key:
        exe = str(desktop[chosen_key])
        for u in urls:
            subprocess.Popen([exe, u], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"桌面 {chosen_key}（{exe}）"

    for u in urls:
        webbrowser.open_new_tab(u)
    return "系统默认桌面浏览器"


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
    import sqlite3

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


def _profile_in_use() -> bool:
    """同时探测 Chromium 档案根目录单例锁（lockfile / SingletonLock）与 Cookies 写锁。"""
    singleton_unix = MCP_PROFILE / "SingletonLock"
    if singleton_unix.is_symlink() or singleton_unix.exists():
        if sys.platform != "win32":
            return True

    lockfile = MCP_PROFILE / "lockfile"
    if lockfile.exists():
        try:
            with open(lockfile, "r+b"):
                pass
        except OSError:
            return True

    probe = MCP_PROFILE / "Default" / "Network" / "Cookies"
    if probe.exists():
        try:
            with open(probe, "r+b"):
                pass
        except OSError:
            return True
    return False


def prepare_profile() -> tuple[Path, list[str]]:
    tmp = Path(tempfile.mkdtemp(prefix="cnki_dl_"))
    failed: list[str] = []
    if not MCP_PROFILE.exists():
        return tmp, ["<档案目录不存在>" + str(MCP_PROFILE)]
    for rel in PROFILE_FILES:
        src = MCP_PROFILE / rel
        if not src.exists():
            continue
        dst = tmp / rel
        if rel.endswith("Cookies-journal"):
            continue
        if rel.endswith("Cookies"):
            ok = _copy_locked_tolerant(src, dst) or _sqlite_hotcopy(src, dst)
        else:
            ok = _copy_locked_tolerant(src, dst)
        if not ok:
            failed.append(rel)
    return tmp, failed


def _safe_filename(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*“”‘’]', "_", name).strip() or "未命名"


def download_one(page, url: str, out_dir: Path) -> Path:
    from playwright.sync_api import TimeoutError as PwTimeout

    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)

    title = page.title() or ""
    if any(k in title for k in RISK_KEYWORDS):
        raise RiskControlError(f"页面命中知网风控/安全验证（标题：{title}）")
    if not title or "404" in title or "Error" in title:
        raise RuntimeError(f"摘要页打开异常（标题：{title or '空白'}）")

    # 检查页面可见正文是否出现风控弹窗或滑块提示
    try:
        body_head = (page.locator("body").inner_text(timeout=3000) or "")[:800]
        if any(k in body_head for k in ("安全验证", "请完成安全验证", "访问过于频繁", "拖动滑块")):
            raise RiskControlError("页面正文检测到知网安全验证/频控拦截")
    except RiskControlError:
        raise
    except Exception:  # noqa: BLE001
        pass

    last_err: Exception | None = None
    for sel in PDF_SELECTORS:
        loc = page.locator(sel).first
        try:
            if loc.count() == 0:
                continue
            with page.expect_download(timeout=20000) as dl_info:
                loc.click()
            d = dl_info.value
            filename = _safe_filename(d.suggested_filename or "论文.pdf")
            if not filename.lower().endswith((".pdf", ".caj")):
                filename += ".pdf"
            out = out_dir / filename
            n = 1
            while out.exists():
                out = out.with_name(f"{out.stem}_{n}{out.suffix}")
                n += 1
            d.save_as(str(out))
            return out
        except PwTimeout as e:
            last_err = e
        except Exception as e:  # noqa: BLE001
            last_err = e

    raise RiskControlError(f"未触发 PDF 下载（可能遭遇风控拦截、未登录或该文献仅提供 CAJ；最后错误：{last_err}）")


def _try_download_batch_with_engine(
    engine: dict,
    urls: list[str],
    out_dir: Path,
    profile: Path,
    delay: float,
) -> tuple[list[tuple[str, Path]], list[tuple[str, str, bool]]]:
    """用指定浏览器引擎尝试下载一组 URL，返回 (成功列表, 失败列表[(url, err, is_risk)])。"""
    from playwright.sync_api import sync_playwright

    launch_kwargs: dict = {
        "headless": False,
        "viewport": {"width": 1280, "height": 800},
        "locale": "zh-CN",
    }
    if engine["kind"] == "channel":
        launch_kwargs["channel"] = engine["value"]
    elif engine["kind"] == "exe":
        launch_kwargs["executable_path"] = engine["value"]

    succeeded: list[tuple[str, Path]] = []
    failed: list[tuple[str, str, bool]] = []

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(profile), **launch_kwargs)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for i, url in enumerate(urls, 1):
                print(f"  [{engine['name']}] [{i}/{len(urls)}] 正在下载...", flush=True)
                try:
                    out = download_one(page, url, out_dir)
                    print(f"    成功：{out}（{out.stat().st_size:,} 字节）", flush=True)
                    succeeded.append((url, out))
                except RiskControlError as e:
                    print(f"    风控/受限：{e}", file=sys.stderr, flush=True)
                    failed.append((url, str(e), True))
                except Exception as e:  # noqa: BLE001
                    print(f"    失败：{e}", file=sys.stderr, flush=True)
                    failed.append((url, str(e), False))
                if i < len(urls):
                    time.sleep(delay)
        finally:
            ctx.close()
    return succeeded, failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知网论文 PDF 下载（支持多桌面浏览器回退）")
    parser.add_argument("urls", nargs="*", help="文章摘要页 URL")
    parser.add_argument("--file", "-f", help="包含 URL 的文本文件，每行一个")
    parser.add_argument("--out", "-o", default=str(DEFAULT_OUT), help="保存目录（默认 ~/Downloads/知网文献）")
    parser.add_argument("--delay", type=float, default=5.0, help="每篇之间的间隔秒数（默认 5）")
    parser.add_argument(
        "--browser",
        default=os.environ.get("CNKI_DL_BROWSER", "auto"),
        choices=["auto", "playwright", "msedge", "edge", "chrome", "system"],
        help="首选浏览器（默认 auto：Playwright 内置与桌面 Edge/Chrome 自动分级尝试）",
    )
    parser.add_argument("--browser-exe", default=None, help="可选：指定本机任意桌面浏览器可执行文件路径")
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="禁用遇风控/失败后自动切换其他桌面浏览器重试",
    )
    parser.add_argument(
        "--open-in-desktop",
        action="store_true",
        help="若所有自动化浏览器仍因风控失败，调用本机现有桌面浏览器直接打开失败链接供人工完成下载",
    )
    parser.add_argument("--list-browsers", action="store_true", help="仅探测并列出本机可用浏览器后退出")
    args = parser.parse_args(argv)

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
    if not urls:
        print("没有可用的知网官方摘要页 URL", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 纯系统桌面浏览器直开模式（不依赖 playwright）
    if args.browser == "system":
        used = open_urls_in_desktop_browser(urls, desktop_browsers=desktop_browsers)
        print(f"已调用 {used} 打开全部 {len(urls)} 个知网摘要页。")
        print(f"请在浏览器窗口完成验证/下载后，将 PDF 归入本次任务目录：{out_dir}")
        return 0

    # 若当前系统 Python 未装 playwright，但本技能独立知网 venv 已安装，则自动无缝转交给 venv Python
    import importlib.util

    if importlib.util.find_spec("playwright") is None and os.environ.get("_CNKI_DL_REEXEC") != "1":
        venv_root = Path(os.environ.get("CNKI_MCP_VENV") or (Path.home() / ".law-lit-workflow" / "cnki-venv"))
        venv_py = venv_root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        if venv_py.is_file():
            re_env = os.environ.copy()
            re_env["_CNKI_DL_REEXEC"] = "1"
            re_argv = list(argv) if argv is not None else sys.argv[1:]
            return subprocess.run([str(venv_py), str(Path(__file__).resolve()), *re_argv], env=re_env).returncode

    plan = build_browser_plan(
        preferred=args.browser,
        browser_exe=args.browser_exe,
        desktop_browsers=desktop_browsers,
        has_playwright_chromium=(browser_dir is not None),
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

    print("本次浏览器尝试链：" + " → ".join(e["name"] for e in plan), flush=True)

    use_temp_profile = False
    if _profile_in_use():
        profile, copy_failed = prepare_profile()
        use_temp_profile = True
        if copy_failed:
            print("档案文件被占用，以下登录信息未能复制：", file=sys.stderr)
            for item in copy_failed:
                print(f"  {item}", file=sys.stderr)
            print("处理办法：先在知网检索侧调用 logout 释放档案，再重试下载。", file=sys.stderr)
        else:
            print("档案被占用，已改用临时副本；若提示未登录，请先 logout 再下载。", file=sys.stderr)
    else:
        profile = MCP_PROFILE
        print(f"直接使用原档案：{profile}", flush=True)

    pending = list(urls)
    all_ok: list[tuple[str, Path]] = []
    last_failures: list[tuple[str, str, bool]] = []

    try:
        for idx, engine in enumerate(plan):
            if not pending:
                break
            if idx > 0:
                print(f"\n触发风控/故障回退：切换至【{engine['name']}】重试剩余 {len(pending)} 篇...", flush=True)
            try:
                ok_batch, fail_batch = _try_download_batch_with_engine(
                    engine=engine,
                    urls=pending,
                    out_dir=out_dir,
                    profile=profile,
                    delay=args.delay,
                )
                all_ok.extend(ok_batch)
                last_failures = fail_batch
                pending = [u for u, _, _ in fail_batch]
            except Exception as exc:  # noqa: BLE001
                print(f"  引擎【{engine['name']}】启动或运行异常：{exc}", file=sys.stderr, flush=True)
                last_failures = [(u, str(exc), True) for u in pending]
    finally:
        if use_temp_profile:
            shutil.rmtree(profile, ignore_errors=True)

    if pending and args.open_in_desktop:
        used = open_urls_in_desktop_browser(pending, desktop_browsers=desktop_browsers, preferred=args.browser)
        print(
            f"\n自动浏览器通道仍受风控/受限（剩余 {len(pending)} 篇），已调用【{used}】打开这些知网摘要页。\n"
            f"请在桌面浏览器中人工完成验证并点击「PDF下载」，完成后归入本次任务目录：{out_dir}",
            flush=True,
        )

    print(f"\n完成：自动下载成功 {len(all_ok)} 篇，未自动完成 {len(pending)} 篇，保存位置：{out_dir}")
    for u, err, _ in last_failures:
        print(f"  未完成URL: {u} | 原因: {err}", file=sys.stderr)
    return 0 if all_ok and not pending else (1 if all_ok else 3)


if __name__ == "__main__":
    sys.exit(main())
