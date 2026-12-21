# law-lit-workflow

法学文献与论文**一键环境体检 → P0 选题四问与法学红队纠错批判 → 知网核心期刊精确白名单检索（支持 cnki-mcp 自动检索或免 MCP 网页导出 TXT/CSV）→ 多桌面浏览器回退 PDF 下载 → 转 MD → 印刷页码锚点 → 单篇精读 → 多文档综合 → 六类法源证据映射 → 三线写作（综述 / 规范论文 / 实证论文）→ 法学引注规范化 → 原生页下注 Word → 去 AI 味另存＋版式清理 → 机械与渲染验收**的端到端工作流 Skill。

兼容 Antigravity、WorkBuddy、MiMo Desktop / MiMoCode、Claude Code、Cursor 等所有支持 `SKILL.md` 规范的 AI 助手，**任何新电脑无需配置 MCP 即可开箱即用**。

---

## 小白 3 分钟零基础开跑指南（新电脑推荐）

> **完全不需要提前装 `uv`、`cnki-mcp` 或下载 139 MB Playwright 浏览器内核**！跟着下面 3 步就能直接开始写法学论文：

### 第 1 步：把整个 `skills/law-lit-workflow` 文件夹复制到你的 AI 助手技能目录

```bash
# 通用 .agents / Antigravity
cp -r skills/law-lit-workflow ~/.agents/skills/

# WorkBuddy 用户
cp -r skills/law-lit-workflow ~/.workbuddy/skills/

# MiMoCode 用户
cp -r skills/law-lit-workflow ~/.config/mimocode/skills/
```

### 第 2 步：运行一键环境医生与安装器（要求 Python >= 3.10）

```bash
python <技能目录>/scripts/setup_env.py --install
```

这一条命令会自动完成 4 件事：
1. 检查 Python 版本（`>= 3.10`）；
2. 自动安装全部必选核心依赖（`pypdf`、`python-docx`、`lxml`、`markitdown[pdf]`）与推荐看图库（`pypdfium2`）；
3. 自动检测本机桌面 Edge / Chrome 与 Office 转换器（**Windows 自带 Edge 时自动跳过 139 MB 浏览器内核下载**）；
4. 自动跑完 **36 项离线自检套件**，看到 **`结果：通过 36 / 失败 0 / 跳过 0（共 36）`** 即大功告成！

### 第 3 步：直接开始对话写论文

在 AI 助手中说：`用 law-lit-workflow 帮我以“×××”为主题写一篇 8000 字法学论文`。
- **新电脑未装 `cnki-mcp`（免配置标准模式）**：P0 选题与红队门控通过后，你在普通浏览器打开知网搜完勾选文献 → 点「导出与分析 → 导出参考文献（RefWorks/TXT 或 CSV）」→ 把导出的文件发给 AI，脚本 `journal_filter.py` 一键完成 73 刊三体系白名单精确过滤；随后把下载的 PDF 放进任务文件夹，P3–P9.5 全部全自动跑完！
- **已装 `cnki-mcp` / `cnki-dl`（全自动进阶模式）**：P1 检索与 P2 下载自动串联执行，遇知网风控自动切换桌面 Edge/Chrome 或转交日常浏览器打开。

---

## 核心特性

1. **P0 选题四问立论 ＋ 法学专属红队纠错批判（融合不重复打卡）**
   - 先用「选题四问」（真实存在／尚未解决／有研究价值／现在能完成）完成正向立项；再用 `scripts/topic_redteam.py` 与 `references/topic-redteam-guide.md` 扮演顶刊匿名审稿人，围绕 **R1–R6 六大法学致命盲区**（法条时效与过渡条款、法源位阶错认、伪教义学政策倡议、最强反对说与相反权威判例、概念与比较法排异、实证选择偏差）发起具体、有据的反向证伪。
   - **防空壳硬校验**：未填满 3 条具象攻击、留有占位词、存在未处置「致命」项、实证论文缺 R6 核查，或「研究者终裁」由 AI 代填，一律返回非零退出码阻断进入 P1。
2. **六类独立法律来源与适用时点审计（法学专业规范）**
   - 严格区分六类法律来源及其效力：**法律及行政法规**（宪法统领）、**司法解释**、**指导性案例**（独立于司法解释，注明「裁判理由参照」）、**人民法院案例库入库参考案例**、**其他裁判文书**、**学术文献**。
   - 法条按**争议/行为发生时点适用版本**及修订前后**过渡条款**核对；日常经元典/北大法宝记录效力状态与版本日期，**直接决定核心结论的关键条文提醒人工对照国家法律法规数据库（`flk.npc.gov.cn`）原文**；指导性案例与入库参考案例案号以北大法宝/元典为准并注明来源数据库。
3. **三体系法学核心期刊精确白名单（73 刊并集 + 支持网页 TXT/CSV 直导）**
   - 内置 `references/journal-whitelist.json`（CLSCI 32 刊 / CSSCI 含扩展版与集刊 66 刊 / 北大核心 37 刊，并集 73 刊）与 `scripts/journal_filter.py`。
   - 执行去书名号、卷期后缀剥离与别名映射后的**精确集合匹配**（杜绝子串包含匹配导致《时代法学》误中《法学》），原生兼容 `cnki-mcp` JSON、知网网页导出的 RefWorks/GB/T 7714 `.txt` 与 `.csv`/`.tsv`，自动剔除硕博论文/报纸/会议。
4. **不锁死 Playwright 内置浏览器，遇风控自动回退桌面浏览器**
   - `scripts/cnki_downloader/download.py` 强制校验知网官方域名白名单（`kns.cnki.net` 及 `*.cnki.net`），动态探测本机桌面 Edge/Chrome/Firefox，遇安全验证或频控自动分级切换桌面浏览器，必要时调用日常桌面浏览器直开接管。
5. **真拦截级机械门控 ＋ 36 项正反向离线自检**
   - `scripts/papercheck.py`（P9.5 默认带 `--min-chars 2000`）：硬拦截正文字数过短、摘要越界与零自我指称禁语、关键词 3–5 个及溯源、结论分点或大段雷同、第一人称超限、客套语与脚注断号。
   - `scripts/citecheck.py`：**A–H 项硬拦截**（支持 `--style` 期刊体例覆盖，按「作者＋篇名/书名」归一化防同作者同刊不同篇误合并）；**第 I 项（完全重复脚注）明确为人工确认项，不计入硬拦截退出码**。
   - `scripts/docxcheck.py`：核验 `footnotes.xml` 四要件与 ID 集合严丝合缝（**不允许 0 条目对 0 引用假通过**）、正文 0 违规加粗、标题纯黑无主题蓝及 0 Markdown 字面符号泄露。
   - `tests/skilltest.py`：**36 项全绿离线自检**，涵盖安装与正反双斜杠零盘符扫描、一键环境医生、P0 红队正反向拦截、知网 TXT/CSV 解析、下载器域名白名单与浏览器回退链、正向冒烟及 9 项逆向门控测试。

---

## 目录结构

```text
skills/law-lit-workflow/
├── SKILL.md                             # 主控编排流程（P0–P9.5 + 5 道硬门控 + 六类法源规范）
├── assets/                              # 4 份可直接复制的标准化文档模板
│   ├── topic-redteam-template.md        # P0 法学选题红队批判记录表模板
│   ├── reading-card-template.md         # P4 精读卡 0–8 九节标准模板
│   ├── evidence-map-template.md         # P6 六类法律来源与三态证据映射表模板
│   └── handover-template.md             # 跨会话断点续作 HANDOVER 标准模板
├── locales/                             # 中英文展示元数据
│   ├── zh-CN.json
│   └── en-US.json
├── references/                          # 5 份按需加载专题指南与数据表
│   ├── topic-redteam-guide.md           # P0 六大法学红队攻击维度、严重度分级与终裁铁律
│   ├── journal-whitelist.json           # 73 刊三体系法学核心期刊白名单与别名表
│   ├── cnki-and-pdf-guide.md            # 知网登录探路、多实例锁排障、P1→P2 释放协议与 PDF 隔离规则
│   ├── word-and-rendering-guide.md      # 原生页下注、PDF 渲染看图验收、PS 编码与特殊尾注附录
│   └── conflict-resolutions.md          # 11 条多技能冲突终局裁决 + 外部技能缺失平滑降级表
├── scripts/                             # 13 个确定性核心脚本 + 1 个可选下载组件
│   ├── setup_env.py                     # 新电脑小白一键环境医生与自动安装引导器
│   ├── topic_redteam.py                 # P0 法学红队批判表初始化与防空壳硬校验
│   ├── journal_filter.py                # P1 白名单精确过滤（支持 JSON / RefWorks TXT / GB-T 7714 TXT / CSV）
│   ├── cnki_preflight.py                # P1/P2 知网服务链、档案单例锁与补丁状态体检/清理
│   ├── mdconvert.py                     # P3 文档批量转 UTF-8 Markdown
│   ├── pdfpages.py                      # P3.5 PDF 物理页→印刷页锚点映射（含 --auto-start 倒序校正）
│   ├── carddigest.py                    # P4/P5 精读卡章节抽检
│   ├── citecheck.py                     # P8/P9.5 法学引注体例核查（A–H 硬拦，I 人工确认）
│   ├── md2docx.py                       # P9 原生页下注 + 三线表 + 仿宋法条块引用 Word 生成
│   ├── stripbold.py                     # P9.4 正文去加粗（兼容并规范化摘要/关键词标签）
│   ├── fixquotes.py                     # P9/P9.4 半角双引号成对转中文弯引号（跳过代码与注释）
│   ├── docxcheck.py                     # P9.5 Word 四要件（禁 0 脚注假通过）、违规加粗与标题颜色核查
│   ├── papercheck.py                    # P9.5 正文字数/摘要/禁语/关键词/结论/脚注硬指标核查
│   └── cnki_downloader/                 # P2 可选知网批量下载器（支持桌面 Edge/Chrome 风控回退）
└── tests/
    ├── skilltest.py                     # 36 项正反向离线自检套件
    └── assets/                          # 自包含样例 PDF、合规样例论文与精读卡
```

---

## 完整环境与依赖清单

- **Python 版本要求**：**`Python >= 3.10`**（脚本使用 PEP 604 `X | None` 语法）。

| 组件 / 包名 | 最低版本 | 必选 / 可选 | 用途说明 |
|---|---|---|---|
| `Python` | `>= 3.10` | **必选** | 运行全部 13 个核心脚本与 36 项自检 |
| `pypdf` | `>= 4.0` | **必选** | P3.5 `pdfpages.py` 印刷页码锚点切分与倒序页码自动校正 |
| `python-docx` | `>= 1.1` | **必选** | P9 `md2docx.py` Word 生成与 P9.5 `docxcheck.py` 版式核验 |
| `lxml` | `>= 4.9` | **必选** | `python-docx` 底层 OOXML 节点与三线表操作 |
| `markitdown[pdf]` | `>= 0.1.0` | **必选** | P3 `mdconvert.py` 文档转 Markdown（**必须带 `[pdf]` extras**，转 PDF 依赖 `pdfminer`） |
| `pypdfium2` | `>= 4.0` | 可选（推荐） | P9.5 将导出的 PDF 逐页渲染为 PNG 供多模态看图验收 |
| `playwright` | `>= 1.40` | 可选 | P2 随附下载器自动点击下载（**有桌面 Edge/Chrome 时无需运行 `playwright install chromium`，省 139 MB**） |
| `cnki-mcp`（MCP 服务器） | — | 可选 | P1 全自动知网机构检索；**未安装时走浏览器导出 TXT/CSV + `journal_filter.py` 无缝降级** |
| `cnki-dl`（MCP 服务器） | — | 可选 | P2 对话内单篇补漏下载（可用随附 `scripts/cnki_downloader/server.py` 启动） |

```bash
# 推荐：直接运行一键安装器（自动安装必选 + 推荐依赖并跑 36 项自检）
python <技能目录>/scripts/setup_env.py --install

# 如需手工 pip 安装：
python -m pip install "pypdf>=4.0" "python-docx>=1.1" "lxml>=4.9" "markitdown[pdf]>=0.1.0" "pypdfium2>=4.0"

# 可选：仅当需要自动批量下载器时再装 playwright（Windows 有 Edge 无需再执行 playwright install chromium）
python -m pip install "playwright>=1.40"
```

单独运行离线自检：

```bash
python <技能目录>/tests/skilltest.py
```

预期输出：`结果：通过 36 / 失败 0 / 跳过 0（共 36）`。

---

## 更新记录

### 2026-12-21 小白零门槛开箱体验与法学红队批判（v2.4）

- **新增小白一键环境医生与安装器（`scripts/setup_env.py`）**：自动校验 `Python >= 3.10`、一键安装必选核心库与 `pypdfium2`、自动探测桌面 Edge/Chrome（明确跳过 139 MB Playwright Chromium 下载）、检测 Office 转换器与 `cnki-mcp`（未装时不报错，直接提示免配置开跑路径），并自动拉起 36 项自检验收。
- **正式补齐法学专属「P0 选题红队纠错批判」三件套**：新增 `references/topic-redteam-guide.md`、`assets/topic-redteam-template.md` 与 `scripts/topic_redteam.py`，与 P0「选题四问正向立论」明确分工不重复打卡，聚焦 **R1–R6 六大法学致命盲区**（法条时效与过渡条款、法源位阶错认、伪教义学政策倡议、最强反对说与相反权威判例、概念与比较法排异、实证选择偏差）；脚本硬拦截空壳打卡、未处置「致命」项、实证缺 R6 及 AI 代签研究者终裁。
- **彻底打通无 MCP 电脑的 P1 检索通路**：`scripts/journal_filter.py` 在保持原有 73 刊精确白名单逻辑不变的前提下，新增对知网网页导出文件（RefWorks `.txt`、GB/T 7714 `.txt`、`.csv`/`.tsv`）的原生解析与自动排除硕博/报纸/会议，没装 `uv` 和 `cnki-mcp` 的电脑也能零门槛跑完全流程。
- **文档与测试全面对齐**：彻底清理 README 历史残留的自检项数不一致（全篇统一为 **36 项**），顶部新增「小白 3 分钟零基础开跑指南」，明确 Windows 自带 Edge 免装 Playwright 内核；`tests/skilltest.py` 扩充至 **36 项全绿**。

### 2026-12-11 知网下载器解绑内置浏览器与风控桌面回退（v2.3）

- **不锁死 Playwright 内置 Chromium**：`scripts/cnki_downloader/download.py` 动态探测本机桌面 Edge/Chrome/Firefox，支持 `--browser auto|msedge|chrome|playwright|system` 与 `--browser-exe`，遇知网风控自动分级切换桌面浏览器，必要时调用日常桌面浏览器直开接管。

### 2026-12-11 法源专业规范、脚本回归与模板补齐（v2.2）

- 拆分六类独立法律来源（将指导性案例独立于司法解释并注明「裁判理由参照」），法条核对改为按争议/行为发生时点适用版本＋过渡条款＋关键条文对照 `flk.npc.gov.cn`；P9.5 `papercheck.py` 门控显式带 `--min-chars 2000`；`docxcheck.py` 拦截 0 脚注假通过；`citecheck.py` 统一 A–H 硬拦 / I 人工确认口径；下载器增加知网官方域名白名单；新增 `assets/` 标准模板目录。

### 2026-12-11 架构与质量全面升级（v2.0 / v2.1）

- 渐进式披露瘦身 `SKILL.md` 并拆分 `references/` 按需参考文档；新增 73 刊精确白名单与 `journal_filter.py`；全面加固 `papercheck`/`citecheck`/`md2docx`/`docxcheck`/`pdfpages`（含 `--auto-start` 倒序页码自动校正）；`download.py` 精确匹配 Playwright Chromium 版本号。

## License

MIT
