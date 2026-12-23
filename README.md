# law-lit-workflow

法学文献与论文**一键环境安装＋知网 MCP（自动检索 `cnki-mcp` + 自动下载 `cnki-dl`）免 `uv` 一键开通 → P0 选题四问与法学红队纠错批判 → 知网核心期刊精确白名单检索 → 多桌面浏览器回退 PDF 下载 → 转 MD → 印刷页码锚点 → 单篇精读 → 多文档综合 → 六类法源证据映射 → 三线写作（综述 / 规范论文 / 实证论文）→ 法学引注规范化 → 原生页下注 Word → 去 AI 味另存＋版式清理 → 机械与渲染验收**的端到端工作流 Skill。

兼容 Antigravity、WorkBuddy、MiMo Desktop / MiMoCode、Claude Code、Cursor、Windsurf 等所有支持 `SKILL.md` 与 MCP 的 AI 助手，**任何新电脑一条命令即可把写作依赖与知网自动检索/下载 MCP 全部配齐**。

---

## 小白 3 分钟零基础开跑指南（含知网自动检索 + 自动下载一键开通）

> **不需要提前装 `uv`、不需要手工改 `cnki-mcp` 源码补丁、不需要手敲 `mcp_config.json`、Windows 自带 Edge 免下 139 MB Playwright 内核！**

### 第 1 步：把整个 `skills/law-lit-workflow` 文件夹复制到你的 AI 助手技能目录

```bash
# 通用 .agents / Antigravity
cp -r skills/law-lit-workflow ~/.agents/skills/

# WorkBuddy 用户
cp -r skills/law-lit-workflow ~/.workbuddy/skills/

# MiMoCode 用户
cp -r skills/law-lit-workflow ~/.config/mimocode/skills/
```

### 第 2 步：运行一条命令，装齐核心依赖并自动开通知网 MCP（推荐 Python >= 3.11，最佳 3.12）

```bash
python <技能目录>/scripts/setup_env.py --install
```

这一条命令会自动完成 **6 件事**：
1. 安装全部写作必选核心依赖（`pypdf`、`python-docx`、`lxml`、`markitdown[pdf]`）与推荐看图库（`pypdfium2`），PyPI 受阻时自动切换清华国内镜像；
2. 在独立隔离环境 `~/.law-lit-workflow/cnki-venv` 自动安装 **`cnki-mcp`（自动检索）**，同时驱动随附 **`cnki-dl`（自动下载）**，**全程不依赖 `uv`**；
3. 自动给 `cnki-mcp` 打好**登录防自锁补丁**（同时兼容 `0.2.0` / `0.2.1`，彻底解决无头预检抢锁导致 30 秒超时）；
4. 自动给 `cnki-mcp` 与 `cnki-dl` 绑定**同一本机桌面浏览器（Windows 自带 Edge 或 Chrome）**，共享登录 Cookies 且**省去 139 MB Playwright Chromium 下载**；
5. 自动初始化 `~/.cnki-mcp/profiles/default` 默认档案（防止新电脑首次启动 `cnki-mcp` 报错退出），并安全备份合并写入本机 AI 客户端的 MCP 配置文件（同时打印通用 JSON 片段供其他客户端粘贴）；
6. 自动跑完 **46 项离线自检套件**，看到 **`结果：通过 46 / 失败 0 / 跳过 0（共 46）`** 即全部就绪！

### 第 3 步：重启客户端并完成一次性知网机构登录，直接对话写论文

1. **重启（或重载）你的 AI 助手**，让刚写入的 `cnki-mcp` 与 `cnki-dl` 生效；
2. **一次性机构登录**（仅首次需要，登录后 Cookies 长期持久保存）：运行一次下面命令（或在 AI 对话里直接说“先帮我登录知网”），在弹出的 Edge/Chrome 窗口中完成学校/机构登录即可：
   ```bash
   python <技能目录>/scripts/setup_cnki_mcp.py --login
   ```
3. **开始写论文**：在对话里说 `用 law-lit-workflow 帮我以“×××”为主题写一篇 8000 字法学论文`，从 P0 红队批判 → P1 知网自动检索与 73 刊精确白名单过滤 → P2 自动下载 PDF → P3–P9.5 成稿与原生页下注 Word 一气呵成！

> **离线或 Python 3.10 降级兜底**：若当前电脑只有 Python 3.10 或暂未接通机构知网，运行 `setup_env.py --install --no-cnki` 即可零阻碍开跑——在普通浏览器导出知网 RefWorks `.txt` 或 `.csv` 交给 `scripts/journal_filter.py` 过滤，后续 P3–P9.5 同样全自动。

---

## 核心特性

1. **知网 MCP（`cnki-mcp` 自动检索 + `cnki-dl` 自动下载）免 `uv` 一键开箱即用**
   - 内置 `scripts/setup_cnki_mcp.py`，独立隔离虚拟环境一套解决检索与下载全部依赖，国内网络自动回退清华 PyPI 镜像。
   - **自动幂等打两类补丁**（先备份 `.bak` + Python 语法校验）：① 移除 `tool_registry.py` 登录无头抢锁（兼容 `0.2.0` / `0.2.1`）；② 给 `runtime.py` 与 `auth.py` 注入桌面 Edge/Chrome 通道回退，不锁死 Playwright 139 MB 内置浏览器，并让 `cnki-mcp` 与 `cnki-dl` 使用同款浏览器引擎无缝共享登录态。
   - **自动初始化默认档案 + 安全注册客户端配置**：自动识别 Antigravity / WorkBuddy / MiMoCode / Cursor / Claude Code / Windsurf，合并写入前自动备份 `.bak`，保留其他服务且防多实例重复注册；命令行直接用系统 Python 调 `download.py` 时也会自动无缝委托给独立 venv，杜绝 `ModuleNotFoundError`。
2. **P0 选题四问立论 ＋ 法学专属红队纠错批判（融合不重复打卡）**
   - 先用「选题四问」（真实存在／尚未解决／有研究价值／现在能完成）完成正向立项；再用 `scripts/topic_redteam.py` 与 `references/topic-redteam-guide.md` 扮演顶刊匿名审稿人，围绕 **R1–R6 六大法学致命盲区**（法条时效与过渡条款、法源位阶错认、伪教义学政策倡议、最强反对说与相反权威判例、概念与比较法排异、实证选择偏差）发起具体、有据的反向证伪。
   - **防空壳硬校验**：未填满 3 条具象攻击、留有占位词、存在未处置「致命」项、实证论文缺 R6 核查，或「研究者终裁」由 AI 代填，一律返回非零退出码阻断进入 P1。
3. **六类独立法律来源与适用时点审计（法学专业规范）**
   - 严格区分六类法律来源及其效力：**法律及行政法规**（宪法统领）、**司法解释**、**指导性案例**（独立于司法解释，注明「裁判理由参照」）、**人民法院案例库入库参考案例**、**其他裁判文书**、**学术文献**。
   - 法条按**争议/行为发生时点适用版本**及修订前后**过渡条款**核对；日常经元典/北大法宝记录效力状态与版本日期，**直接决定核心结论的关键条文提醒人工对照国家法律法规数据库（`flk.npc.gov.cn`）原文**；指导性案例与入库参考案例案号以北大法宝/元典为准并注明来源数据库。
4. **三体系法学核心期刊精确白名单（73 刊并集 + 兼容网页 TXT/CSV）**
   - 内置 `references/journal-whitelist.json`（CLSCI 32 刊 / CSSCI 含扩展版与集刊 66 刊 / 北大核心 37 刊，并集 73 刊）与 `scripts/journal_filter.py`。
   - 执行去书名号、卷期后缀剥离与别名映射后的**精确集合匹配**（杜绝子串包含匹配导致《时代法学》误中《法学》），原生兼容 `cnki-mcp` JSON 与知网网页导出的 RefWorks/GB/T 7714 `.txt`、`.csv`/`.tsv`，自动剔除硕博论文/报纸/会议。
5. **不锁死 Playwright 内置浏览器，遇风控自动回退桌面浏览器**
   - `scripts/cnki_downloader/download.py` 强制校验知网官方域名白名单（`kns.cnki.net` 及 `*.cnki.net`），动态探测本机桌面 Edge/Chrome/Firefox，遇安全验证或频控自动分级切换桌面浏览器，必要时调用日常桌面浏览器直开接管。
6. **P9.4 自动语言校对、双稿内容保真核对与自动回退闭环（`scripts/fidelitycheck.py` + `references/polish-and-fidelity-guide.md`）**
   - **只做内容保真和法学语言校对，不加针对检测器的规则**；保留 P9 原稿，另存润色稿。
   - **双稿逐段比对（不用单稿扫描代替，不凭词频相同放行）**：按对应段落有序核对法条块引用（`>` 逐字一致）与条号、案号、直接引文、脚注定义与所在句位置（防挪句）、金额与当事人绑定（防互换）、日期、数字、已标记当事人，以及义务强度/规范模态、例外、适用条件与否定范围锚点，配合 AI 结合上下文复查隐性语义与结论是否漂移。
   - **自动修复、无损回退与静默交付**：发现问题自动修复并重查（上限 2 轮），拿不准是否等义、无法对齐或重试仍不过的段/节自动回退为原稿，绝不为过检删内容；从最终复核版导出 Word（P9.5 再改正文须再复核重导）；正常仅向用户交付最终一份 Word 论文，原稿、润色稿与校对记录静默留存工作目录，仅遇无法自动解决的交付阻塞时告知用户。
7. **真拦截级机械门控 ＋ 46 项正反向离线自检**
   - `scripts/papercheck.py`（P9.5 默认带 `--min-chars 2000`）：硬拦截正文字数过短、摘要越界与零自我指称禁语、关键词 3–5 个及溯源、结论分点或大段雷同、第一人称超限、客套语与脚注断号。
   - `scripts/citecheck.py`：**A–H 项硬拦截**（支持 `--style` 期刊体例覆盖，按「作者＋篇名/书名」归一化防同作者同刊不同篇误合并）；**第 I 项（完全重复脚注）明确为人工确认项，不计入硬拦截退出码**。
   - `scripts/docxcheck.py`：核验 `footnotes.xml` 四要件与 ID 集合严丝合缝（**不允许 0 条目对 0 引用假通过**）、正文 0 违规加粗、标题纯黑无主题蓝及 0 Markdown 字面符号泄露。
   - `tests/skilltest.py`：**46 项全绿离线自检**，涵盖安装与正反双斜杠零盘符扫描、一键环境医生、知网 MCP 0.2.0/0.2.1 自动补丁＋桌面通道回退＋档案初始化＋客户端配置安全合并、P0 红队正反向拦截、知网 TXT/CSV 解析、下载器域名白名单与浏览器回退链、P9.4 双稿保真三条虚构稿件完整路径（正常润色交付 / 应当改可以＋金额互换＋脚注挪句全拦截 / 存疑段落与不对齐整节自动回退并继续交付整篇 Word）、`aicheck` 单稿语言辅助测试、正向冒烟及 9 项逆向门控测试。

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
├── references/                          # 6 份按需加载专题指南与数据表
│   ├── topic-redteam-guide.md           # P0 六大法学红队攻击维度、严重度分级与终裁铁律
│   ├── journal-whitelist.json           # 73 刊三体系法学核心期刊白名单与别名表
│   ├── cnki-and-pdf-guide.md            # 知网 MCP 一键开通、登录探路、多实例锁排障与 PDF 隔离规则
│   ├── polish-and-fidelity-guide.md     # P9.4 自动语言校对、双稿保真核对、自动回退与静默交付闭环指南
│   ├── word-and-rendering-guide.md      # 原生页下注、PDF 渲染看图验收、PS 编码与特殊尾注附录
│   └── conflict-resolutions.md          # 12 条多技能冲突终局裁决 + 外部技能缺失平滑降级表
├── scripts/                             # 16 个确定性核心脚本 + 1 个知网下载 MCP/CLI 组件
│   ├── setup_env.py                     # 新电脑一键全套安装与环境医生（串联核心库 + 知网 MCP + 自检）
│   ├── setup_cnki_mcp.py                # 知网 MCP（cnki-mcp + cnki-dl）免 uv 安装、自动打补丁、档案初始化与客户端注册
│   ├── topic_redteam.py                 # P0 法学红队批判表初始化与防空壳硬校验
│   ├── journal_filter.py                # P1 白名单精确过滤（支持 JSON / RefWorks TXT / GB-T 7714 TXT / CSV）
│   ├── cnki_preflight.py                # P1/P2 知网服务链、档案单例锁与补丁状态体检/清理
│   ├── mdconvert.py                     # P3 文档批量转 UTF-8 Markdown
│   ├── pdfpages.py                      # P3.5 PDF 物理页→印刷页锚点映射（含 --auto-start 倒序校正）
│   ├── carddigest.py                    # P4/P5 精读卡章节抽检
│   ├── citecheck.py                     # P8/P9.5 法学引注体例核查（A–H 硬拦，I 人工确认）
│   ├── md2docx.py                       # P9 原生页下注 + 三线表 + 仿宋法条块引用 Word 生成（自动忽略 HTML 注释）
│   ├── fidelitycheck.py                 # P9.4 原稿↔润色稿双稿内容保真核对、自动段/节回退与静默记录生成
│   ├── aicheck.py                       # P9.4 单稿语言风格辅助诊断（不替代双稿保真核对）
│   ├── stripbold.py                     # P9.4 正文去加粗（兼容并规范化摘要/关键词标签）
│   ├── fixquotes.py                     # P9/P9.4 半角双引号成对转中文弯引号（跳过代码与注释）
│   ├── docxcheck.py                     # P9.5 Word 四要件（禁 0 脚注假通过）、违规加粗与标题颜色核查
│   ├── papercheck.py                    # P9.5 正文字数/摘要/禁语/关键词/结论/脚注硬指标核查
│   └── cnki_downloader/                 # P2 知网 PDF 批量下载器与 cnki-dl MCP 服务器（支持桌面 Edge/Chrome 风控回退）
└── tests/
    ├── skilltest.py                     # 46 项正反向离线自检套件
    └── assets/                          # 自包含样例 PDF、合规样例论文与精读卡
```

---

## 完整环境与依赖清单

- **Python 版本要求**：全自动知网 MCP（含 `cnki-mcp`）要求 **`Python >= 3.11`**（推荐 **Python 3.12**）；仅跑核心写作流程（免 MCP 降级模式）最低 **`Python >= 3.10`**。

| 组件 / 包名 | 最低版本 | 必选 / 可选 | 用途说明 |
|---|---|---|---|
| `Python` | `>= 3.11`（核心 `>= 3.10`） | **必选** | 运行全部 16 个核心脚本、知网 MCP 独立环境与 46 项自检 |
| `pypdf` | `>= 4.0` | **必选** | P3.5 `pdfpages.py` 印刷页码锚点切分与倒序页码自动校正 |
| `python-docx` | `>= 1.1` | **必选** | P9 `md2docx.py` Word 生成与 P9.5 `docxcheck.py` 版式核验 |
| `lxml` | `>= 4.9` | **必选** | `python-docx` 底层 OOXML 节点与三线表操作 |
| `markitdown[pdf]` | `>= 0.1.0` | **必选** | P3 `mdconvert.py` 文档转 Markdown（**必须带 `[pdf]` extras**，转 PDF 依赖 `pdfminer`） |
| `pypdfium2` | `>= 4.0` | 推荐（一键自动装） | P9.5 将导出的 PDF 逐页渲染为 PNG 供多模态看图验收 |
| `cnki-mcp`（独立 venv 自动装） | `>= 0.2.0` | 推荐（一键自动装） | P1 全自动知网机构检索（`setup_cnki_mcp.py` 自动打防自锁 + 桌面 Edge/Chrome 补丁并注册客户端；**无需 `uv`**） |
| `cnki-dl`（随包自带 `server.py`） | 内置 | 推荐（一键自动注册） | P2 自动下载知网 PDF（复用 `cnki-mcp` 同一隔离 venv 与同款桌面浏览器引擎，无需另下 139 MB 内核） |

常用维护命令：

```bash
# 1) 小白一键全套安装（核心依赖 + 知网 MCP 自动安装/打补丁/注册客户端 + 46 项自检）
python <技能目录>/scripts/setup_env.py --install

# 2) 仅检查或单独开通/修复知网 MCP（免 uv）
python <技能目录>/scripts/setup_cnki_mcp.py --check
python <技能目录>/scripts/setup_cnki_mcp.py --install --register-mcp
python <技能目录>/scripts/setup_cnki_mcp.py --patch          # 给本机已有 cnki-mcp 一键打防自锁+桌面浏览器补丁
python <技能目录>/scripts/setup_cnki_mcp.py --login          # 弹出浏览器完成一次性知网机构登录
python <技能目录>/scripts/setup_cnki_mcp.py --print-config   # 打印可手工粘贴的 mcpServers JSON

# 3) 单独运行 46 项离线自检套件
python <技能目录>/tests/skilltest.py
```

预期自检输出：`结果：通过 46 / 失败 0 / 跳过 0（共 46）`。

---

## 更新记录

### 2026-12-23 P9.4 自动校对、双稿内容保真核对、无损回退与静默交付闭环（v2.7）

- **新增 `scripts/fidelitycheck.py`（原稿↔润色稿双稿内容保真核对与自动回退引擎）**：
  - 严格按章节与对应段落顺序比对，不以单稿 `aicheck.py` 代替，也不以词频相同放行；逐段核对法条块引用（`>`）与条号、案号、直接引文（`“...”`）、脚注定义与所在句位置/语境锚点（防挪句）、金额与当事人绑定（防互换）、日期、数字、已标记当事人（支持不可见注释 `<!-- parties: ... -->`、`--parties` 及诉讼角色自动提取），以及义务强度/规范模态分级序列（拦截「应当→可以」及同段互换）、例外/条件/否定范围标记与反删减底线。
  - 支持 `--auto-rollback`、`--rollback-blocks`、`--rollback-sections` 与 `--report`：对核查不过、语义存疑或无法对齐的段落/整节自动恢复为原稿原文并立即全量重查，保留其余合规润色，核对记录静默写入工作目录。
- **重构 P9.4 为「自动润色 → 自动核对 → 自动修复/回退 → 仅交付最终 Word」静默闭环**：
  - 聚焦内容保真与法学语言校对（移除针对检测器的对抗规则，参考文档重构为 `references/polish-and-fidelity-guide.md`）；`md2docx.py` 与 `papercheck.py` 同步自动忽略 `<!-- parties: ... -->` 隐藏标记。
  - 明确 P9.5 二次改动正文须重跑双稿复核并重导 Word；正常仅交付最终一份 Word 论文，仅在自动修复与回退均无法解决的阻塞（如关键引文无出处或 Word 导出失败）时中断并向用户说明缺口。
- **扩充 `tests/skilltest.py` 至 46 项全绿**：新增 3 条虚构稿件完整路径测试（正常润色导出交付 / 「应当」改「可以」＋金额互换＋脚注挪句全拦截 / 有疑问段与不对齐整节自动回退并继续交付整篇 Word）。

### 2026-12-23 P9.4 双档位去 AI 味＋降知网 AIGC 与机械诊断（v2.6）

- **新增 `references/de-ai-and-aigc-guide.md`**：融合法学期刊写作规范与知网 AIGC 逆向防护规律（MIT 协议参考致谢 [mengxizhuo/fuckAIGC](https://github.com/mengxizhuo/fuckAIGC) V1.0），将 P9.4 升级为**双档位模式**——默认「档位 1：学术发表档」（清工程黑话与现代 LLM 优雅润色陷阱词双黑名单、消英文被动/双破折号、防知网 250–350 字跨段跨表滑窗连坐、500–1200 字分批紧贴骨架精修）；学位论文过机检按需启用「档位 2：知网过检档」，并强制挂载**法学安全 7 条硬防线**（锁死固定法学搭配中的单字「与」、禁将普通「需要」错改强行规范词「应当」、法条块引用/直引引号/脚注/数值表绝对只读、豁免法教义学实质辨析句、摘要严守 `papercheck.py` 字数与关键词溯源），附 3 组法学专属三方对照示范。
- **新增 `scripts/aicheck.py` 机械诊断脚本**：自动跳过法条块引用 `>`、直引引号 `“...”`、脚注定义区与纯数值表，精准定位双黑名单、空泛二元对照、英文双破折号/被动腔、四字格顿号串、短冒号过渡段与高危文字总结大表；默认提示定位（退出码 0 防误杀），知网过检前支持 `--strict` 硬卡控。
- **冲突裁决与离线自检同步升级**：`references/conflict-resolutions.md` 新增第 12 条终局裁决（法学语义不变量与术语保护绝对高于降 AIGC 词汇替换）；`tests/skilltest.py` 扩充至 **43 项全绿**。

### 2026-12-21 知网 MCP（自动检索 + 自动下载）免 `uv` 一键开箱即用（v2.5）

- **新增 `scripts/setup_cnki_mcp.py`（知网 MCP 一键安装、自动打补丁、默认档案初始化与客户端自动注册器）**：
  - 彻底摆脱 `uv` 前置依赖：用标准库 `venv` 在 `~/.law-lit-workflow/cnki-venv` 一套环境同时支撑 `cnki-mcp`（检索）与随附 `cnki-dl`（下载），PyPI 受阻时自动切清华镜像。
  - **自动幂等打全套补丁**：① 修补 `tool_registry.py`（同时兼容上游 `0.2.0` 与 `0.2.1`），移除 `auth.ensure_login()` 无头抢锁逻辑并修正 `state.profile` 笔误；② 修补 `core/runtime.py` 与 `core/auth.py` 支持 `CNKI_BROWSER_CHANNEL` 与桌面 Edge/Chrome 自动回退，Windows 无需下载 139 MB Playwright Chromium，并确保 `cnki-mcp` 与 `cnki-dl` 使用同款浏览器引擎共享登录态。
  - **防首次启动崩溃 + 自动写入客户端配置**：自动初始化 `~/.cnki-mcp/profiles/default/config.json`，避免 `cnki-mcp serve --transport stdio` 在新电脑首次启动因无档案直接退出；自动探测并备份后安全合并写入 Antigravity / WorkBuddy / MiMoCode / Cursor / Claude Code / Windsurf 的 MCP 配置（自动识别插件已有注册防止多实例抢锁），并提供 `--login` 一键弹出知网机构登录窗口。
- **全面打通一键入口与无缝衔接**：`scripts/setup_env.py --install` 默认一步完成核心依赖 + 知网 MCP 开通 + 自检；`scripts/cnki_downloader/download.py` 在系统 Python 缺 `playwright` 时自动无缝委托给独立知网 venv；`scripts/cnki_downloader/server.py` 支持读取 `CNKI_DL_BROWSER` 环境变量；`scripts/cnki_preflight.py` 同步支持检测独立 venv 补丁状态、Edge 进程与桌面浏览器。
- **离线自检扩充至 40 项全绿**：新增 4 项知网 MCP 专项自动化测试（只读体检与配置生成、`0.2.0`/`0.2.1` 登录防自锁幂等补丁、桌面通道回退补丁与档案初始化、客户端 JSON 安全合并与防覆盖校验）。

### 2026-12-21 小白零门槛开箱体验与法学红队批判（v2.4）

- 新增 `scripts/setup_env.py` 一键环境医生；正式补齐法学专属「P0 选题红队纠错批判」三件套（`references/topic-redteam-guide.md`、`assets/topic-redteam-template.md`、`scripts/topic_redteam.py`）覆盖 R1–R6 六大法学致命盲区；`scripts/journal_filter.py` 新增知网网页 RefWorks/GB-T 7714 TXT 与 CSV 原生解析。

### 2026-12-11 知网下载器解绑内置浏览器与风控桌面回退（v2.3）

- `scripts/cnki_downloader/download.py` 动态探测本机桌面 Edge/Chrome/Firefox，支持 `--browser auto|msedge|chrome|playwright|system` 与 `--browser-exe`，遇知网风控自动分级切换桌面浏览器，必要时调用日常桌面浏览器直开接管。

### 2026-12-11 法源专业规范、脚本回归与模板补齐（v2.2）

- 拆分六类独立法律来源（将指导性案例独立于司法解释并注明「裁判理由参照」），法条核对改为按争议/行为发生时点适用版本＋过渡条款＋关键条文对照 `flk.npc.gov.cn`；P9.5 `papercheck.py` 门控显式带 `--min-chars 2000`；`docxcheck.py` 拦截 0 脚注假通过；`citecheck.py` 统一 A–H 硬拦 / I 人工确认口径；下载器增加知网官方域名白名单；新增 `assets/` 标准模板目录。

### 2026-12-11 架构与质量全面升级（v2.0 / v2.1）

- 渐进式披露瘦身 `SKILL.md` 并拆分 `references/` 按需参考文档；新增 73 刊精确白名单与 `journal_filter.py`；全面加固 `papercheck`/`citecheck`/`md2docx`/`docxcheck`/`pdfpages`（含 `--auto-start` 倒序页码自动校正）；`download.py` 精确匹配 Playwright Chromium 版本号。

## License

MIT
