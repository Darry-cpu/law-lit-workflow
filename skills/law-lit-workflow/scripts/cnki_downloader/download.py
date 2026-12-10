# -*- coding: utf-8 -*-
"""知网论文 PDF 下载工具（复用 CNKI MCP 的登录状态）。

用法：
    python download.py <文章摘要页URL> [更多URL...]
    python download.py --file urls.txt

URL 形如：https://kns.cnki.net/kcms2/article/abstract?v=...
（可用 cnki-mcp 检索结果里的链接）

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

from playwright.sync_api import TimeoutError as PwTimeout
from playwright.sync_api import sync_playwright

# 位置均可由环境变量覆盖，不写死本机路径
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
PDF_SELECTORS = ["text=PDF下载", "text=PDF 下载", "a:has-text('PDF下载')"]

# 浏览器可能被装在 playwright 默认目录之外（如 D:\ms-playwright 等非默认盘位）
BROWSER_DIR_CANDIDATES = [
    Path(r"D:\ms-playwright"),
    Path(os.environ.get("LOCALAPPDATA", r"C:\Windows")) / "ms-playwright",
]


def ensure_browser_path() -> Path | None:
    """回填 PLAYWRIGHT_BROWSERS_PATH。

    playwright 默认只在 %LOCALAPPDATA%\\ms-playwright 找浏览器；若实际装在其
    他位置，launch_persistent_context 会报 "Executable doesn't exist"。此处探测
    常见位置并写入环境变量，必须在启动浏览器之前调用。
    """
    env_val = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_val and Path(env_val).exists():
        return Path(env_val)
    for base in BROWSER_DIR_CANDIDATES:
        try:
            if base.is_dir() and any(base.glob("chromium-*")):
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(base)
                return base
        except OSError:
            continue
    return None


def _copy_locked_tolerant(src: Path, dst: Path, attempts: int = 3) -> bool:
    """复制单个档案文件，容忍 Windows 文件锁。"""
    for i in range(attempts):
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            return True
        except OSError:
            time.sleep(0.5 * (i + 1))
    return False


def _sqlite_hotcopy(src: Path, dst: Path, attempts: int = 3) -> bool:
    """用 SQLite 只读 immutable 模式导出 Cookies 库，绕过浏览器的独占锁。

    检索浏览器运行时会对 Default/Network/Cookies 加独占锁，shutil.copy2 直接
    WinError 32。immutable=1 让 SQLite 不申请任何文件锁、只读现有页面，
    因此能取到一份可用于登录的快照。
    """
    import sqlite3

    uri = "file:{}?mode=ro&immutable=1".format(src.as_posix())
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
        except Exception:  # noqa: BLE001 - 取不到就退回"无登录态"并提示
            time.sleep(0.5 * (i + 1))
    return False


def _profile_in_use() -> bool:
    """探测检索浏览器是否正占用档案（以 Cookies 的读取能否成功为准）。"""
    probe = MCP_PROFILE / "Default" / "Network" / "Cookies"
    if not probe.exists():
        return False
    try:
        with open(probe, "rb"):
            return False
    except OSError:
        return True


def prepare_profile() -> tuple[Path, list[str]]:
    """复制 MCP 浏览器档案中登录所需的部分到临时目录。

    返回 (临时目录, 复制失败的文件列表)。知网检索用的浏览器若正在运行，会独占
    锁定 Cookies 等文件，直接复制将抛 WinError 32；此处逐个文件容错重试，
    Cookies 还额外用 SQLite immutable 热拷贝兜底，仍失败才报给调用方。
    """
    tmp = Path(tempfile.mkdtemp(prefix="cnki_dl_"))
    failed: list[str] = []
    if not MCP_PROFILE.exists():
        return tmp, ["<档案目录不存在>" + str(MCP_PROFILE)]
    for rel in PROFILE_FILES:
        src = MCP_PROFILE / rel
        if not src.exists():
            continue
        dst = tmp / rel
        # hotcopy 得到的是完整一致的库，不需要再带 journal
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
    """去掉 Windows 文件名非法字符。"""
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip() or "未命名"


def download_one(page, url: str, out_dir: Path) -> Path:
    """在已打开的页面上下文中下载单篇论文，返回保存路径。"""
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2500)

    title = page.title()
    if "安全验证" in title or "验证码" in title:
        raise RuntimeError("页面跳转到安全验证，请在弹出的浏览器窗口中完成验证后重试")
    # 知网文献详情页的标题是「知网节」，不是「中国知网」——早期版本要求标题含
    # 「中国知网」，会把正常页面误判为异常，这里只排除真正的错误页。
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
            # 重名时加序号
            n = 1
            while out.exists():
                out = out.with_name(f"{out.stem}_{n}{out.suffix}")
                n += 1
            d.save_as(str(out))
            return out
        except PwTimeout as e:
            last_err = e
        except Exception as e:  # noqa: BLE001 - 逐个选择器兜底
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
    bad = [u for u in urls if not ABSTRACT_RE.search(u)]
    if bad:
        print("以下不是知网摘要页 URL，已跳过：", file=sys.stderr)
        for u in bad:
            print(f"  {u}", file=sys.stderr)
        urls = [u for u in urls if ABSTRACT_RE.search(u)]
    if not urls:
        print("没有可用的 URL", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    browser_dir = ensure_browser_path()
    if browser_dir is None:
        print(
            "未找到 playwright 浏览器，请先执行：playwright install chromium",
            file=sys.stderr,
        )
    else:
        print(f"浏览器目录：{browser_dir}", flush=True)

    profile, copy_failed = ((Path(), []))
    use_temp_profile = False
    if _profile_in_use():
        # 检索浏览器正独占档案：只能复制一份临时档案，登录态可能不完整
        profile, copy_failed = prepare_profile()
        use_temp_profile = True
        if copy_failed:
            print("档案文件被占用，以下登录信息未能复制：", file=sys.stderr)
            for item in copy_failed:
                print(f"  {item}", file=sys.stderr)
            print(
                "处理办法：先关闭知网检索用的浏览器（或调用 logout），再重试下载。",
                file=sys.stderr,
            )
        else:
            print("档案被占用，已改用临时副本；若提示未登录，请先 logout 再下载。", file=sys.stderr)
    else:
        # 档案空闲：直接用原档案，登录态与本机检索浏览器完全一致
        profile, copy_failed = MCP_PROFILE, []
        print(f"直接使用原档案：{profile}", flush=True)

    ok, failed = 0, []

    try:
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(profile),
                headless=False,  # 有界面：便于需要时人工完成验证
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
                except Exception as e:  # noqa: BLE001 - 单篇失败不中断批次
                    print(f"  失败：{e}", file=sys.stderr, flush=True)
                    failed.append(url)
                if i < len(urls):
                    time.sleep(args.delay)
            ctx.close()
    finally:
        # 只清理临时副本；原档案绝不可删
        if use_temp_profile:
            shutil.rmtree(profile, ignore_errors=True)

    print(f"\n完成：成功 {ok} 篇，失败 {len(failed)} 篇，保存位置：{out_dir}")
    for u in failed:
        print(f"  失败URL: {u}", file=sys.stderr)
    return 0 if ok and not failed else (1 if ok else 3)


if __name__ == "__main__":
    sys.exit(main())
