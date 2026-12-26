# cnki_downloader —— 知网 PDF/CAJ 批量下载器与 `cnki-dl` MCP 服务

> 完整一键开通、登录探路、P1→P2 档案锁释放协议与 PDF 目录隔离细则见 `../../references/cnki-and-pdf-guide.md`。
> 如希望检索与下载合为单个独立 MCP（无需手动 `logout` 且自带期刊收录查询），也可直接使用独立项目 [`cnki-search-dl-mcp`](https://github.com/Darry-cpu/cnki-search-dl-mcp)。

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

# 默认 auto 分级回退；遇风控切桌面浏览器，自动生成 download_manifest.json 与 failed_urls.txt
python download.py --file urls.txt --out "<本次任务PDF子目录>" --delay 4 --open-in-desktop

# 断点续下（直接读取上次未完成的 failed_urls.txt）
python download.py --file "<本次任务PDF子目录>/failed_urls.txt" --out "<本次任务PDF子目录>" --open-in-desktop

# 直接指定桌面浏览器、下载格式（pdf / caj / auto）或 CDP 直连现有 Chrome
python download.py --file urls.txt --browser msedge --format auto --out "<本次任务PDF子目录>"
python download.py --file urls.txt --cdp-url http://127.0.0.1:9222 --out "<本次任务PDF子目录>"
```

## 环境变量与状态码说明

- 环境变量：`CNKI_MCP_HOME`（默认 `~/.cnki-mcp`）、`CNKI_DL_OUT`（默认 `~/Downloads/知网文献`）、`CNKI_DL_BROWSER`（默认 `auto`）、`CNKI_CDP_URL`（可选 CDP 调试地址）、`CNKI_DAILY_WARN`（默认 100 次软提醒）、`CNKI_DAILY_LIMIT`（可选硬上限）、`PLAYWRIGHT_BROWSERS_PATH`（精确匹配当前 Playwright 修订号）。
- 精准状态码：`success`、`auth_required`（未登录或 CARSI/SSO 重定向）、`captcha_blocked`（可见滑块/安全验证）、`caj_only`（仅 CAJ 无 PDF）、`invalid_page`、`daily_limit_reached`；所有 PDF 落地均做 `%PDF-` 魔数校验。
- `server.py` 将 `download.py` 封装为 `cnki-dl` MCP 的 `download_papers` 工具（临时文件传参防参数注入、临时日志重定向防 Windows 管道挂起）；下载前须先在 `cnki-mcp` 调用 `logout` 释放档案锁（CDP 模式无锁冲突）。
