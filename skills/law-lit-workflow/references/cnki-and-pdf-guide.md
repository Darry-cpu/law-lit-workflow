# 知网检索、PDF 下载与存放排障指南（P1 / P2 按需参考）

本文件收录 `cnki-mcp`（自动检索）与 `cnki-dl`（自动下载）的**新电脑一键开通**、登录态探路、多实例锁排障与 PDF 任务目录隔离的完整操作细则。

---

## 零、新电脑一键开通知网 MCP（免 `uv`、自动打补丁、自动写客户端配置）

任何装有 **Python >= 3.11**（推荐 3.12）的新电脑，直接执行以下任一命令即可全自动打通 `cnki-mcp`（知网检索）与 `cnki-dl`（知网下载）：

```powershell
# 方式 1（推荐）：装齐全部写作依赖 + 同步开通知网 MCP + 跑完 40 项自检
python "<技能目录>/scripts/setup_env.py" --install

# 方式 2：单独安装/修复知网 MCP 并自动写入客户端配置文件
python "<技能目录>/scripts/setup_cnki_mcp.py" --install --register-mcp
```

脚本会自动完成以下 6 件事，全程无需手工安装 `uv`、无需手工改源码、无需手敲 JSON：
1. 在 `~/.law-lit-workflow/cnki-venv` 建立独立 Python 虚拟环境并安装 `cnki-mcp`（一套环境自带 `mcp` + `playwright`，同时供 `cnki-mcp` 检索与 `cnki-dl` 下载使用，默认 PyPI 受阻时自动切清华镜像源）；
2. 自动给 `cnki_mcp/server/tool_registry.py` 打好**登录防自锁补丁**（同时兼容 `0.2.0` 与 `0.2.1`），移除 `auth.ensure_login()` 无头抢锁逻辑；
3. 自动给 `cnki_mcp/core/runtime.py` 与 `auth.py` 打好**桌面浏览器通道补丁**：Windows 有自带 Edge 或 Chrome 时自动绑定同一桌面浏览器引擎（`CNKI_BROWSER_CHANNEL` 与 `CNKI_DL_BROWSER` 保持一致以共享 Cookies），直接省去 139 MB Playwright Chromium 下载；
4. 自动初始化 `~/.cnki-mcp/profiles/default` 与 `config.json`，避免新电脑首次启动 `cnki-mcp serve --transport stdio` 因无档案而直接退出；
5. 自动探测并备份后合并写入本机 AI 客户端配置（Antigravity / WorkBuddy / MiMoCode / Cursor / Claude Code / Windsurf；已有插件配置时自动跳过防重复实例），同时打印标准 JSON 供任意其他客户端粘贴；
6. **一次性机构登录**：重启 AI 客户端后，运行一次 `python "<技能目录>/scripts/setup_cnki_mcp.py" --login`（或直接在对话中说“先登录知网”），在弹出的 Edge/Chrome 窗口中完成学校/机构登录一次，登录态即持久化保存。

---

## 一、知网检索（`cnki-mcp`）登录态探测与排障协议

### 1. 只读探路协议（P1 第一动作）

`cnki-mcp` 是单线程浏览器工作队列（`ThreadPoolExecutor(max_workers=1)`）。**能否读到含摘要的文章详情是唯一可靠判据**：

1. **先只读探路**：调用一次 `get-info-by-detail`（传入任一已知法学论文主标题；若带长副标题返回空数组，截短为主标题重查）。
   - **返回记录且含摘要正文** → 会话与机构权限均有效，**直接进入检索，全程严禁再调 `login`**。
   - **返回 `please call login before using browser tools`** → 会话未初始化：**只调一次 `login`**，等待 30 秒后重新探路。
   - **返回 `-32001 Request timed out`** → 不要盲目重复调 `login`！等 30 秒再探一次；若**连续两次探路超时**，立即停止重试并运行体检脚本：
     ```powershell
     python "<技能目录>/scripts/cnki_preflight.py"
     ```
2. **机构权限核验**：若探路只返回题录而无摘要，或提示试用/个人登录，请用户在弹出的 Chrome for Testing 窗口内完成机构登录，确认后再检索。
3. **串行调用纪律**：**每次工具调用批次只发一个 `cnki-mcp` 请求**，不要与同服务器或其他 MCP 工具并发混发（单点超时会拖垮整批调用）。`search-issn`、`list-journal` 同样依赖浏览器会话，不能用作离线探活；集刊（如《刑法论丛》）无标准期刊 ISSN，不要调 `list-journal`。

### 2. 连续超时的两大真实根因与处置

1. **根因 A：客户端累积了多个 `cnki-mcp` 实例互抢同一档案单例锁（最常见复发源）**
   - 每次新建会话或手动重载 MCP，部分宿主会新起一个 `cnki-mcp` 进程而不退出旧实例，多个实例争抢 `~/.cnki-mcp/profiles/default/lockfile`。
   - **处置**：运行 `python "<技能目录>/scripts/cnki_preflight.py" --fix`（自动保留最新实例、清理多余实例与孤儿浏览器，绝不误杀当前活链浏览器）。**切忌靠反复点「重载」排障**——重载只会再多起一个实例。
2. **根因 B：上游 `cnki_mcp` 未打补丁时的 `auth.ensure_login()` 无头预检自锁**
   - 上游 `cnki_mcp/core/auth.py` 在 `login` 工具内会另起一个 headless Chromium 打开**同一个档案目录**检查登录态，只要有残留浏览器就会等单例锁直至 30 秒超时。
   - `cnki_preflight.py` 会自动检测本机安装的 `tool_registry.py` 与 `runtime.py` 补丁状态。若显示「未打补丁」或变量笔误，**无需手工编辑源码**，直接运行一条命令一键幂等修补（自动先备份 `.bak`）：
     ```powershell
     python "<技能目录>/scripts/setup_cnki_mcp.py" --patch
     ```
   - 若 `--fix` 后仍卡死，再执行 `python "<技能目录>/scripts/cnki_preflight.py" --restart-mcp` 结束整条服务链，随后在客户端手动重开该 MCP 服务器。

---

## 二、P1 → P2 检索转下载的四步铁律

检索浏览器运行期间会独占锁定档案根目录 `lockfile` 及 `Default/Network/Cookies`；此时下载器若退用临时副本，往往带不上机构登录态（页面无「PDF下载」按钮）。**严禁边检索边下载**，必须按以下四步执行：

1. **P1 检索拿全 URL**：完成全部轮次检索与用户筛选，将入选文献的知网摘要页链接（`https://kns.cnki.net/kcms2/article/abstract?v=...`）全部写入 `plan/sources.md`；
2. **`logout` 释放档案锁**：调用 `cnki-mcp` 的 `logout` 工具正常关闭检索浏览器（**不要**粗暴 `Stop-Process -Name chrome` 杀进程）；
3. **P2 批量下载 PDF**：此时 `cnki_preflight.py` 显示 `lockfile：空闲`，下载器会直接复用原档案完整机构登录态；
4. **按需重登**：若后续还需补检文献，下载完毕后再调用 `login`。

---

## 三、`cnki-dl` 与命令行批量下载器用法

- **单篇或少量补漏（MCP 工具）**：调用 `cnki-dl` 服务器的 `download_papers(urls=[...], out_dir="<本次任务PDF子文件夹绝对路径>")`。注意宿主对单次 MCP 工具常设 30 秒上限，大批量下载易触发客户端超时。
- **大批量下载（推荐走随附命令行脚本，不锁死 Playwright 内置浏览器）**：先把 URL 每行一条写入临时 `urls.txt`（避免超长 `v=` 参数在 PowerShell 命令行中被截断），再运行：
  ```powershell
  # 默认 --browser auto 自动在 Playwright 内置与桌面 Edge / Chrome 间分级回退；
  # 加 --open-in-desktop 后，若全部自动通道仍命中风控，自动调用本机日常桌面浏览器打开失败链接供人工完成下载
  python "<技能目录>/scripts/cnki_downloader/download.py" --file urls.txt --out "<本次任务PDF子文件夹绝对路径>" --delay 4 --open-in-desktop
  ```
  - 若本机未装 Playwright 内置 Chromium 或内置浏览器频繁触发风控，可直接传 `--browser msedge`、`--browser chrome`、`--browser-exe "<桌面浏览器路径>"`，或直接传 `--browser system` 调用桌面现有浏览器直开摘要页（复用用户平时已登录的机构会话），下载后归入本次任务子目录即可。
- **已知资料性边界**：
  - 知网文献详情页标题为「知网节」，随附 `download.py` 已针对性适配，仅在跳转「安全验证／验证码」（需用户在弹出窗口点选验证）或 `404 / Error` 时报错；
  - 极少数早期文献在知网仅提供 CAJ 格式、无「PDF下载」按钮，报「未触发下载」属源库无 PDF，改由用户手工补给或剔除；
  - 下载落地后若文件名含特殊字符，建议统一重命名为 `D01_作者_短题名.pdf` 并更新 `plan/sources.md` 的绝对路径列。

---

## 四、PDF 存放与任务隔离规则（去 Zotero 化主流程）

1. **唯一权威存放位置**：`%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`（例如 `C:\Users\<用户名>\Downloads\知网文献\2026-12-11_认罪认罚从宽的规范性审查\`）。
   - 日期取任务启动当天 `YYYY-MM-DD`，主题取 P0 确认的研究问题短名（去标点、≤20 字）。
   - **每次任务独立一格，严禁混用根目录或其他任务子文件夹**；唯一例外是跨会话断点续作时，严格沿用 `plan/HANDOVER.md` 已登记的旧子文件夹路径。
2. **PDF 绝不复制进项目工作目录**：项目工作目录内只保留文本派生物（`reading/*.md`、`reading/paged/*.md`、`reading/cards/*.md`）。
3. **外部补给 PDF 先归档后读取**：用户自行下载或聊天补给的 PDF，第一步先移入/存入本次任务子文件夹并在 `plan/sources.md` 登记绝对路径，P3 与 P3.5 一律按 `plan/sources.md` 登记路径读取，严禁直读随时会被清理的临时目录。
4. **页码缺失补救**：若 `cnki-mcp` 返回 `pages: null`，直接从下载好的 PDF 首页刊眉/版记核对起止印刷页码，或从知网摘要页「引用」导出 GB/T 7714 引文补齐。
5. **可选附注（Zotero）**：主流程不依赖 Zotero，不得因未安装或未启动 Zotero 阻塞任何环节。若用户个人希望顺带同步 Zotero，可在下载后自行或通过 `zotero-mcp` 挂载，并在 `plan/sources.md` 附加可选 `itemKey` 列。
