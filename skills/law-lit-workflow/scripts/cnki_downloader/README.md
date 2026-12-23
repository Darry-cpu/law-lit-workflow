# cnki_downloader —— 知网 PDF 批量下载器与 `cnki-dl` MCP 服务

> 完整一键开通、登录探路、P1→P2 档案锁释放协议与 PDF 目录隔离细则见 `../../references/cnki-and-pdf-guide.md`。

## 快速开通（小白一键，免 `uv`、免下 139 MB 内核）

```bash
python ../../scripts/setup_env.py --install
# 或单独开通知网 MCP（检索 + 下载同一独立环境，自动复用桌面 Edge/Chrome）：
python ../../scripts/setup_cnki_mcp.py --install --register-mcp
```

即使系统 Python 未装 `playwright`，直接运行 `download.py` 也会自动无缝委托给 `~/.law-lit-workflow/cnki-venv`。

## 常用命令行用法（大批量优先走命令行）

```bash
# 查看本机 Playwright 与桌面现有浏览器（Edge / Chrome / Firefox）
python download.py --list-browsers

# 默认 auto 分级回退；遇风控切桌面浏览器，仍受限时调用日常浏览器直开接管
python download.py --file urls.txt --out "<本次任务PDF子目录>" --delay 4 --open-in-desktop

# 直接指定桌面浏览器（msedge / chrome / system）
python download.py --file urls.txt --browser msedge --out "<本次任务PDF子目录>" --open-in-desktop
python download.py --file urls.txt --browser system --out "<本次任务PDF子目录>"
```

## 环境变量与 MCP 说明

- `CNKI_MCP_HOME`（默认 `~/.cnki-mcp`）、`CNKI_DL_OUT`（默认 `~/Downloads/知网文献`）、`CNKI_DL_BROWSER`（默认 `auto`）、`PLAYWRIGHT_BROWSERS_PATH`（自动按 Playwright 版本精确匹配）。
- `server.py` 将 `download.py` 封装为 `cnki-dl` MCP 的 `download_papers` 工具（子进程隔离防 asyncio 事件循环冲突），适合单篇补漏；下载前须先在 `cnki-mcp` 调用 `logout` 释放档案锁。
