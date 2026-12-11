# -*- coding: utf-8 -*-
"""cnki-dl MCP 服务器：在对话里直接下载知网论文 PDF。

配合 cnki-mcp（检索）使用：先检索拿到文章 URL、调用 logout 释放浏览器档案后，
再调用本服务器的 download_papers 工具下载。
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
def download_papers(urls: list[str], out_dir: str | None = None) -> str:
    """下载知网论文 PDF 到本地。

    Args:
        urls: 知网文章摘要页 URL 列表，形如
            https://kns.cnki.net/kcms2/article/abstract?v=...
        out_dir: 保存目录（强烈建议传入本次任务独立子文件夹）；省略时使用 ~/Downloads/知网文献

    Returns:
        每篇论文的下载结果说明（成功给保存路径，失败给原因）。
    """
    if not urls:
        return "请提供至少一个文章 URL"

    cmd = [sys.executable, str(DOWNLOAD_PY), *urls]
    if out_dir:
        cmd += ["--out", out_dir]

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
        prefix = "部分下载成功。"
    else:
        prefix = "下载失败。"
    return f"{prefix}\n{report}" if report else prefix


if __name__ == "__main__":
    mcp.run()
