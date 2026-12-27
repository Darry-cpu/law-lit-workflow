# cnki_downloader —— 知网 PDF/CAJ 批量下载器与 `cnki-dl` MCP 服务

> 完整一键开通、登录探路、P1→P2 档案锁释放协议与 PDF 目录隔离细则见 `../../references/cnki-and-pdf-guide.md`。
> 如希望检索、严格期刊收录查询与下载合为单个独立 MCP（使用独立档案 `~/.cnki-search-dl-mcp`，无需手动 `logout`），也可直接使用独立项目 [`cnki-search-dl-mcp`](https://github.com/Darry-cpu/cnki-search-dl-mcp)。

## 快速开通（小白一键，免 `uv`、免下 139 MB 内核）

```bash
python ../../scripts/setup_env.py --install
# 或单独开通知网 MCP（检索 + 下载同一独立环境，自动打登录锁/多浏览器/全局共享限速器补丁）：
python ../../scripts/setup_cnki_mcp.py --install --register-mcp
```

即使系统 Python 或 `MIMO_PYTHON` 未装 `playwright`，直接运行 `download.py` 也会自动扫描并无缝委托给本机已装 `playwright` 的虚拟环境（`CNKI_MCP_VENV` / `~/.law-lit-workflow/cnki-venv` / `uv tools` / `PATH` 中知网 CLI 同级环境）。

## 常用命令行用法（大批量优先走命令行，防 MCP 30 秒超时）

```bash
# 查看本机 Playwright 与桌面现有浏览器（Edge / Chrome / Firefox）
python download.py --list-browsers

# 默认单批硬上限 500 / 单日硬上限 3000 / 全局共享限速；撞码/频控/未登录整批即停且不自动弹窗
# 逐篇实时更新 download_manifest.json（state=running -> completed），客户端 -32001 超时 ≠ 失败
python download.py --file urls.txt --out "<本次任务PDF子目录>" --delay 4

# 解决验证或登录后断点续下（可选 --headless 无头模式）
python download.py --file "<本次任务PDF子目录>/failed_urls.txt" --out "<本次任务PDF子目录>"

# 直接指定桌面浏览器、下载格式（pdf / caj / auto）、硬上限或 CDP 直连现有 Chrome
python download.py --file urls.txt --browser msedge --format auto --batch-limit 50 --daily-limit 200 --out "<本次任务PDF子目录>"
python download.py --file urls.txt --cdp-url http://127.0.0.1:9222 --out "<本次任务PDF子目录>"
```

## 环境变量与状态码说明

- 环境变量：`CNKI_MCP_HOME`（默认 `~/.cnki-mcp`）、`CNKI_DL_OUT`（默认 `~/Downloads/知网文献`）、`CNKI_DL_BROWSER`（默认 `auto`）、`CNKI_DL_HEADLESS`（默认关闭，设 `1` 启用无头）、`CNKI_CDP_URL`（可选 CDP 调试地址）、`CNKI_BATCH_LIMIT`（默认 500 篇单批硬上限）、`CNKI_DAILY_LIMIT`（默认 3000 次单日硬上限）、`CNKI_DAILY_WARN`（默认 100 次软提醒）、`CNKI_RATE_LIMIT_RPS`（默认 1.0 次/秒全局限速）、`PLAYWRIGHT_BROWSERS_PATH`（精确匹配当前 Playwright 修订号，错位时优先改此变量或切 Edge/Chrome，无需盲目 `playwright install`）。
- 验证码检测标准：`#tcaptcha_transform_dy` 与验证文案均统一采用**视口相交 + 祖先 `opacity > 0.01`** 判据，杜绝离屏（`y≈-1000000, opacity:0`）隐藏模板误报。
- 精准状态码：`success`、`auth_required`（未登录或 CARSI/SSO 重定向）、`captcha_blocked`（真实可见滑块/安全验证）、`rate_limited`（频控提示）、`permission_denied`（权限不足/未订购/付费页跳转）、`no_download_button`（无对应下载按钮）、`caj_only`（仅 CAJ 无 PDF）、`download_failed`、`invalid_page`、`batch_limit_reached`、`daily_limit_reached`、`skipped_after_block`；所有 PDF 落地均做 `%PDF-` 魔数校验。
- `server.py` 将 `download.py` 封装为 `cnki-dl` MCP 的 `download_papers` 工具（默认 `open_in_desktop_on_block=False`，支持 `background=True` 后台启动免 30 秒超时与 `headless=True`）。
