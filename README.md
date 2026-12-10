# law-lit-workflow

法学文献**检索 → 下载存盘 → 转 MD → 页码锚点 → 精读 → 综合 → 证据映射 → 写作 → 引注 → Word → 去 AI 味＋版式清理 → 交付校验**的端到端工作流 Skill，面向 MiMoCode / MiMo Desktop（及其他兼容 MiMoCode 技能格式的 agent）。

一条触发语跑完整条流水线；内置法学期刊白名单、多技能编排规则、10 个配套脚本、1 个可选下载器组件、一套自检脚本与样例夹具。

> **本版为 2026-11-21 修订**：P7 新增「摘要与关键词写作」，以 `law-abstract-writing` 为权威（四步公式、零自我指称禁语、篇幅 300～400 字／学位 ≤500）；`papercheck.py` 摘要上限同步调整。上一版（2026-11-16）替换写作约束技能。差异见文末「更新记录」。
>
> **本版再修订（2026-11-21，三技能整合）**：P0 新增四问过滤选题硬门槛（真实存在／尚未解决／有研究价值／现在能完成）；P1 新增检索日志（可复现）；P7 新增「规范位阶与目的役使」「段首定理与标题标准」两条论证结构约束，并新增**线 C 实证论文（经验研究设计线）**，以 `legal-empirical-research-agent` 为权威约束层；P9.5 新增结构级质检（四问回头看）与投稿前五查。另：SKILL.md 内本机实测路径已脱敏为 `<user>` / `<数据盘>` 占位符。
>
> **本版为 2026-12-07 修订（不再入库 Zotero）**：P2 取消 Zotero 入库与挂附件环节，知网下载的 PDF **直接存本地下载文件夹，且每次任务一个独立子文件夹**（`%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`）；Zotero 相关段落降级为「可选附注」，不参与主流程，未安装／未启动也不得阻塞任何阶段。差异见文末「更新记录」。

## 解决什么问题

1. **检索质量靠经验**：内置 CLSCI / CSSCI / 北大核心三大体系期刊白名单（约 70 刊并集）、近五年限定、自动排除学位论文与报纸的硬规则；命中不足 8 篇自动逐级放宽。
2. **多技能各说各话**：把选题、检索、精读、综合、证据映射、写作、引注、Word 产出涉及的 8+ 个 skill 的调用顺序、阶段产物契约与冲突裁决一次定死（含"投稿期刊体例优先于通用引注手册"）。
3. **工具排坑**：知网检索／下载 MCP 的登录态探测协议、参数坑、并发限制，以及"PDF 存本地下载文件夹、每次任务一个子文件夹"的存放规则，全部记录在案（Zotero 已降为可选）。
4. **页码可复核**：内置**页码锚点**环节，把 PDF 物理页映射为印刷页，使每条脚注的页码都能回源核对——这是页下注体例的硬前提，也是初版最容易断掉的一环。
5. **交付有机械校验**：字数／摘要／关键词／脚注闭环、引注体例、正文加粗、真页下注四要件、**渲染看图**五项，缺一不可。
6. **可自检、可移植**：脚本自包含、不写死本机路径；装完跑一次自检即知是否可用，缺依赖时会指出缺哪一组库并给出补救命令。

## 项目概况与现状（归档说明）

**定位**：给 AI 助手（任何支持 `SKILL.md` 的客户端）用的一条龙法学文献工作流——从选题确认到交付 Word，
中间每一步都有阶段产物与硬门控，换一次任务只需换研究问题，流程本身不动。

**当前状态（截至 2026-12-10）**

| 项 | 状态 |
|---|---|
| 工作流本体 | P0–P9.5 全流程可跑，门控 1—5 生效 |
| 配套脚本 | `scripts/` 下 10 个 ＋ `scripts/cnki_downloader/` 可选组件（下载器＋MCP 外壳） |
| 自检 | `tests/skilltest.py` 共 19 项，装完先跑一遍 |
| 知网检索链路 | 本机已修复并实测通过（含 `login` 补丁，见「已知限制」第 2 条） |
| PDF 下载链路 | 实测通过：检索→取 URL→落盘，成功得到 10 页 / 834 KB 的真实 PDF |
| 近期实绩 | 一篇刑法论文（约 1.23 万字、52 条真页下注）已按本流程从检索跑到 Word 交付 |

**已知限制（接手前务必知道）**

1. **知网 MCP 是单线程**：`BrowserWorker` 用 `ThreadPoolExecutor(max_workers=1)`，任何一个浏览器操作卡住，
   后续检索与详情调用全部排队到工具 30 秒上限而超时。
2. **上游 `login` 有两处坑**：`auth.ensure_login()` 为「检查登录态」会**另起一个 headless 浏览器**
   打开**同一个档案目录**，与主浏览器抢 Chromium 单例锁；只要存在残留浏览器，该检查就等锁到超时。
   本机已打补丁（`tool_registry.py` 去掉该无头预检，原件备份 `tool_registry.py.bak`，源码在
   `~/.local/share/mimocode/mcp-servers/cnki-mcp`，用 `uv pip install --python <venv> <该目录>` 装入；
   **不要** `uv tool install --reinstall`，会丢补丁）。
3. **并发实例会复发**：桌面端每次新建会话/重载都会再起一个 `cnki-mcp` 实例，旧的从不退出；
   多实例互抢同一份档案锁。出现「明明已登录却连续超时」时，**先跑 `scripts/cnki_preflight.py` 看实例数**，
   不要靠反复重载（重载只会再加一个实例）。
4. **下载前必须先释放档案**：检索浏览器会独占锁定 `Cookies`，此时下载只能退用临时副本、而临时副本带不上
   登录态。正确顺序：检索做完拿全 URL → `logout`（不是杀进程）→ 批量下载 → 需要检索再 `login`。
5. **部分文献只提供 CAJ**：页面无「PDF下载」按钮，报「未触发下载」属资料本身无 PDF，不是故障。
6. **MCP 下载工具受 30 秒调用上限**：整条下载流程通常超过它，**批量下载走命令行**，MCP 工具适合单篇补漏。
7. **检索年份是滚动的**：按「当前年−5 至当前年」以系统日期计算，不写死具体年份。

**维护要点**

- 体检与复位：`& $MIMO_PYTHON scripts/cnki_preflight.py`（只读）；
  `--fix` 保留最新实例并清僵尸（孤儿浏览器／重复下载服务／多余检索实例）；
  `--restart-mcp` 结束整条链，之后**须到客户端手动重载**，否则工具变 `Not connected`。
- 两处下载器副本（技能内 `scripts/cnki_downloader/` 与本机安装目录）改动后须同步，否则会分叉。
- 排错别指望客户端日志：其中通常不含 MCP 服务端输出。

**归档产物结构**（每个任务是独立目录，项目内只留派生物）

| 目录／文件 | 内容 |
|---|---|
| `plan/` | 选题三件套（`project-overview`／`outline`／`progress`）、检索日志与候选表、`sources.md` 文献台账、`evidence-map.md` 证据映射、`HANDOVER.md` 断点续作记录 |
| `reading/` | 转出的 Markdown；`reading/paged/` 为带印刷页码的**精读主源**；`reading/cards/` 为单篇精读卡 |
| `synthesis/` | 多文档综合摘要、分组证据行 |
| `output/` | 定稿 `.md`、`.docx`（真页下注），以及另存的 `_去AI味版`（不覆盖原稿） |

- **PDF 不入库**：原文存 `%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`，每次任务一格；
  项目内只保留转出的 Markdown 与卡片。

## 流程一览（P0–P9.5）

| 阶段 | 执行者 | 产出物 |
|------|--------|--------|
| P0 选题确认 | brainstorming-research ＋ humanities-thesis ＋ 四问过滤（选题硬门槛） | `plan/project-overview.md` 等 |
| P1 检索 | 知网 MCP ＋ 期刊白名单 | `plan/literature-search.md`（候选表，用户筛选） |
| P2 下载与全文 | cnki-dl（知网 PDF 下载到本次任务子文件夹）＋ 用户交回兜底 | 任务 PDF 子文件夹；`plan/sources.md` |
| P3 转 Markdown | `scripts/mdconvert.py` | `reading/*.md` |
| **P3.5 页码锚点** | `scripts/pdfpages.py` | **`reading/paged/*.md`（精读主源）** |
| P4 单篇精读 | paper-reading（法学适配，规模化时并行子代理） | `reading/cards/*.md` |
| P5 综合归纳 | multi-document-summarization | `synthesis/综合摘要.md` |
| P6 证据映射 | literature-review（硬门控） | `plan/evidence-map.md` |
| P7 写作 | 综述线 / 论文线 / 实证线（线 C 加载 legal-empirical-research-agent）＋ writing-law / paper-orchestration ＋ anti-defensive-writing / law-paper-opening-ending（按需） | 草稿 `.md` |
| P8 引注规范化 | csl-citation ＋ `scripts/citecheck.py` | 定稿 `.md` |
| P9 产出 Word | docx-official ＋ `scripts/md2docx.py`（真页下注） | `output/*.docx` |
| **P9.4 去 AI 味＋版式清理** | legal-paper-framework-humanizer-zh ＋ `scripts/stripbold.py` | **另存 `output/*_去AI味版.*`（不覆盖原稿）** |
| **P9.5 交付校验** | `scripts/papercheck.py`／`citecheck.py`／`docxcheck.py` ＋ 渲染看图 ＋ 四问回头看/投稿前五查（人工结构质检） | 校验通过记录 |

## 前置依赖

**宿主**

- [MiMo Desktop](https://github.com/XiaomiMiMo) / MiMoCode（技能宿主，本技能遵循其技能目录规范）

**工具（MCP）**

- 知网检索 MCP：如 cnki-mcp（需机构登录态）——任何能按主题／期刊／年份检索知网的工具均可，替换 SKILL.md 中 P1 的具体调用即可
- 知网下载 MCP：如 cnki-dl（`download_papers`，复用 cnki-mcp 的登录态）——任何能把摘要页 URL 批量下载为 PDF 的方式均可；
  **PDF 落在本地下载文件夹，不导入文献管理软件**
- Zotero ＋ Zotero MCP（**可选**）：想让 Zotero 顺带管理文献时自行挂附件；本流程不依赖它，也不会因它未安装或未启动而阻塞任何阶段

**Python 运行时**（两个角色，可装在同一解释器上）

| 角色 | 需要的库 | 用于 |
|------|----------|------|
| docx 组 | `pypdf`、`python-docx`、`lxml` | P3.5 页码锚点、P9 生成 Word、P9.4／P9.5 校验 |
| 转换组 | `markitdown` | P3 PDF → Markdown |

```bash
<解释器> -m pip install pypdf python-docx lxml      # docx 组
<解释器> -m pip install markitdown                  # 转换组
```

MiMo Desktop 用户的 `$MIMO_PYTHON` 已预装 docx 组，只需另装 `markitdown` 即可齐备。
**自检脚本会自动探测哪个解释器能 import 哪一组，不需要改脚本里的路径。**

**docx → PDF 渲染**（P9.5 的渲染看图需要）

- LibreOffice：`soffice --headless --convert-to pdf --outdir <目录> <文件>`
- Windows 备用：WPS COM（`KWPS.Application` ＋ `ExportAsFixedFormat($pdf, 17)`），见 SKILL.md 速查

**配套技能**（本工作流编排的对象，按需安装）

brainstorming-research、paper-reading、multi-document-summarization、literature-review、writing-law、humanities-thesis、paper-orchestration、csl-citation、docx-official、legal-paper-framework-humanizer-zh、anti-defensive-writing、law-paper-opening-ending

**三技能整合（2026-11-21）**：本工作流的增量已吸收 `legal-academic-writing-agent`（规范写作全流程）与 `legal-research-and-writing`（检索精读基础设施）两技能的要点；`legal-empirical-research-agent`（法学经验研究设计）作为**线 C 实证论文的权威约束层**被引用，见配套仓库 `legal-skill-collection`。

> 最后两个为**按需**技能：其核心要求（结论铁律、人称与自限语句、首尾结构要点）已内嵌 SKILL.md 的 P7 通用约束，
> 装不到也不影响流程运行，缺的只是完整版细则。

## 安装

**必须复制整个文件夹**（只复制 SKILL.md 会缺脚本与自检）：

```bash
# 全局（所有会话可用）
git clone <this-repo>
cp -r law-lit-workflow/skills/law-lit-workflow ~/.config/mimocode/skills/

# 或项目级
cp -r law-lit-workflow/skills/law-lit-workflow <你的项目>/.mimocode/skills/
```

新会话自动生效（无需注册）。输入 `/law-lit-workflow` 或说触发语即可：

> "按工作流检索'××主题'的论文" / "跑文献工作流" / "写法学文献综述"

## 自检（装完先跑一遍）

```bash
& $MIMO_PYTHON <技能目录>/tests/skilltest.py
```

自检共 **19 项**：6 项安装完整性 ＋ 2 项运行时探测 ＋ 11 项端到端冒烟，
**完全自包含**（使用 `tests/assets/` 下自带的样例 PDF／成稿／精读卡，不依赖任何外部项目、不联网）。
任何 FAIL 都不要带病开跑正文流程。

缺依赖时它会**分别**指出缺的是 `pypdf＋python-docx` 还是 `markitdown`、影响哪些阶段，
并给出 pip 命令与降级规则——报错可照做，不会只说一句"缺依赖"。

## PDF 的存放规则（重要）

- **下载的论文 PDF 存本地下载文件夹，且每次任务一个独立子文件夹**：
  `%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`
  （如 `2026-12-07_认罪认罚从宽的规范性审查\`）。日期取任务开始当天，主题取 P0 已确认的研究问题短名（去标点、≤20 字）。
- **不同任务绝不共用子文件夹**：同一主题隔几天再跑也是新日期、新文件夹。
  **唯一例外是续作**——按 `plan/HANDOVER.md` 里记的路径沿用旧子文件夹，不新建、也不搬动已下载的 PDF。
- **不要把 PDF 复制进项目文件夹**，项目里只保留派生物（转 MD、页码锚点版）；P3／P3.5 一律从本次任务的子文件夹读取。
- 任何来源的 PDF（下载／用户交回／聊天临时补给），**到手第一件事是归入本次任务子文件夹，并把绝对路径登记进 `plan/sources.md`**。
- **不入库、不上传**：不再把 PDF 导入 Zotero 或任何第三方文献库；题录信息（题名／作者／刊名／年卷期／页码）直接记进 `plan/sources.md`。
- **工作流完成后的修改**：由操作者自己另行提供文件，工作流不主动复制或移动。

## 期刊白名单说明

- 白名单为**人工整理**的三体系并集，见 SKILL.md 内 P1 章节；CLSCI/CSSCI/北大核心目录**每年调整，以官方最新发布为准**。
- 已知规范化处理：《法治与社会发展》与《法制与社会发展》按同一刊处理。
- 想改白名单、年份阈值（默认 **当前年−5 至当前年**，按系统日期滚动计算，非固定年份）、放宽阈值（默认 <8 篇）：直接编辑 `SKILL.md` 对应段落。

## 更新记录

**2026-12-10 修订（知网工具链排错：半截会话 ＋ 下载四处故障）**

- **推翻旧说法**：`SKILL.md` 原写「`login` 返回 `-32001` 超时也算初始化成功」——实测不成立。`login` 冷启动＋知网首页
  加载常超过工具 30 秒上限，调用被掐断时可能**只起了浏览器、没拿到页面句柄**，形成「半截会话」：服务进程活着、
  `logout` 能秒回、窗口显示已登录，但所有依赖页面的调用永久超时。**唯一判据改为「探路能否返回数据」**。
- **P1 新增半截会话的识别与处置**：连续两次探路超时即停止重试（反复 `login` 只是给同一卡死队列续命）；
  不要杀活链浏览器（只会强制冷启动，把可用会话一起搞坏）；须到桌面端设置里重载该 MCP 服务器。
- **新增脚本 `scripts/cnki_preflight.py`**：一条命令体检服务链／孤儿浏览器／重复的 `cnki-dl` 服务／临时目录，
  按父链区分「活链浏览器」与「孤儿浏览器」，`--fix` 只清僵尸，`--restart-mcp` 结束卡死的检索服务链。
- **P2 明确 P1→P2 的四步协议**（端到端实测）：检索做完拿全 URL → `logout` 释放档案（不是杀进程）→ 批量下载 → 需要检索再 `login`。
- **cnki-dl 下载的四处故障与修法写入速查**：①`WinError 32`（复制被独占锁定的 Cookies，改为容错重试＋空闲时直接用原档案）；
  ②`Sync API inside the asyncio loop`（`server.py` 在异步循环里直调同步 Playwright，改为子进程调用）；
  ③`Executable doesn't exist`（浏览器装在非默认目录，自动探测并回填 `PLAYWRIGHT_BROWSERS_PATH`）；
  ④`未触发下载`（详情页标题是「知网节」而非「中国知网」，旧检查误判为异常，改为只排除真正的错误页）。
- 脚本数量 9 → 10；上传版本路径保持 `<用户目录>` 脱敏（档案位置可用 `CNKI_MCP_HOME` 覆盖）。
- **检索年份改为滚动计算**：删除写死的「2021 年至今」，改为 **当前年−5 至当前年**（按系统当前年份计算）。
  2026 年时即 `year_from=2021, year_to=2026`，进入新年度自动后移；两个参数仍必须同时传。
- **随附知网下载器（可选组件）**：新增 `scripts/cnki_downloader/`（`download.py`＋`server.py`＋`README.md`），
  已脱敏（档案与输出目录走 `CNKI_MCP_HOME`／`CNKI_DL_OUT`，浏览器目录自动探测）。不装也能跑完整流程，
  只是 P2 需手工下载；批量下载走命令行，MCP 工具受 30 秒调用上限限制、适合单篇补漏。

**2026-12-10 二次修订（推翻上一版的病因判断）**

- **上一版归因错误，已更正**：前一版把「明明已登录却连续超时」解释为「`login` 冷启动＋知网首页加载
  超过工具 30 秒上限」。实测不成立——单独启动持久上下文 **0.6 秒**、打开知网首页 **0.8 秒**，
  档案本身也已持久化登录态（首页无「机构登录」字样），启动与登录状态都不是原因。
- **真实病灶**：`cnki_mcp/core/auth.py` 的 `ensure_login()` 为了「检查登录态」会**另起一个 headless
  浏览器**去打开**同一个档案目录**（`launch_persistent_context`）。Chromium 对同一档案目录有单例锁，
  只要存在任何残留浏览器进程，这个隐形检查就等锁到工具 30 秒超时；而 `BrowserWorker` 只有**一个**
  浏览器工作线程（`ThreadPoolExecutor(max_workers=1)`），一旦卡住，后续检索与详情调用全部排队超时。
  用户在可见窗口里登录成功无效——它检查的是另一个看不见的实例。
- **本机已打补丁**：`tool_registry.py` 的 `login` 工具移除该无头预检，直接启动可见浏览器
  （原件备份 `tool_registry.py.bak`）。装法：
  `uv pip install --python "%APPDATA%\uv\tools\cnki-mcp\Scripts\python.exe" "<cnki-mcp 源码目录>"`
  （**不要**用 `uv tool install --reinstall`，会丢本地补丁）；改完必须重载 MCP 服务器才生效。
- **复发根源是并发实例**：桌面端每次新建会话/重载都会再起一个 `cnki-mcp` 实例，旧的从不退出
  （实测一次见过 3 个并存）。多实例互抢同一档案的锁，同样的超时便反复出现。
  `cnki_preflight.py` 因此新增**实例归组与重复实例检测**：按「根进程＋子孙」把服务进程归组成实例，
  `--fix` 保留最新实例、结束多余实例（只杀不属于活链的浏览器，活链浏览器明确跳过）。
- 结论性建议：出现「已登录却超时」**先跑 `cnki_preflight.py` 看实例数**，不要靠反复重载——重载只会再加一个实例。

**2026-12-07 修订（取消 Zotero 入库，PDF 按任务分文件夹）**

- **P2 取消 Zotero 入库环节**：检索确认后只把入选文献登记进 `plan/sources.md`（D 编号、题录、刊名年期、知网链接、所属体系），
  不再调 `zotero-mcp_write_item` 建条目、不再挂附件。
- **PDF 存放改为「本地下载文件夹 ＋ 每次任务独立子文件夹」**：`%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`；
  P1 第 9 步即建该子文件夹并把绝对路径记在 `plan/sources.md` 顶部；`cnki-dl` 的 `out_dir` 必须指向它，不得指向上一级根目录；
  续作沿用 `plan/HANDOVER.md` 记录的旧路径。
- **Zotero 相关段落降级为「可选附注」**：不参与主流程，未安装／未启动不得阻塞或降级任何阶段（尤其不得跳过 P3.5 与 P9.5）；
  页码缺失的补救办法改为从知网摘要页「引用／导出参考文献」取 GB/T 7714 引文，或看 PDF 刊眉与首页核对。
- **P3／P3.5 的 PDF 输入路径**随之改为「本次任务子文件夹」（路径取自 `plan/sources.md`）。
- 技能描述、`locales`（中英）、仓库简介同步更新；上传版本路径一律保持 `<user>` / `<数据盘>` 脱敏。

**2026-11-21 再修订（三技能整合）**

- **P0 新增四问过滤选题硬门槛**（门控 1 扩充）：真实存在吗／尚未解决吗／有研究价值吗／现在能完成吗，四项全过方可进入 P1。
- **P1 新增检索日志（步骤 8）**：候选表之外记录研究问题／检索串／数据库／执行日期／纳入排除标准／种子文献，保证检索可复现。
- **P7 通用约束新增两条**：第六「规范位阶与目的役使」（位阶顺位法则 + 每处引用须回答为哪个观点服务）、第七「段首定理与标题标准」（段首亮论断、杜绝"第一节 现状"式空洞标题）。
- **P7 新增线 C：实证论文（经验研究设计线）**：选题经验化重构 → 理论契合度检查 → 分析框架三自检 → 数据操作化（选择偏差声明／文本未提及≠不存在／代理变量强制披露／编码信度 kappa≥0.7）→ 方法适配与前提核查 → 稳健性检验（强制）；加载 `legal-empirical-research-agent` 为权威约束层。
- **P9.5 新增结构级质检与投稿前五查**：四问回头看（问题聚焦度／结构必要性／论据充分性／回应完整性）＋ 法条时效／案号认证／语境限定／二手引证／人工放行，属脚本查不了的人工项，同为门控 4。
- **冲突裁决新增第 10、11 条**：论证结构约束与表达力度／法学文体分层；实证线分工与硬约束。
- **SKILL.md 本机实测路径脱敏**：`C:\Users\<user>` / `<数据盘>` 占位符。
- `tests\skilltest.py` 19 项全部通过（含脱敏后复测）。

**2026-11-21 修订（摘要与关键词写作）**

- **P7 通用约束新增第五项「摘要与关键词写作」**（论文线与综述线通用）：以 `law-abstract-writing` 技能为权威——摘要只写四步（提出规范/司法难题 → 交代研究方法 → 阐释核心分析思路 → 给出结论与完善建议），禁语铁律（摘要中零自我指称，覆盖 P7 人称条款的路标句例外），篇幅 300～400 字（学位论文 ≤500），关键词 3～5 个且可溯源；三型态模板与范文拆解以该技能为准。
- 冲突裁决新增第 9 条：摘要写作与 humanities-thesis 摘要模板（线 A）、P9.5 摘要字数上限冲突时，一律以 law-abstract-writing 为准。
- `papercheck.py` 摘要长度上限由 ≤300 调整为 300～400（学位论文 ≤500）。

**2026-11-16 修订（写作约束技能替换）**

- **P7 的写作约束技能由 `antidefensivewriting` 换为 `anti-defensive-writing`**（学术写作发布会原则版），
  SKILL.md 与 README 的配套技能清单同步更名；其余阶段、门控、脚本一律未动。
- **证据完整性改由本流程自负**：新技能只讲叙事组织与语气，不再包含"主张须有证据、不虚构、
  来源矛盾须指出"，故该条在 P7 通用约束中改写为本流程的硬约束（原文照旧保留），
  并在冲突裁决第 6 条注明"不依赖该 skill"。
- **新增法学场域限制（冲突裁决第 6 条）**：新技能的"打不过的维度不设为比赛""不占优的结果不说输"
  面向以指标竞争为主的学科；法学论文中通说与反对说必须并列（P6 的【争议】项）、不利判例与法条必须正面处理、
  适用边界必须交代，不得借"不主动示弱"省略；其"允许彻底重构故事"不得改变既有文献立场与裁判事实。
- 引用位置按新技能实际结构校准：§一叙事规则、§二语言规则、§六交稿前自查（旧技能为"终稿审计"，
  名称在原文中并不存在）。`tests\skilltest.py` 19 项全部通过。

**2026-10-29 修订（两轮完整执行实测）**

- **P9 新增「WPS 交叉引用 8 步手册」**：正文引注与文末参考文献互相跳转必须用 WPS 原生功能——
  自动编号（`ListFormat.ApplyNumberDefault()`，格式 `[1]` 用 `lvl.NumberFormat = '[%1]'`）→ 书签 → 
  `doc.Fields.Add(rng, 3, 'ref1 \n \h', False)` 插 wdFieldRef 域。要点：域代码**不能带 REF 前缀**（type=3 会自动加）；
  `\n`（显示编号）与 `\h`（Ctrl+点击跳转）**缺一不可**；**先 `Fields.Update()` 再设上标**（顺序反了上标被吃掉）；
  **定位 [n] 必须用 `Find.Execute` 不能用 Python 偏移量**（两套计数规则不一致，实测把 [2] 插进"消费者"中间）；
  Find 替换要**先收集位置、从后往前**防死循环；WPS COM 长操作后可能崩溃，先 `Stop-Process -Name wps` 清理。
- **P3 新增「中文标点预处理规则」**：写正文时直接使用中文标点（，。；：？！""），不要先写英文标点再事后转换
  （事后转换极易漏项——首轮漏了双引号，全文残留 88 个英文直引号；且转换脚本本身可能引入新错误）。
- **P3 新增 `.doc` 转换**：markitdown 读不了老 `.doc`，先 `$MIMO_SOFFICE --convert-to docx` 再读。
- **P9.4 新增实测坑**：`1. **小标题**。正文...` 这类行整行 `bold=True` 会把正文也加粗，须分离标题段与正文段；
  正文提取正则 `## 一、问题的提出(.*?)## 参考文献` 会把第一章标题本身排除掉，须把标题纳入捕获。
- **P2 新增 cnki-dl 排坑**：下载报 `WinError 32 文件锁` 时先 `Stop-Process -Name chrome`（浏览器占用档案）；
  文件名含中文弯引号（""）时 MCP 导入报 `File not found`，先复制为 ASCII 文件名再挂 Zotero。
- **工具速查新增 PowerShell 5.1 编码坑**：含中文弯引号/正则/复杂管道的命令一律显式调 `pwsh.exe`（PowerShell 7），
  或写成 `.py` 文件执行；`python -c` 内嵌中文弯引号必报 ParserError。

**2026-10-17 修订**

- **P2 接入 cnki-dl（知网 PDF 批量下载）**：独立 MCP 服务器 `cnki-dl`，工具 `download_papers`，
  复用 cnki-mcp 的浏览器登录状态，一次可传多个摘要页 URL 批量下载，默认存 `<数据盘>\知网文献\`；
  下载后仍须立即挂入 Zotero（作者规则不变；**该规则已于 2026-12-07 取消**）。
- **获取渠道优先级更新**：知网文献首选 cnki-dl 批量下载 → Zotero Connector（元数据更全时用）
  → 用户浏览器下载交回（兜底）；原"Chrome for Testing 无法打开知网下载界面"的限制由 cnki-dl 绕开。
- SKILL.md 工具速查新增 `cnki-dl` 小节（URL 来源、登录态复用、失败处理、命令行备用）。
- 依赖：需另行安装 cnki-dl MCP（独立于本 skill 分发），未安装时工作流自动退回 Connector/用户交回渠道。

**2026-10-09 修订**

- **P7 新增「通用约束」（综述线与论文线都适用）**：防御性写作（主张须有证据、不虚构、删防御性空话）、
  结论写作铁律（连贯段落收拢为一两个核心命题、禁止分点罗列、不复述摘要与正文）、
  开头与结尾写作（五步漏斗／三段式、首尾锚点成对）、人称与自限语句（观点宣告式第一人称 ≤3 处、纯客套语零容忍）。
- **`papercheck.py` 升级**：新增结论章分点罗列检测、结论与摘要 ≥14 字／与正文 ≥20 字连续雷同检测、
  第一人称与客套语计数，全部纳入 P9.5 硬门控。
- 冲突裁决新增 3 条（第 6–8 条）：写作约束分工、首尾写作分工、人称与自限语句的覆盖关系。
- 配套技能清单补充 `antidefensivewriting`、`law-paper-opening-ending`（按需安装；核心规则已内嵌 P7，缺失不影响运行）。

**2026-10-08 修订版**

- 新增三个阶段：**P3.5 页码锚点**（页下注体例的硬前提）、**P9.4 去 AI 味＋版式清理**（另存新文件，不覆盖原稿）、**P9.5 交付校验**（五项机械校验＋渲染看图）。
- 新增 9 个脚本（`scripts/`）：`mdconvert`、`pdfpages`、`md2docx`、`papercheck`、`citecheck`、`docxcheck`、`fixquotes`、`stripbold`、`carddigest`。
- 新增自检脚本与样例夹具（`tests/`），可验证安装是否完整。
- **修正登录探测协议**：初版"先调 `login`"会导致反复超时误判掉线；现改为"只读查询探路，只有报 `please call login` 才调一次"。
- **修正 PDF 存放规则**：初版建议复制进项目文件夹，2026-10-08 改为只从 Zotero 文件库读；
  **2026-12-07 再次改为「本地下载文件夹 ＋ 每次任务一个子文件夹」，Zotero 降为可选**。
- **修正 Word 产出路径**：python-docx 与 docx-official 均不支持脚注，"不得手搓 python-docx"的旧表述会把人逼进死胡同；现明确真页下注须经 `md2docx.py` 注入 `footnotes.xml` 四要件。
- 补充：两个 Python 运行时的分工与自动探测、WPS COM 备用渲染、cnki 并发禁令与空结果重试、Zotero Connector 重复条目规避、`HANDOVER.md` 断点续作、投稿期刊体例优先于通用手册。

## License

MIT
