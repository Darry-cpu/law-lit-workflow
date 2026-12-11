# -*- coding: utf-8 -*-
"""知网论文 PDF 下载工具（复用 CNKI MCP 的登录状态）。

用法：
    python download.py <文章摘要页URL> [更多URL...]
    python download.py --file urls.txt --out "<本次任务子文件夹>"

URL 形如：https://kns.cnki.net/kcms2/article/abstract?v=...
下载的论文默认保存到 ~/Downloads/知网文献
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import TimeoutError as PwTimeout
from playwright.sync_api import sync_playwright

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
    """从当前已安装的 playwright 包内读取 browsers.json，获取其精确期望的 chromium 版本号（如 1248）。"""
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
    # 第一轮：精确匹配当前 Playwright 要求的 chromium-<revision>
    if expected_dir_name:
        for base in cands:
            try:
                if (base / expected_dir_name).is_dir():
                    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base)
                    return base
            except OSError:
                continue

    # 第二轮兜底：匹配任意 chromium-*
    for base in cands:
        try:
            if base.is_dir() and any(base.glob("chromium-*")):
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base)
                return base
        except OSError:
            continue
    return None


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
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)

    title = page.title()
    if "安全验证" in title or "验证码" in title:
        raise RuntimeError("页面跳转到安全验证，请在弹出的浏览器窗口中完成验证后重试")
    if not title or "404" in title or "Error" in title:
        raise RuntimeError(f"摘要页打开异常（标题：{title or '空白'}）")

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

    raise RuntimeError(f"未触发下载（最后错误：{last_err}）")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知网论文 PDF 下载")
    parser.add_argument("urls", nargs="*", help="文章摘要页 URL")
    parser.add_argument("--file", "-f", help="包含 URL 的文本文件，每行一个")
    parser.add_argument(
        "--out", "-o", default=str(DEFAULT_OUT), help="保存目录（默认 ~/Downloads/知网文献）"
    )
    parser.add_argument(
        "--delay", type=float, default=5.0, help="每篇之间的间隔秒数（默认 5）"
    )
    args = parser.parse_args(argv)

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
        print("没有可用的 URL", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    browser_dir = ensure_browser_path()
    if browser_dir is None:
        print("未找到 playwright 浏览器，请先执行：playwright install chromium", file=sys.stderr)
    else:
        print(f"浏览器目录：{browser_dir}", flush=True)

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
        profile, copy_failed = MCP_PROFILE, []
        print(f"直接使用原档案：{profile}", flush=True)

    ok, failed = 0, []
    try:
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(profile),
                headless=False,
                viewport={"width": 1280, "height": 800},
                locale="zh-CN",
            )
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for i, url in enumerate(urls, 1):
                print(f"[{i}/{len(urls)}] 正在下载...", flush=True)
                try:
                    out = download_one(page, url, out_dir)
                    print(f"  成功：{out}（{out.stat().st_size:,} 字节）", flush=True)
                    ok += 1
                except Exception as e:  # noqa: BLE001
                    print(f"  失败：{e}", file=sys.stderr, flush=True)
                    failed.append(url)
                if i < len(urls):
                    time.sleep(args.delay)
            ctx.close()
    finally:
        if use_temp_profile:
            shutil.rmtree(profile, ignore_errors=True)

    print(f"\n完成：成功 {ok} 篇，失败 {len(failed)} 篇，保存位置：{out_dir}")
    for u in failed:
        print(f"  失败URL: {u}", file=sys.stderr)
    return 0 if ok and not failed else (1 if ok else 3)


if __name__ == "__main__":
    sys.exit(main())
