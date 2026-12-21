# -*- coding: utf-8 -*-
"""cnki-dl MCP 服务器：在对话里直接下载知网论文 PDF（支持多桌面浏览器风控回退）。

配合 cnki-mcp（检索）使用：先检索拿到文章 URL、调用 logout 释放浏览器档案后，
再调用本服务器的 download_papers 工具下载。不锁死 Playwright 内置浏览器，
遇风控或受限时自动切换桌面 Edge/Chrome 重试，必要时调用桌面现有浏览器打开供人工完成。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
DOWNLOAD_PY = SCRIPT_DIR / "download.py"
TIMEOUT_SECONDS = 3600

sys.path.insert(0, str(SCRIPT_DIR))

from mcp.server.fastmcp import FastMCP

import download as dl

mcp = FastMCP("cnki-dl")


@mcp.tool()
def download_papers(
    urls: list[str],
    out_dir: str | None = None,
    browser: str | None = None,
    open_in_desktop_on_block: bool = True,
) -> str:
    """下载知网论文 PDF 到本地（不锁死 Playwright 内置浏览器，遇风控自动切换桌面浏览器）。

    Args:
        urls: 知网官方域名（kns.cnki.net / *.cnki.net）文章摘要页 URL 列表
        out_dir: 保存目录（强烈建议传入本次任务独立子文件夹）；省略时使用 ~/Downloads/知网文献
        browser: 首选浏览器（auto / msedge / chrome / playwright / system），默认读取 CNKI_DL_BROWSER 或 auto
        open_in_desktop_on_block: 当自动通道仍因风控失败时，是否调用桌面现有浏览器打开失败链接供人工下载

    Returns:
        每篇论文的下载结果说明（成功给保存路径，受风控转桌面浏览器或失败给原因）。
    """
    if not urls:
        return "请提供至少一个文章 URL"

    effective_browser = (browser or os.environ.get("CNKI_DL_BROWSER") or "auto").strip()
    cmd = [sys.executable, str(DOWNLOAD_PY), *urls, "--browser", effective_browser]
    if out_dir:
        cmd += ["--out", out_dir]
    if open_in_desktop_on_block:
        cmd += ["--open-in-desktop"]

    env = os.environ.copy()
    browser_dir = dl.ensure_browser_path()
    if browser_dir is not None:
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_dir)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"下载超时（超过 {TIMEOUT_SECONDS} 秒），请减少单批数量或改走命令行 --file 模式。"

    report = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if proc.returncode == 0:
        prefix = "全部下载成功。"
    elif proc.returncode == 1:
        prefix = "部分下载成功（其余已按风控回退策略处理）。"
    else:
        prefix = "下载未自动完成（若已转交桌面浏览器，请完成验证后归入目标目录）。"
    return f"{prefix}\n{report}" if report else prefix


if __name__ == "__main__":
    mcp.run()
