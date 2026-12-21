# cnki_downloader —— 知网 PDF 下载器（可选组件）

本目录是 `law-lit-workflow` 的可选组件：配合 `cnki-mcp`（只检索、不下载）把已选文献的 PDF
抓到本地任务文件夹。**不装也能跑完整工作流**，只是 P2 要多一步手工下载。

## 它解决什么

`cnki-mcp` 只管检索与题录，不提供全文下载。本工具复用它的浏览器登录态，打开知网文献详情页、
点「PDF下载」，按「标题_作者.pdf」落到指定目录。

- `download.py` —— 下载器本体（命令行，可直接用）
- `server.py` —— 把它包成 MCP 服务器的外壳（`download_papers` 工具）

## 前置（推荐一键自动开通）

1. **最简方式（小白推荐）**：直接在技能根目录运行 `python scripts/setup_env.py --install`（或 `python scripts/setup_cnki_mcp.py --install --register-mcp`），会自动在独立隔离环境 `~/.law-lit-workflow/cnki-venv` 中同时装好 `cnki-mcp`（检索）与 `cnki-dl`（下载），自动打好桌面 Edge/Chrome 复用补丁并写入客户端 MCP 配置。之后运行一次 `python scripts/setup_cnki_mcp.py --login` 完成机构登录即可永久直用。
2. **命令行零依赖切换**：即使当前系统 Python 未安装 `playwright`，只要 `~/.law-lit-workflow/cnki-venv` 已就位，直接用系统 `python download.py ...` 运行时脚本也会自动无缝转交给该独立环境执行。
3. **免装 139 MB 内核**：若本机已安装桌面 Microsoft Edge（Windows 自带）或 Google Chrome，直接跳过 `playwright install chromium`，下载器与 `cnki-mcp` 会自动复用桌面 Edge/Chrome。

## 用法（命令行，推荐）

```bash
# 1) 查看本机已探测到的 Playwright 与桌面现有浏览器（Edge / Chrome / Firefox）
python download.py --list-browsers

# 2) 默认 auto 模式（自动分级尝试 Playwright 内置 → 桌面 Edge → 桌面 Chrome；仍遇风控自动用桌面浏览器打开）
python download.py --file urls.txt --out "<本次任务子文件夹>" --delay 4 --open-in-desktop

# 3) 直接指定桌面现有浏览器（无需安装 Playwright 内置 Chromium）
python download.py --file urls.txt --browser msedge --out "<本次任务子文件夹>" --open-in-desktop
python download.py --file urls.txt --browser chrome --out "<本次任务子文件夹>" --open-in-desktop

# 4) 纯桌面浏览器直开模式（不经过 Playwright，直接用本机日常桌面浏览器打开摘要页人工下载）
python download.py --file urls.txt --browser system --out "<本次任务子文件夹>"
```

## 环境变量

| 变量 | 作用 | 默认 |
|---|---|---|
| `CNKI_MCP_HOME` | 知网浏览器档案根目录 | `~/.cnki-mcp` |
| `CNKI_DL_OUT` | PDF 默认输出目录 | `~/Downloads/知网文献` |
| `CNKI_DL_BROWSER` | 默认首选浏览器（`auto` / `msedge` / `chrome` / `playwright` / `system`） | `auto` |
| `PLAYWRIGHT_BROWSERS_PATH` | Playwright 浏览器目录（仅用内置 Chromium 时需要） | 自动精确匹配版本号 |

## 三个必须知道的行为

1. **顺序不可颠倒**：检索浏览器运行时会独占锁定档案里的 `Cookies`，此时只能退用临时副本，
   而**临时副本带不上登录态**（页面查不到机构名，也就没有「PDF下载」按钮）。
   正确顺序是：检索做完拿全 URL → `cnki-mcp` 的 `logout` 释放档案 → 下载 → 需要检索再 `login`。
   脚本检测到档案空闲时会**直接用原档案**，登录态完整。
2. **详情页标题是「知网节」**，不是「中国知网」。早期版本要求标题含「中国知网」，会把正常页面
   误判为异常，导致一直报「摘要页打开异常」或「未触发下载」。现在只排除 `安全验证`／`验证码`／`404`／`Error`。
3. **少量文献只提供 CAJ**，页面没有「PDF下载」按钮，此时报「未触发下载」属资料本身无 PDF，不是故障。

## 作为 MCP 服务器

`server.py` 用子进程调用 `download.py`（**不要**改成直接调用 `download.main()`：MCP 服务器跑在
asyncio 事件循环里，而 Playwright 的同步 API 在同一循环里会抛
`It looks like you are using Playwright Sync API inside the asyncio loop`）。

注册方式取决于你的 MCP 客户端，命令行等价于：

```
<venv>/bin/python server.py
```

注意单次 MCP 工具调用常有 30 秒上限，而「起浏览器＋开页面＋触发下载」通常超过它。
**批量下载请走命令行**，MCP 工具适合单篇补漏。
