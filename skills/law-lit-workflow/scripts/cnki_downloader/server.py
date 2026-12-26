# -*- coding: utf-8 -*-
"""cnki-dl MCP 服务器：在对话里直接下载知网论文 PDF/CAJ（多桌面浏览器回退、防参数注入、防管道挂起）。

配合 cnki-mcp（检索）使用：先检索拿到文章 URL、调用 logout 释放浏览器档案后，
再调用本服务器的 download_papers 工具下载（如希望检索与下载合为单个 MCP 服务，
也可直接使用独立打包的 cnki-search-dl-mcp）。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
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
    file_format: str = "pdf",
    browser: str | None = None,
    cdp_url: str | None = None,
    delay: float = 4.0,
    daily_limit: int | None = None,
    disable_daily_limit: bool = False,
    open_in_desktop_on_block: bool = True,
) -> str:
    """下载知网论文 PDF/CAJ 到本地（自动输出 download_manifest.json 与 failed_urls.txt 供断点续下）。

    Args:
        urls: 知网官方域名（kns.cnki.net / *.cnki.net）文章摘要页 URL 列表
        out_dir: 保存目录（强烈建议传入本次任务独立子文件夹）；省略时使用 ~/Downloads/知网文献
        file_format: 下载格式（pdf / caj / auto，默认 pdf）
        browser: 首选浏览器（auto / msedge / chrome / playwright / system），默认读取 CNKI_DL_BROWSER 或 auto
        cdp_url: 可选：通过 CDP 直连已启动调试端口的现有浏览器（如 http://127.0.0.1:9222）
        delay: 每篇之间的间隔秒数（默认 4.0）
        daily_limit: 可选：本地单日下载尝试硬上限（默认不限，仅 100 次软提醒）
        disable_daily_limit: 临时跳过已配置的 CNKI_DAILY_LIMIT 硬上限（保留计数与提醒）
        open_in_desktop_on_block: 当自动通道仍因风控失败时，是否调用桌面现有浏览器打开失败链接供人工下载

    Returns:
        每篇论文的下载结果说明、清单路径及（如有失败）failed_urls.txt 续下路径。
    """
    if not urls:
        return "请提供至少一个文章 URL"
    if daily_limit is not None and daily_limit < 1:
        return "参数 daily_limit 必须为正整数（>= 1）"

    valid_urls: list[str] = []
    rejected_urls: list[str] = []
    for raw_u in urls:
        u = (raw_u or "").strip()
        if not u:
            continue
        if dl.is_valid_cnki_url(u):
            valid_urls.append(u)
        else:
            rejected_urls.append(u)
    valid_urls = list(dict.fromkeys(valid_urls))
    if not valid_urls:
        return "未发现合法的知网官方摘要页 URL（仅放行 kns.cnki.net / *.cnki.net 下的 kcms2/article/abstract 链接）。"

    effective_browser = (browser or os.environ.get("CNKI_DL_BROWSER") or "auto").strip()
    effective_cdp = (cdp_url or os.environ.get("CNKI_CDP_URL") or "").strip() or None
    effective_format = (file_format or "pdf").strip().lower()
    if effective_format not in ("pdf", "caj", "auto"):
        effective_format = "pdf"
    safe_delay = max(0.0, float(delay))

    # 使用临时文件传 URL（防命令行参数注入与长命令行溢出）并将输出重定向到临时日志文件（防 Windows 匿名管道继承卡死）
    tmp_urls_path: Path | None = None
    tmp_log_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="cnki_urls_", suffix=".txt", delete=False) as f:
            f.write("\n".join(valid_urls) + "\n")
            tmp_urls_path = Path(f.name)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", prefix="cnki_dl_log_", suffix=".txt", delete=False) as lf:
            tmp_log_path = Path(lf.name)

        cmd = [
            sys.executable,
            str(DOWNLOAD_PY),
            "--file",
            str(tmp_urls_path),
            "--format",
            effective_format,
            "--browser",
            effective_browser,
            "--delay",
            str(safe_delay),
        ]
        if out_dir:
            cmd += ["--out", out_dir]
        if effective_cdp:
            cmd += ["--cdp-url", effective_cdp]
        if daily_limit is not None:
            cmd += ["--daily-limit", str(daily_limit)]
        if disable_daily_limit:
            cmd += ["--no-daily-limit"]
        if open_in_desktop_on_block:
            cmd += ["--open-in-desktop"]

        env = os.environ.copy()
        browser_dir = dl.ensure_browser_path()
        if browser_dir is not None:
            env["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_dir)
        env.setdefault("PYTHONIOENCODING", "utf-8")
        env.setdefault("PYTHONUTF8", "1")

        try:
            with tmp_log_path.open("w", encoding="utf-8", errors="replace") as log_handle:
                proc = subprocess.run(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    env=env,
                    timeout=TIMEOUT_SECONDS,
                )
        except subprocess.TimeoutExpired:
            return f"下载超时（超过 {TIMEOUT_SECONDS} 秒），请减少单批数量或改走命令行 --file 模式。"

        report = tmp_log_path.read_text(encoding="utf-8", errors="replace").strip()
    finally:
        if tmp_urls_path is not None:
            tmp_urls_path.unlink(missing_ok=True)
        if tmp_log_path is not None:
            tmp_log_path.unlink(missing_ok=True)

    rejected_note = f"[已跳过 {len(rejected_urls)} 个非知网官方摘要页链接]\n" if rejected_urls else ""
    if proc.returncode == 0:
        prefix = "全部下载成功。"
    elif proc.returncode == 1:
        prefix = "部分下载成功（其余已按风控回退策略处理，可用 failed_urls.txt 续下）。"
    else:
        prefix = "下载未自动完成（请查看状态码与 download_manifest.json；若已转交桌面浏览器，完成验证后归入目标目录）。"
    body = f"{prefix}\n{report}" if report else prefix
    return f"{rejected_note}{body}"


if __name__ == "__main__":
    mcp.run()
