# 知网检索、PDF 下载与存放排障指南（P1 / P2 按需参考）

本文件收录知网检索与 PDF 下载的**新电脑一键开通**（内置 `cnki-mcp` + `cnki-dl` 双服务，或可选独立一体化 [`cnki-search-dl-mcp`](https://github.com/Darry-cpu/cnki-search-dl-mcp)）、登录态探路、多实例锁排障、下载清单断点续下与 PDF 任务目录隔离的完整操作细则。

---

## 零、新电脑一键开通知网 MCP（免 `uv`、自动打补丁、自动写客户端配置）

任何装有 **Python >= 3.11**（推荐 3.12）的新电脑，直接执行以下任一方式即可全自动打通知网检索与下载：

```powershell
# 方式 1（推荐）：装齐全部写作依赖 + 同步开通知网 MCP + 跑完自检
python "<技能目录>/scripts/setup_env.py" --install

# 方式 2：单独安装/修复内置 cnki-mcp + cnki-dl 并自动写入客户端配置文件
python "<技能目录>/scripts/setup_cnki_mcp.py" --install --register-mcp

# 方式 3（可选一体化单服务）：直接安装独立开源包 cnki-search-dl-mcp（v0.4.0+）
# 检索 + 严格期刊收录查询（非精确匹配返回候选 + 收录标签带年份口径）+ 撞码即停/硬上限 PDF 下载合为单个 MCP，
# 使用独立档案 ~/.cnki-search-dl-mcp 不与旧版冲突，setup --register-mcp 会自动移除旧 cnki-mcp/cnki-dl 条目只留一个入口
pip install git+https://github.com/Darry-cpu/cnki-search-dl-mcp.git
cnki-search-dl-mcp setup --register-mcp
cnki-search-dl-mcp login
```

方式 1/2 脚本会自动完成以下 6 件事，全程无需手工安装 `uv`、无需手工改源码、无需手敲 JSON：
1. 在 `~/.law-lit-workflow/cnki-venv` 建立独立 Python 虚拟环境并安装 `cnki-mcp`（一套环境自带 `mcp` + `playwright`，同时供 `cnki-mcp` 检索与 `cnki-dl` 下载使用，默认 PyPI 受阻时自动切清华镜像源）；
2. 自动给 `cnki_mcp/server/tool_registry.py` 打好**登录防自锁补丁**（同时兼容 `0.2.0` 与 `0.2.1`），移除 `auth.ensure_login()` 无头抢锁逻辑，并同步给 `cnki_mcp/core/ratelimit.py` 打好**全局共享限速器补丁**（修复上游每次新建 `RateLimiter()` 导致 1 次/秒限速失效的问题）；
3. 自动给 `cnki_mcp/core/runtime.py` 与 `auth.py` 打好**桌面浏览器通道补丁**：Windows 有自带 Edge 或 Chrome 时自动绑定同一桌面浏览器引擎（`CNKI_BROWSER_CHANNEL` 与 `CNKI_DL_BROWSER` 保持一致以共享 Cookies），直接省去 139 MB Playwright Chromium 下载；
4. 自动初始化 `~/.cnki-mcp/profiles/default` 与 `config.json`，避免新电脑首次启动 `cnki-mcp serve --transport stdio` 因无档案而直接退出；
5. 自动探测并备份后合并写入本机 AI 客户端配置（Antigravity / WorkBuddy / MiMoCode / Cursor / Claude Code / Windsurf / Cline 等；**客户端配置中请在「独立 `cnki-search-dl`」与「内置 `cnki-mcp` + `cnki-dl`」间二选一，只留一套入口**），同时打印标准 JSON 供任意其他客户端粘贴；
6. **一次性机构登录**：重启 AI 客户端后，运行一次 `python "<技能目录>/scripts/setup_cnki_mcp.py" --login`（或直接在对话中说“先登录知网”），在弹出的 Edge/Chrome 窗口中完成学校/机构登录一次，登录态即持久化保存。

---

## 一、知网检索（`cnki-mcp` / `cnki-search-dl`）登录态探测与排障协议

### 1. 只读探路协议与检索式纪律（P1 第一动作）

`cnki-mcp` / `cnki-search-dl` 是单线程浏览器工作队列（`ThreadPoolExecutor(max_workers=1)`）。**能否读到含摘要的文章详情是唯一可靠判据**：

1. **先只读探路**：调用一次 `get-info-by-detail`（传入任一已知法学论文主标题；若带长副标题返回空数组，截短为主标题重查）。
   - **返回记录且含摘要正文** → 会话与机构权限均有效，**直接进入检索，全程严禁再调 `login`**。
   - **返回 `please call login before using browser tools`** → 会话未初始化：**只调一次 `login`**，等待 30 秒后重新探路。
   - **返回 `-32001 Request timed out`** → 不要盲目重复调 `login`！等 30 秒再探一次；若**连续两次探路超时**，立即停止重试并先运行**只读**体检脚本排查原因并向用户汇报（**不要让 AI 自动执行 `--fix` 或 `check-status(fix=true)`**）：
     ```powershell
     python "<技能目录>/scripts/cnki_preflight.py"
     ```
2. **字段语义差异与多词拼接警示（高危避坑）**：
   - **`subject`（`SU=` 主题）≠ `keywords`（`KY=` 关键词）**：`subject` 同时覆盖篇名、关键词与摘要，是法学主题检索**唯一默认首选**；`keywords` 仅匹配作者标引的关键词字段，口径极窄，切勿用 `keywords` 替代 `subject`。
   - **严禁在同一个中文检索字段（`subject` 或 `keywords`）里用空格拼接多个词**：底层专业检索会将其拼成字面短语（如 `KY='旅游合同解除 必要费用 退还 举证'`），知网**不会报错，但会静默召回与主题完全无关的高被引文献**（如知识产权、刑事诉讼等无关论文）！多概念组合必须拆分到不同字段（如 `subject="旅游合同解除"` + `abstract="必要费用"`），或改用 `easy-search`（独立 `cnki-search-dl-mcp` v0.4.1+ 服务端已直接拦截报错）。
   - **检索链接时效（约 10 分钟）**：知网检索结果返回的 `v=` 摘要页 URL 具有短时效性（`get-info-from-url` 缓存默认 10 分钟，独立 `cnki-search-dl-mcp` 已延长本地缓存至 1 小时，但知网服务端 `v=` 令牌本身仍会在约 10–30 分钟失效）。拿到 URL 后应**尽快进入 P2 批量下载，先落盘 PDF 再补写详细台账**；若个别链接过期返回 `invalid_page`，用题名通过 `get-info-by-detail` 重新获取新鲜 `v=` URL 后再续下。
3. **串行调用与严格期刊核验纪律**：**每次工具调用批次只发一个知网 MCP 请求**，不要与同服务器或其他 MCP 工具并发混发（单点超时会拖垮整批调用）。`search-issn`、`list-journal`、`check-journal-index` 同样依赖浏览器会话，不能用作离线探活；集刊（如《刑法论丛》）无标准期刊 ISSN，不要调 `list-journal`。调用 `cnki-search-dl-mcp` 的 `check-journal-index` 时，若返回 `exact_match=false`（标注「非精确匹配」）与 `candidates` 列表，**严禁猜测第一条**，必须交用户确认精确刊名或详情页 URL 后再查；汇报核心收录时必须保留**年份口径**（或标明「未标明年份」）。

### 2. 连续超时的两大真实根因与处置

1. **根因 A：客户端累积了多个同类知网 MCP 实例互抢同一档案单例锁（最常见复发源）**
   - 每次新建会话或手动重载 MCP，部分宿主会新起一个实例而不退出旧实例，多个实例争抢同一档案目录的 `lockfile`（内置 `cnki-mcp` 用 `~/.cnki-mcp`，独立 `cnki-search-dl-mcp` 用独立目录 `~/.cnki-search-dl-mcp` 互不冲突）。
   - **处置**：先用只读体检确认，经用户同意后由用户运行 `python "<技能目录>/scripts/cnki_preflight.py" --fix`（仅清理同类多余实例与孤儿浏览器，**绝不跨服务误杀旧版 `cnki-mcp` 或新版 `cnki-search-dl-mcp`**）。**切忌靠反复点「重载」排障**——重载只会再多起一个实例。
2. **根因 B：上游 `cnki_mcp` 未打补丁时的 `auth.ensure_login()` 无头预检自锁**
   - 运行一条命令一键幂等修补（自动先备份 `.bak`）：
     ```powershell
     python "<技能目录>/scripts/setup_cnki_mcp.py" --patch
     ```
   - 若 `--fix` 后仍卡死，再执行 `python "<技能目录>/scripts/cnki_preflight.py" --restart-mcp` 结束整条服务链，随后在客户端手动重开该 MCP 服务器。

---

## 二、P1 → P2 检索转下载的四步铁律

检索浏览器运行期间会独占锁定档案根目录 `lockfile` 及 `Default/Network/Cookies`；此时下载器若退用临时副本，往往带不上机构登录态（页面无「PDF下载」按钮）。**严禁边检索边下载**，必须按以下四步执行（如使用独立一体化 `cnki-search-dl-mcp` 或启用 `CNKI_CDP_URL` 直连现有 Chrome，可由服务端自动释锁或免锁共享）：

1. **P1 检索拿全 URL**：完成全部轮次检索与用户筛选，将入选文献的知网摘要页链接（`https://kns.cnki.net/kcms2/article/abstract?v=...`）全部写入 `plan/sources.md`；
2. **`logout` 释放档案锁**：调用 `cnki-mcp` 的 `logout` 工具正常关闭检索浏览器（**不要**粗暴 `Stop-Process -Name chrome` 杀进程）；
3. **P2 批量下载 PDF**：此时 `cnki_preflight.py` 显示 `lockfile：空闲`，下载器会直接复用原档案完整机构登录态；
4. **按需重登**：若后续还需补检文献，下载完毕后再调用 `login`。

---

## 三、`cnki-dl` 与命令行批量下载器用法（含清单、断点续下与日频保护）

- **使用哪个 Python 解释器运行 `download.py`**：`download.py` 依赖 `playwright`，系统全局 Python 或客户端自带 `MIMO_PYTHON` 通常未安装 `playwright`。推荐直接运行 `~/.law-lit-workflow/cnki-venv/Scripts/python.exe`（macOS/Linux 为 `bin/python`）或已安装 `cnki-mcp` / `cnki-search-dl-mcp` 的 `uv` 虚拟环境 Python；新版 `download.py` 在检测到当前解释器缺 `playwright` 时也会**自动扫描并委托**给 `cnki-venv` / `uv tools` / `PATH` 中知网 CLI 同级环境（可通过 `CNKI_MCP_VENV` 指定）。
- **单篇或少量补漏（MCP 工具）**：调用 `cnki-dl` 的 `download_papers(urls=[...], out_dir="<本次任务PDF子文件夹绝对路径>")`（默认 `open_in_desktop_on_block=False` 不自动弹窗；支持 `background=True` 秒级转后台避免 30 秒超时、`headless=True` 可选无头、`file_format="pdf"|"caj"|"auto"`、`cdp_url`、`batch_limit`、`daily_limit`）。
- **客户端 `-32001` 超时 ≠ 下载失败（关键排障）**：多数 MCP 客户端单次工具调用约 **30 秒超时**，而启动浏览器并下载多篇文献必然超过 30 秒。**返回 `-32001 Request timed out` 后后台下载进程仍在继续执行**，绝不能当作失败立刻重发整批（重发会触发重复下载并累积多个僵尸 `server.py` 互抢锁）。正确做法：多篇批量下载优先传 `background=True` 或走命令行 `--file`；若同步调用遇到超时，**等待片刻后直接查看目标目录中的 `download_manifest.json`（`state="running"` 表示仍在跑并带 `processed/total` 进度，`"completed"` 表示已结束）与已落地 PDF**，再决定是否用 `failed_urls.txt` 补漏。
- **大批量下载（推荐走随附命令行脚本）**：先把 URL 每行一条写入临时 `urls.txt`（避免超长 `v=` 参数在 PowerShell 中被截断），再运行：
  ```powershell
  # 默认单批硬上限 500 / 单日硬上限 3000 / 全局共享限速（1 次/秒）；撞码/频控/未登录整批即停且不自动弹窗
  # 逐篇实时更新 download_manifest.json（state=running -> completed）并在有失败时写出 failed_urls.txt
  python "<技能目录>/scripts/cnki_downloader/download.py" --file urls.txt --out "<本次任务PDF子文件夹绝对路径>" --delay 4

  # 完成人工验证或机构登录后，直接用 failed_urls.txt 断点续下（可选 --headless 无头模式）
  python "<技能目录>/scripts/cnki_downloader/download.py" --file "<本次任务PDF子文件夹绝对路径>/failed_urls.txt" --out "<本次任务PDF子文件夹绝对路径>"

  # 可选：CDP 直连日常已登录 Chrome（chrome.exe --remote-debugging-port=9222）
  python "<技能目录>/scripts/cnki_downloader/download.py" --file urls.txt --cdp-url http://127.0.0.1:9222 --out "<本次任务PDF子文件夹绝对路径>"
  ```
- **真滑块 vs 隐藏模板区分与精准状态分类**：
  - 知网详情页会预加载腾讯滑块 DOM 模板并藏在离屏位置（`y ≈ -1000000px`、`opacity: 0`）。Playwright 原生 `locator.is_visible()` 不判视口也不看 `opacity` 会产生误报；新版已将 `#tcaptcha_transform_dy` 与验证文案**统一为浏览器端「视口相交 + 祖先 `opacity > 0.01`」判据**，彻底杜绝离屏隐藏模板误报（仅当滑块/提示真实出现在当前可见视口且不透明时才记 `captcha_blocked`）。
  - 精准区分 `success`、`auth_required`（`.icon-notlogged` 未登录或跳转 `fsso.cnki.net` / `login.cnki.net` / 高校 CARSI/SSO 认证页）、`captcha_blocked`、`rate_limited`（频控/访问过于频繁文案）、`permission_denied`（机构未订购/权限不足/付费页跳转）、`no_download_button`（无对应下载按钮）、`caj_only`（仅 CAJ 无 PDF）、`download_failed`、`invalid_page`、`batch_limit_reached`、`daily_limit_reached`、`skipped_after_block`；
  - **撞码/频控/未登录整批立即停止**：遇到第一篇 `captcha_blocked`、`rate_limited` 或 `auth_required` 立即中止整批（绝不继续请求后续篇目，绝不切换多浏览器重试，默认不自动弹窗），剩余未尝试链接记为 `skipped_after_block` 并写入 `failed_urls.txt`；即使显式开启 `--open-in-desktop`，也最多打开 5 个标签页并带 0.5 秒间隔；
  - 所有落地 PDF 强制校验非空且文件头为 `%PDF-`，拦截 HTML 验证/登录/权限页伪装；
  - **双重硬刹车 + 全局限速**：默认单批硬上限 **500 篇**（`CNKI_BATCH_LIMIT` / `--batch-limit`）、单日硬上限 **3000 次**（`CNKI_DAILY_LIMIT` / `--daily-limit`，满 **100 次**先发软提醒 `CNKI_DAILY_WARN`），配合全局共享限速器（默认 `CNKI_RATE_LIMIT_RPS=1.0`），到上限即停防止账号风控冻结。
- **`PLAYWRIGHT_BROWSERS_PATH` 多缓存版本错位排障**：
  - 若本机存在多份 `ms-playwright` 缓存（例如默认 `%LOCALAPPDATA%\ms-playwright` 只有 `chromium-1259`，而 `uv` 环境的 Playwright 期望 `chromium-1248` 且位于 `D:\ms-playwright`），Playwright 自身会抛出误导性的 `Executable doesn't exist ... Please run playwright install`。**切勿盲目重下 139 MB 内核**：运行 `python "<技能目录>/scripts/cnki_preflight.py"` 会直接指出错位目录与期望修订号，设置 `PLAYWRIGHT_BROWSERS_PATH=<匹配缓存目录>` 或直接传 `--browser msedge` / `--browser chrome` 复用桌面浏览器即可。

---

## 四、PDF 存放与任务隔离规则（去 Zotero 化主流程）

1. **唯一权威存放位置**：`%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`。
   - 日期取任务启动当天 `YYYY-MM-DD`，主题取 P0 确认的研究问题短名（去标点、≤20 字）。
   - **每次任务独立一格，严禁混用根目录或其他任务子文件夹**；唯一例外是跨会话断点续作时，严格沿用 `plan/HANDOVER.md` 已登记的旧子文件夹路径。
2. **PDF 绝不复制进项目工作目录**：项目工作目录内只保留文本派生物（`reading/*.md`、`reading/paged/*.md`、`reading/cards/*.md`）。
3. **外部补给 PDF 先归档后读取**：用户自行下载或聊天补给的 PDF，第一步先移入/存入本次任务子文件夹并在 `plan/sources.md` 登记绝对路径，P3 与 P3.5 一律按 `plan/sources.md` 登记路径读取，严禁直读随时会被清理的临时目录。
4. **页码缺失补救**：若检索返回 `pages: null`，直接从下载好的 PDF 首页刊眉/版记核对起止印刷页码，或从知网摘要页「引用」导出 GB/T 7714 引文补齐。
5. **可选附注（Zotero）**：主流程不依赖 Zotero，不得因未安装或未启动 Zotero 阻塞任何环节。
