# law-lit-workflow

法学文献与论文**选题四问门控 → 知网核心期刊精确白名单检索 → 独立子目录 PDF 下载 → 转 MD → 印刷页码锚点 → 单篇精读 → 多文档综合 → 证据映射 → 三线写作（综述 / 规范论文 / 实证论文）→ 法学引注规范化 → 原生页下注 Word → 去 AI 味另存＋版式清理 → 机械与渲染校验**的端到端工作流 Skill。

兼容 Antigravity、MiMo Desktop / MiMoCode、Claude Code、Cursor 等所有支持 `SKILL.md` 渐进式披露规范的 AI 编程与学术助手宿主。

---

## 核心特性

1. **三体系法学核心期刊精确白名单（73 刊并集 + 确定性过滤脚本）**
   - 内置 `references/journal-whitelist.json`（完整收录 CLSCI 32 刊、CSSCI 含扩展版与法学集刊 66 刊、北大核心 37 刊，并集 73 刊）与 `scripts/journal_filter.py`。
   - **规范化精确集合匹配**：自动剥离书名号、卷期后缀并映射《法律科学(西北政法大学学报)》《法治与社会发展》等副名/别名，**彻底消除「子串包含匹配」导致《时代法学》等普通刊物误中《法学》的漏洞**；自动剔除硕博学位论文、报纸与会议论文；滚动计算近五年窗口（`当前年-5` 至 `当前年`）；命中不足 8 篇自动逐级放宽。
2. **渐进式披露（Progressive Disclosure）模块化架构**
   - 主控 `SKILL.md` 精简至 **< 25 KB**（完整覆盖 P0–P9.5 全部阶段与 5 道硬门控），将重型排障手册、Word/WPS 渲染细则、期刊白名单数据与 11 条多技能冲突裁决拆分至 `references/` 按需加载，大幅节省精读与写作上下文窗口。
3. **印刷页码锚点与 OOXML 原生页下注闭环**
   - `scripts/pdfpages.py` 将 PDF 物理页精确映射为期刊印刷页（`<!-- ===== 印刷页 N ===== -->`），页数失配默认返回非零退出码强制人工核查首末页，且仅剥离页首/页尾页码、保留页中实证表格数字。
   - `scripts/md2docx.py` 原生注入 `word/footnotes.xml` 四要件生成真页下注 Word 文档，原生支持四级标题、仿宋法条块引用（`> `）、学术三线表及黑体防伪粗体（`bold=False` + 纯黑 `RGBColor(0,0,0)`）。
4. **真拦截级机械门控（非零退出码硬把关）**
   - `scripts/papercheck.py`：P9.5 门控命令显式传入 `--min-chars 2000`（长篇按目标字数上调），硬性拦截正文字数过短、摘要字数越界（期刊 300～400 / 学位 `--thesis` 300～500）、摘要零自我指称禁语（「本文/笔者/本研究」等）、关键词数量（3～5 个）与摘要溯源、结论分点罗列、结论与摘要/正文连续雷同、观点宣告式第一人称超限、纯客套语及脚注断号。
   - `scripts/citecheck.py`：**A–H 项硬拦截**（支持 `--style` 期刊体例覆盖，按「作者＋篇名/书名」归一化防同作者同刊不同篇误合并，精准识别直引与「参见」、中圆点外籍学者国籍、短横线页码与集刊信息）；**第 I 项（完全重复脚注）明确为人工确认项，不计入硬拦截退出码**。
   - `scripts/docxcheck.py`：同时核验 `footnotes.xml` 四要件与 ID 集合一致性（**不允许 0 条目对 0 引用假通过**）、**正文违规加粗统计**、**标题非黑色（主题蓝）报警**及 Markdown 字面符号泄露。
5. **30 项正反向全覆盖离线自检**
   - `tests/skilltest.py` 包含 9 项安装完整性与正反双斜杠零硬编码盘符检查、2 项运行时探测、10 项正向端到端冒烟与 **9 项逆向/回归/安全测试**（含漏摘要、同作者同刊不同篇、脚注 ID 失配、0 脚注防假通过、下载器官方域名白名单）。

---

## 项目概况与现状（归档说明）

**定位**：给 AI 助手（任何支持 `SKILL.md` 的客户端）用的一条龙法学文献工作流——从选题四问门控到交付 Word，
每一步都有阶段产物与硬门控；换任务只需换研究问题，流程本身不动。

**当前状态（截至 2026-12-11）**

| 项 | 状态 |
|---|---|
| 工作流本体 | P0–P9.5 全流程可跑，门控 1—5 生效；`SKILL.md` 为主控（约 210 行），细则外置 |
| 配套脚本 | `scripts/` 下 11 个 ＋ `cnki_downloader/` 可选组件（下载器＋MCP 外壳） |
| 参考细则 | `references/` 四份：知网与 PDF 指南、冲突裁决、期刊白名单（JSON）、Word 与渲染指南 |
| 阶段模板 | `assets/` 三份：证据映射模板、交接（HANDOVER）模板、精读卡模板 |
| 自检 | `tests/skilltest.py` 共 **31 项**（含逆向门控、回归、安全与回退链编排），**本机实测 31/31 通过** |
| 知网检索链路 | 已修复并实测通过（`login` 无头预检补丁、并发实例检测，详见 `references/cnki-and-pdf-guide.md`） |
| PDF 下载链路 | 实测通过：检索→取 URL→落盘，成功得到 10 页 / 834 KB 的真实 PDF；下载器仅放行知网官方域名，并提供桌面浏览器回退链 |
| 近期实绩 | 一篇刑法论文（约 1.23 万字、52 条真页下注）已按本流程从检索跑到 Word 交付 |

**已知限制（接手前务必知道）**

1. **知网 MCP 是单线程**：`BrowserWorker` 用 `ThreadPoolExecutor(max_workers=1)`，任何一个浏览器操作卡住，
   后续检索与详情调用全部排队到工具 30 秒上限而超时。
2. **上游 `login` 有坑、本机已打补丁**：`auth.ensure_login()` 为「检查登录态」会另起一个 headless 浏览器
   打开**同一档案目录**，与主浏览器抢 Chromium 单例锁；存在残留浏览器时该检查等锁到超时。
   本机补丁去掉了该无头预检（原件备份 `tool_registry.py.bak`），装法：
   `uv pip install --python "%APPDATA%\uv\tools\cnki-mcp\Scripts\python.exe" "<cnki-mcp 源码目录>"`；
   **不要** `uv tool install --reinstall`，会丢本地补丁。
3. **并发实例会复发**：客户端每次新建会话/重载都会再起一个 `cnki-mcp` 实例，旧的从不退出；多实例互抢档案锁。
   出现「明明已登录却连续超时」时，**先跑 `scripts/cnki_preflight.py` 看实例数**，不要靠反复重载。
4. **下载前必须先释放档案**：检索浏览器独占锁定 `Cookies`，正确顺序是
   检索完拿全 URL → `logout`（不是杀进程）→ 批量下载 → 需要检索再 `login`。
5. **部分文献只提供 CAJ**：页面无「PDF下载」按钮，报「未触发下载」属资料本身无 PDF，不是故障。
6. **MCP 下载工具受 30 秒调用上限**：整条下载流程通常超过它，**批量下载走命令行**，MCP 工具适合单篇补漏。
7. **检索年份是滚动的**：`year_from = 当前系统年份 - 5`、`year_to = 当前系统年份`，
   可用 `python scripts/journal_filter.py --years` 取当前窗口，不写死具体年份。
8. **下载器有回退链，且会识别风控**：Playwright 引擎下载失败时会回落到本机桌面浏览器（注册表探测
   Chrome/Edge）打开页面，此时可能需人工完成验证；若命中知网风控页，会明确抛 `RiskControlError`，
   属站点反爬而非脚本故障。

**维护要点**

- 体检与复位：`& $MIMO_PYTHON scripts/cnki_preflight.py`（只读）；
  `--fix` 保留最新实例并清僵尸（孤儿浏览器／重复下载服务／多余检索实例）；
  `--restart-mcp` 结束整条链，之后**须到客户端手动重载**，否则工具变 `Not connected`。
- 两处下载器副本（技能内 `scripts/cnki_downloader/` 与本机安装目录）改动后须同步，否则会分叉。
- 排错别指望客户端日志：其中通常不含 MCP 服务端输出。

**归档产物结构**（每个任务是独立目录，项目内只留派生物；模板见 `assets/`）

| 目录／文件 | 内容 |
|---|---|
| `plan/` | 选题三件套、检索日志与候选表、`sources.md` 文献台账、`evidence-map.md` 证据映射、`HANDOVER.md` 断点续作记录 |
| `reading/` | 转出的 Markdown；`reading/paged/` 为带印刷页码的**精读主源**；`reading/cards/` 为单篇精读卡 |
| `synthesis/` | 多文档综合摘要、分组证据行 |
| `output/` | 定稿 `.md`、`.docx`（真页下注），以及另存的 `_去AI味版`（不覆盖原稿） |

- **PDF 不入库**：原文存 `%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题>\`，每次任务一格。

## 目录结构

```text
skills/law-lit-workflow/
├── SKILL.md                             # 主控编排流程（P0–P9.5 + 5 道硬门控 + 六类法源规范）
├── assets/                              # 可直接复制的标准化文档模板
│   ├── reading-card-template.md         # P4 精读卡 0–8 九节标准模板
│   ├── evidence-map-template.md         # P6 六类法律来源与三态证据映射表模板
│   └── handover-template.md             # 跨会话断点续作 HANDOVER 标准模板
├── locales/                             # 中英文展示元数据
│   ├── zh-CN.json
│   └── en-US.json
├── references/                          # 按需加载专题指南与数据表
│   ├── journal-whitelist.json           # 73 刊三体系法学核心期刊白名单与别名表
│   ├── cnki-and-pdf-guide.md            # 知网登录探路、多实例锁排障、P1→P2 释放协议与 PDF 隔离规则
│   ├── word-and-rendering-guide.md      # 原生页下注、PDF 渲染看图验收、PS 编码与特殊尾注附录
│   └── conflict-resolutions.md          # 11 条多技能冲突终局裁决 + 外部技能缺失平滑降级表
├── scripts/                             # 11 个确定性核心脚本 + 1 个可选下载组件
│   ├── journal_filter.py                # P1 白名单精确过滤与滚动年份计算
│   ├── cnki_preflight.py                # P1/P2 知网服务链、档案单例锁与补丁状态体检/清理
│   ├── mdconvert.py                     # P3 文档批量转 UTF-8 Markdown
│   ├── pdfpages.py                      # P3.5 PDF 物理页→印刷页锚点映射
│   ├── carddigest.py                    # P4/P5 精读卡章节抽检
│   ├── citecheck.py                     # P8/P9.5 法学引注体例九项核查
│   ├── md2docx.py                       # P9 原生页下注 + 三线表 + 块引用 Word 生成
│   ├── stripbold.py                     # P9.4 正文去加粗（兼容并规范化摘要/关键词标签）
│   ├── fixquotes.py                     # P9/P9.4 半角双引号成对转中文弯引号（跳过代码与注释）
│   ├── docxcheck.py                     # P9.5 Word 四要件、违规加粗、标题颜色与符号残留核查
│   ├── papercheck.py                    # P9.5 摘要/禁语/关键词/结论规范/脚注闭环硬指标核查
│   └── cnki_downloader/                 # P2 可选知网 PDF 批量下载器（CLI + FastMCP 外壳）
└── tests/
    ├── skilltest.py                     # 24 项正反向离线自检套件
    └── assets/                          # 自包含样例 PDF、合规样例论文与精读卡
```

---

## 流程总览（P0–P9.5）

| 阶段 | 执行者 / 脚本 | 关键产出物 |
|---|---|---|
| **P0 选题确认** | `brainstorming-research` ＋ `humanities-thesis` ＋ 选题四问硬门槛 | `plan/project-overview.md`、`plan/outline.md`、`plan/progress.md` |
| **P1 知网检索** | `cnki-mcp` ＋ `scripts/journal_filter.py` | `plan/literature-search.md`（检索日志＋候选表，等用户确认） |
| **P2 全文下载** | `cnki-mcp` `logout` → `cnki-dl` / `scripts/cnki_downloader/download.py` | `%USERPROFILE%\Downloads\知网文献\<日期_主题>\*.pdf`；`plan/sources.md` |
| **P3 转 Markdown** | `scripts/mdconvert.py` | `reading/D编号_短题名.md` |
| **P3.5 页码锚点** | `scripts/pdfpages.py` | **`reading/paged/D编号_*.md`（精读与引注唯一主源）** |
| **P4 单篇精读** | `paper-reading`（法学 9 维适配，规模化并行子代理 + 原文回检） | `reading/cards/D编号_精读卡.md` |
| **P5 综合归纳** | `multi-document-summarization` | `synthesis/综合摘要.md`、`synthesis/evidence-rows-G*.md` |
| **P6 证据映射** | `literature-review`（`【有据】/【推演】/【争议】` 三态硬门控） | `plan/evidence-map.md` |
| **P7 三线写作** | 线 A 综述 / 线 B 规范论文 / 线 C 实证论文 ＋ 七条通用约束 | 初稿 `.md` |
| **P8 引注规范化** | `csl-citation` ＋ `scripts/citecheck.py` | 引注定稿 `.md` |
| **P9 产出 Word** | `scripts/fixquotes.py` ＋ `scripts/md2docx.py` | `output/×××.docx` |
| **P9.4 去 AI 味＋清理** | `legal-paper-framework-humanizer-zh` ＋ `scripts/stripbold.py` ＋ `md2docx.py` | **另存** `output/×××_去AI味版.md` / `.docx` ＋ 三栏报告 |
| **P9.5 交付校验** | `papercheck.py` / `citecheck.py` / `docxcheck.py` ＋ **PDF 渲染看图** ＋ 结构五查 | 全部校验通过记录 |

---

## 安装与环境准备

### 1. 运行环境与依赖清单

- **Python 版本要求**：**`Python >= 3.10`**（内置脚本全面使用 PEP 604 `X | None` 类型注解语法）。

| 组件 / 包名 | 最低版本 | 必选 / 可选 | 用途说明 |
|---|---|---|---|
| `Python` | `>= 3.10` | **必选** | 运行全部 11 个核心脚本与自检套件 |
| `pypdf` | `>= 4.0` | **必选** | P3.5 `pdfpages.py` 印刷页码锚点切分与倒序页码自动校正 |
| `python-docx` | `>= 1.1` | **必选** | P9 `md2docx.py` Word 生成与 P9.5 `docxcheck.py` 版式核验 |
| `lxml` | `>= 4.9` | **必选** | `python-docx` 底层 OOXML 节点与三线表操作 |
| `markitdown[pdf]` | `>= 0.1.0` | **必选** | P3 `mdconvert.py` 文档转 Markdown（**必须带 `[pdf]` extras**，转换 PDF 依赖 `pdfminer`） |
| `pypdfium2` | `>= 4.0` | 可选（推荐） | P9.5 将导出的 PDF 逐页渲染为 PNG 供多模态看图验收 |
| `playwright` | `>= 1.40` | 可选 | P2 随附 `scripts/cnki_downloader/` 批量下载知网 PDF（另需 `playwright install chromium`） |
| `cnki-mcp`（MCP 服务器） | — | 可选 | P1 知网核心期刊机构权限检索；未装时可手工检索后走 `journal_filter.py` |
| `cnki-dl`（MCP 服务器） | — | 可选 | P2 对话内单篇补漏下载（可用随附 `scripts/cnki_downloader/server.py` 启动） |

```bash
# 安装必选核心依赖（注意 markitdown[pdf] 须带引号与 [pdf] extras）
python -m pip install "pypdf>=4.0" "python-docx>=1.1" "lxml>=4.9" "markitdown[pdf]>=0.1.0"

# 按需安装可选依赖（PDF 渲染看图 / 随附知网批量下载器）
python -m pip install "pypdfium2>=4.0" "playwright>=1.40"
python -m playwright install chromium
```

### 2. 复制整个技能文件夹

```bash
# Antigravity / 通用 .agents 目录
cp -r skills/law-lit-workflow ~/.agents/skills/

# 或 MiMoCode 全局目录
cp -r skills/law-lit-workflow ~/.config/mimocode/skills/
```

### 3. 运行离线自检（必做）

```bash
python ~/.agents/skills/law-lit-workflow/tests/skilltest.py
```

预期输出：`结果：通过 31 / 失败 0 / 跳过 0（共 31）`。

---

## 更新记录

### 2026-12-11 知网下载器解绑内置浏览器与风控桌面回退（v2.3）

- **不锁死 Playwright 内置 Chromium**：`scripts/cnki_downloader/download.py` 新增 `detect_desktop_browsers()` 与 `build_browser_plan()`，自动探测本机已安装的桌面浏览器（Microsoft Edge、Google Chrome、Firefox 及 `--browser-exe` 自定义路径），支持 `--browser auto|msedge|chrome|playwright|system` 与环境变量 `CNKI_DL_BROWSER`，即使未装 Playwright 内置浏览器也可直接调用桌面现有浏览器。
- **风控分级自动回退**：识别知网安全验证、验证码、滑块、频控或下载受限（`RiskControlError`）后，自动依次切换其他已安装桌面浏览器通道（`msedge` / `chrome`）重试；若所有自动通道仍受风控，传入 `--open-in-desktop`（MCP `server.py` 默认开启 `open_in_desktop_on_block=True`）将直接调用桌面现有浏览器打开失败链接，复用用户日常机构登录态人工完成验证与下载。
- **自检扩充至 31 项**：`tests/skilltest.py` 新增多浏览器回退链规划单测，验证在无 Playwright 内置浏览器或指定 `msedge`/`auto` 时正确编排桌面浏览器回退顺序。

### 2026-12-11 法源专业规范、脚本回归与模板补齐（v2.2）

- **法律来源六分类规范重构**：彻底修正 `SKILL.md` 原将“两高指导性案例”归入司法解释的法律专业错误，拆分为六类独立来源——**法律及行政法规、司法解释、指导性案例（注明“裁判理由参照”）、人民法院案例库入库参考案例、其他裁判文书、学术文献**，逐类标明效力与适用规则，并同步更新 P1、P6、P9.5 对应步骤与字段。
- **法条适用时点与案例来源库核查规则**：将法条核对改为**按争议/行为发生时点适用的法律版本核对**并注意修订前后过渡条款；日常核对用元典/北大法宝须记录效力状态与版本日期，对直接决定结论的关键条文提醒人工到**国家法律法规数据库（`flk.npc.gov.cn`）**对照原文；指导性案例与入库参考案例案号以北大法宝/元典收录为准并注明来源数据库。
- **自检脚本与门控口径补齐**：P9.5 `papercheck.py` 门控命令显式加入 `--min-chars 2000`；`docxcheck.py` 禁止 0 条目对 0 引用的假通过；`citecheck.py`、P9.5 表与 README 统一明确 A–H 项硬拦截、第 I 项（完全重复脚注）为人工确认项；`skilltest.py` 盘符检查升级为同时匹配正反斜杠 `[A-Za-z]:[/\\]`，并补齐漏摘要、同作者同刊不同篇防误合并、脚注 ID 不对应、0 脚注防假通过与下载器域名白名单测试（共 30 项全绿）。
- **依赖清单、下载器安全与可复制模板**：明确 `Python >= 3.10`、`markitdown[pdf] >= 0.1.0` 及各必选/可选依赖（含 `cnki-mcp`、`cnki-dl`）最低版本；`cnki_downloader/download.py` 增加知网官方域名白名单校验（`kns.cnki.net` 及 `*.cnki.net`）；新增 `assets/` 目录沉淀 P4 精读卡、P6 证据映射表与 HANDOVER 三份可复制模板。

### 2026-12-11 架构与质量全面升级（v2.0）

- **补入「项目概况与现状（归档说明）」**：交代当前状态（含自检 31/31）、8 条已知限制、维护要点与归档产物结构，便于接手者一眼看清现状与坑。

- **修复主分支自检失败与跨平台硬编码**：清除 `cnki_preflight.py`、`cnki_downloader/download.py`、`server.py` 中残留的盘符硬编码路径；`skilltest.py` 升级为 `rglob("*.py")` 递归扫描并扩充至 **24 项正反向全覆盖自检**（新增 4 项逆向违规拦截断言），`validate_skill.py` 达成 **0 错误 0 警告**。
- **修复 P1 期刊白名单重大匹配漏洞并扩充至 73 刊**：新增 `references/journal-whitelist.json` 与 `scripts/journal_filter.py`，废除会导致《时代法学》误中《法学》的「子串包含匹配」，改为去书名号/卷期与别名映射后的**精确集合匹配**；补齐《政法论丛》《国际法研究》《中国海商法研究》《交大法学》《法制现代化研究》等核心法学期刊，补全 CSSCI 主刊重叠集以确保多体系标签准确，修正《民主与法制》体系归属。
- **加固 `papercheck.py` 硬门控**：补齐摘要 300～400 字（`--thesis` 300～500 字）上下限拦截、摘要「零自我指称禁语」检查、关键词 3～5 个计数（修复空关键词误报为 1 个）与摘要溯源检查、正文字数区间参数；兼容 `**摘要：**`（冒号在星号内）与无 `## 脚注` 标题/多行脚注续行，扩展汉字统计至 `[\u3007\u4e00-\u9fff]`。
- **重写 `citecheck.py` 核心核查逻辑**：实装 docstring 承诺的 `--style` 参数；修复缺失 `## 脚注` 时的解包崩溃；修复违规仍恒返回 `exit 0` 的漏拦问题；将重复引用聚合键升级为「作者＋《篇名/书名》」（彻底解决同作者多本专著前 8 字撞车及有无「参见」分裂计数）；修复 40 字窗口把相邻引号后的概括引用误判为直引的漏报；新增中圆点（`·`）外籍法学家国籍括号检测。
- **升级 `md2docx.py` 与 `docxcheck.py`**：补齐 `#### ` 四级标题、`> ` 仿宋法条块引用与**学术三线表**原生渲染；统一黑体标题 `bold=False` 消除伪粗体矛盾；生成前强校验悬空/重复脚注引用防止损坏 OOXML；在 `docxcheck.py` 中实装正文违规加粗统计、标题纯黑颜色核查与 Markdown 字面符号泄露检查。
- **修复文本转换与清洗边界**：`pdfpages.py` 与 `mdconvert.py` 改为仅剔除页首/页尾页码，保留页中实证表格独立数字行，`pdfpages.py` 页数不符默认返回非零退出码；`stripbold.py` 兼容并自动规范化 `**摘要：**` 标签；`fixquotes.py` 自动跳过代码块、行内代码、Markdown 链接与 HTML 注释。
- **加固知网工具链**：`cnki_preflight.py` 兼容 `cnki_downloader` 下划线目录名、自动探测 `tool_registry.py` 的 `login` 补丁状态、不再将正常 `logout` 待命态误判为故障，并支持强清 Windows 只读临时文件；`download.py` 改为同时探测 Chromium `lockfile` / `SingletonLock`。
- **渐进式披露瘦身与章节补齐**：`SKILL.md` 从 68.3 KB 瘦身至 23.4 KB，补齐缺失的 `## P0` 与 `## P2` 一级章节，修正 P7「三条线」命名与 `anti-defensive-writing` 英文原版章节映射，拆分出 `references/` 四份按需指南并附配套技能平滑降级表，解绑 `$MIMO_PYTHON` 单一宿主限制。

（历史版本记录保留于 Git 提交历史。）

## License

MIT
