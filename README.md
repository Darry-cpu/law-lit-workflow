# law-lit-workflow（v3.0.1）

法学文献与论文**一键安装＋免 `uv` 知网 MCP（自动检索 `cnki-mcp` + 自动下载 `cnki-dl`）→ P0 选题四问与法学红队纠错批判 → 知网 73 刊精确白名单检索 → 多桌面浏览器回退 PDF 下载 → 转 MD 与印刷页码锚点 → 单篇精读 → 多文档综合 → 六类法源证据映射 → 三线写作（综述 / 规范论文 / 实证论文）→ 法学引注规范化 → P9.4 自动语言校对、双稿内容保真核对与无损回退 → P9.5 一键总检并静默交付原生页下注 Word**的端到端工作流 Skill。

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
6. 自动跑完 **54 项离线自检套件**，看到 **`结果：通过 54 / 失败 0 / 跳过 0（共 54）`** 即全部就绪！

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
   - 内置 `scripts/setup_cnki_mcp.py`，独立隔离虚拟环境一套解决检索与下载全部依赖，国内网络自动回退清华 PyPI 镜像；自动幂等打防自锁（兼容 `0.2.0`/`0.2.1`）与桌面 Edge/Chrome 通道复用补丁；自动初始化默认档案并安全写入主流 AI 客户端配置；系统 Python 直接跑 `download.py` 也会自动委托该独立环境。
2. **P0 选题四问立论 ＋ 法学专属红队纠错批判**
   - 先用「选题四问」完成正向立项，再用 `scripts/topic_redteam.py` 围绕 **R1–R6 六大法学致命盲区**反向证伪；硬拦截空壳打卡、未处置「致命」项、实证论文缺 R6 核查以及 AI 代签「研究者终裁」。
3. **六类独立法律来源与适用时点审计**
   - 严格区分**法律及行政法规**、**司法解释**、**指导性案例**（独立于司法解释，注明「裁判理由参照」）、**人民法院案例库入库参考案例**、**其他裁判文书**、**学术文献**。
   - 法条按**争议/行为发生时点适用版本**与**过渡条款**核对；关键条文提醒人工对照国家法律法规数据库（`flk.npc.gov.cn`）原文；指导性案例与入库参考案例案号以北大法宝/元典为准并注明来源库。
4. **三体系法学核心期刊精确白名单（73 刊并集 + 兼容网页 TXT/CSV）**
   - 内置 `references/journal-whitelist.json` 与 `scripts/journal_filter.py`，执行去书名号、卷期后缀剥离与别名映射后的**精确集合匹配**（杜绝《时代法学》误中《法学》），兼容 `cnki-mcp` JSON 与知网网页导出的 RefWorks/GB-T 7714 `.txt`、`.csv`/`.tsv`，自动剔除硕博/报纸/会议。
5. **不锁死 Playwright 内置浏览器，遇风控自动回退桌面浏览器**
   - `scripts/cnki_downloader/download.py` 强制校验知网官方域名白名单（`kns.cnki.net` 及 `*.cnki.net`），遇安全验证自动切换桌面 Edge/Chrome 或日常桌面浏览器直开接管。
6. **P9.4 / P9.5 自动校对、独立语义复核、四方 SHA-256 绑定与原子交付**
   - 只做内容保真与法学语言校对（不加针对检测器的规则）；保留 P9 原稿，另存润色稿，输出路径严禁以相对路径、硬链接或符号链接指向原稿。
   - **双稿脚本核对 ＋ 独立语义复核缺一不可**：`scripts/fidelitycheck.py` 逐段有序核对法条/案号/引文/脚注位次/金额/日期/数字/当事人/规范模态/例外/否定锚点，再由独立复核者直接同时看原稿与改稿检查义务强度、适用条件、例外、否定范围与主体并落盘带 SHA-256 绑定的 `语义复核.json`（缺失、过期或非 PASS 均阻断放行）。
   - **全新原子导出＋四方绑定防替换**：`scripts/gatecheck.py` 强制校验 `--original` 与 `--review`、串跑全部 Markdown 门控，随后从复核稿全新导出临时 Word 并经 `docxcheck.py --source-md` 逐段核对正文、表格、脚注与引用位置，通过后才原子替换正式 Word 并生成四方 SHA-256 绑定清单（`*.manifest.json`）；失败绝不动原稿与上次合格 Word；交付前支持 `--verify-delivery` 防验完后替换 Word。
7. **54 项全绿离线自检 ＋ 共享精简架构**
   - 共享模块 `scripts/_md_utils.py` 统一脚注剥离、HTML 注释清理、SHA-256 计算与底层同源路径防线；`SKILL.md` 精简至 ~22 KB；`tests/skilltest.py` 覆盖 54 项正反向回归测试。

---

## 目录结构

```text
skills/law-lit-workflow/
├── SKILL.md                             # 主控编排流程（精简至 ~22 KB，P0–P9.5 + 5 道硬门控）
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
│   └── conflict-resolutions.md          # 12 条多技能冲突终局裁决 + 外部技能缺失平滑降级矩阵
├── scripts/                             # 16 个核心脚本 + 1 个内部共享模块 + 1 个知网下载 MCP/CLI 组件
│   ├── _md_utils.py                     # 内部共享脚注剥离、HTML 注释清理、SHA-256 与路径同源防线
│   ├── setup_env.py                     # 新电脑一键全套安装与环境医生（串联核心库 + 知网 MCP + 自检）
│   ├── setup_cnki_mcp.py                # 知网 MCP（cnki-mcp + cnki-dl）免 uv 安装、自动打补丁、档案初始化与客户端注册
│   ├── topic_redteam.py                 # P0 法学红队批判表初始化与防空壳硬校验
│   ├── journal_filter.py                # P1 白名单精确过滤（支持 JSON / RefWorks TXT / GB-T 7714 TXT / CSV）
│   ├── cnki_preflight.py                # P1/P2 知网服务链、档案单例锁与补丁状态体检/清理
│   ├── mdconvert.py                     # P3 文档批量转 UTF-8 Markdown
│   ├── pdfpages.py                      # P3.5 PDF 物理页→印刷页锚点映射（含 --auto-start 倒序校正）
│   ├── carddigest.py                    # P4/P5 精读卡章节抽检
│   ├── citecheck.py                     # P8/P9.5 法学引注体例核查（A–H 硬拦，I 人工确认）
│   ├── md2docx.py                       # P9 原生页下注 + 三线表 + 仿宋法条块引用 Word 原子导出
│   ├── fidelitycheck.py                 # P9.4 原稿↔润色稿双稿内容保真核对、自动段/节回退与高回退比例提醒
│   ├── stripbold.py                     # P9.4 正文去加粗（兼容并规范化摘要/关键词标签）
│   ├── fixquotes.py                     # P9/P9.4 半角双引号成对转中文弯引号（--check 严格拦截残留半角引号）
│   ├── docxcheck.py                     # P9.5 Word 四要件、版式规范与 --source-md 逐段/表格/脚注/引用位置一致性核查
│   ├── papercheck.py                    # P9.5 正文字数/摘要/禁语/关键词/结论/脚注硬指标 ＋ 纯法学语言校对提示
│   ├── gatecheck.py                     # P9.5 正式交付放行门控（强制原稿＋语义复核＋全新原子导出＋四方 SHA-256 绑定）
│   └── cnki_downloader/                 # P2 知网 PDF 批量下载器与 cnki-dl MCP 服务器（支持桌面 Edge/Chrome 风控回退）
└── tests/
    ├── skilltest.py                     # 54 项正反向离线自检套件
    └── assets/                          # 自包含样例 PDF、合规样例论文与精读卡
```

---

## 完整环境与依赖清单

- **Python 版本要求**：全自动知网 MCP（含 `cnki-mcp`）要求 **`Python >= 3.11`**（推荐 **Python 3.12**）；仅跑核心写作流程（免 MCP 降级模式）最低 **`Python >= 3.10`**。

| 组件 / 包名 | 最低版本 | 必选 / 可选 | 用途说明 |
|---|---|---|---|
| `Python` | `>= 3.11`（核心 `>= 3.10`） | **必选** | 运行全部 16 个核心脚本、知网 MCP 独立环境与 54 项自检 |
| `pypdf` | `>= 4.0` | **必选** | P3.5 `pdfpages.py` 印刷页码锚点切分与倒序页码自动校正 |
| `python-docx` | `>= 1.1` | **必选** | P9 `md2docx.py` Word 生成与 P9.5 `docxcheck.py` 版式核验 |
| `lxml` | `>= 4.9` | **必选** | `python-docx` 底层 OOXML 节点与三线表操作 |
| `markitdown[pdf]` | `>= 0.1.0` | **必选** | P3 `mdconvert.py` 文档转 Markdown（**必须带 `[pdf]` extras**，转 PDF 依赖 `pdfminer`） |
| `pypdfium2` | `>= 4.0` | 推荐（一键自动装） | P9.5 将导出的 PDF 逐页渲染为 PNG 供多模态看图验收 |
| `cnki-mcp`（独立 venv 自动装） | `>= 0.2.0` | 推荐（一键自动装） | P1 全自动知网机构检索（`setup_cnki_mcp.py` 自动打防自锁 + 桌面 Edge/Chrome 补丁并注册客户端；**无需 `uv`**） |
| `cnki-dl`（随包自带 `server.py`） | 内置 | 推荐（一键自动注册） | P2 自动下载知网 PDF（复用 `cnki-mcp` 同一隔离 venv 与同款桌面浏览器引擎，无需另下 139 MB 内核） |

常用维护与检验命令：

```bash
# 1) 小白一键全套安装（核心依赖 + 知网 MCP 自动安装/打补丁/注册客户端 + 54 项自检）
python <技能目录>/scripts/setup_env.py --install

# 2) 仅检查或单独开通/修复知网 MCP（免 uv）
python <技能目录>/scripts/setup_cnki_mcp.py --check
python <技能目录>/scripts/setup_cnki_mcp.py --install --register-mcp
python <技能目录>/scripts/setup_cnki_mcp.py --login          # 弹出浏览器完成一次性知网机构登录

# 3) P9.5 正式交付放行（强制原稿＋语义复核绑定＋全新原子导出＋四方 SHA-256 绑定）
python <技能目录>/scripts/gatecheck.py output/论文_润色版.md output/论文_润色版.docx --original output/论文.md --review output/论文_语义复核.json --min-chars 2000
python <技能目录>/scripts/gatecheck.py --verify-delivery output/论文_润色版.docx.manifest.json

# 4) 单独运行 54 项离线自检套件
python <技能目录>/tests/skilltest.py
```

预期自检输出：`结果：通过 54 / 失败 0 / 跳过 0（共 54）`。

---

## 更新记录

### 2026-12-23 P9.5 交付放行逻辑与四方校验值绑定补丁（v3.0.1）

- **强制原稿与独立语义复核绑定**：`scripts/gatecheck.py` 将 `--original` 与 `--review` 设为正式交付必填项；校验原稿可读性及语义复核 JSON 中的实时 `original_sha256` / `revised_sha256`、五大法学语义检查维度与 `verdict == "PASS"`，脚本通过不能代替语义复核，复核缺失或改稿后过期立即阻断。
- **全新原子导出＋正文/表格/脚注/引用位置全核对＋四方绑定防替换**：
  - `scripts/docxcheck.py` 新增 `--source-md`，基于 OOXML 逐段核对导出 Word 与复核 Markdown 的正文、表格单元格、脚注文本与脚注引用精确字符偏移，彻底拦截“新版 Markdown 配旧 Word”；
  - `scripts/gatecheck.py` 默认先写同目录临时 `.docx`，全量验收通过且二次核对输入哈希未变后才原子替换正式 Word，失败绝不动原稿与上次合格 Word，并写入四方 SHA-256 绑定清单（`*.manifest.json`）及 `--verify-delivery` 防验完后替换 Word；
  - `scripts/_md_utils.py` 新增跨路径写法与链接防线（`is_same_physical_file`，拦截相对路径、大小写变体、硬链接、符号链接与目录联接指向原稿），全面接入 `fidelitycheck.py`、`md2docx.py` 与 `gatecheck.py`；`fidelitycheck.py` 同时将例外条款校验收紧为逐词有序比对（拦截「除法律另有规定外」改为「除合同另有约定外」）。
- **回归测试扩充至 54 项全绿 ＋ 真实模型两句语义复核实测**：新增新版 Markdown 配旧 Word、缺原稿、复核后又改稿、验完后换 Word、输出指向原稿（相对路径＋链接）且失败不动原稿与上次合格 Word 等回归测试，并由独立真实模型完成「应当→可以」与「除法律另有规定外→除合同另有约定外」语义复核实测。

### 2026-12-23 全面架构精简、漏洞修补与 P9.5 一键总检（v3.0）

- **修补真实校验漏洞与边界隐患**：
  - 修复 `scripts/fixquotes.py --check` 漏判成对残留半角直引号的假通过漏洞；
  - `scripts/citecheck.py` 与 `scripts/md2docx.py` 统一剥离行内/整行 HTML 注释（防 `<!-- parties: ... -->` 误报空格或泄露进 Word）；`scripts/docxcheck.py` 增补未解析 Markdown 链接与注释泄露检测；
  - `scripts/cnki_preflight.py` 直接复用 `cnki_downloader/download.py` 的精确版本浏览器探测，消除重复低精度扫描；
  - 同步更新 `assets/handover-template.md` 对齐 P0 红队门控与 P9.4 静默保真闭环。
- **代码架构去重与彻底清除检测器残留**：
  - 抽取纯标准库共享模块 `scripts/_md_utils.py`，统一 `papercheck`/`citecheck`/`md2docx`/`fidelitycheck` 的脚注剥离与 `mdconvert`/`pdfpages` 的断行拼接逻辑，消除约 180 行重复代码；
  - 将 3 项纯法学语言校对提示（硬禁用词、工程黑话、英文被动/双破折号，跳过块引用/直引/脚注、仅提示不硬拦）收编至 `scripts/papercheck.py`，移除残留旧检测器对抗脚本 `aicheck.py`。
- **P9.4 高回退提醒 ＋ P9.5 一键总检入口**：
  - `scripts/fidelitycheck.py` 新增 `--warn-rollback-ratio 0.5`：回退比例超过 50% 时输出一行极简提示（仍不贴差异表）；
  - 新增 `scripts/gatecheck.py` 一键串联 P9.5 全部 6 道机械门控（`papercheck`/`citecheck`/`fidelitycheck`/`stripbold`/`fixquotes`/`docxcheck`），杜绝模型漏项或漏传参数。
- **主控文档大幅瘦身与 48 项全量回归验证**：
  - `SKILL.md` 在零约束损失前提下由 `29.5 KB` 精简至 **`~22 KB`**，同步去重 `references/conflict-resolutions.md` 与 `scripts/cnki_downloader/README.md`；`tests/skilltest.py` 扩充至 **48 项全绿**。

### 2026-12-23 P9.4 自动校对、双稿内容保真核对与无损回退（v2.7）

- 新增 `scripts/fidelitycheck.py` 与 `references/polish-and-fidelity-guide.md`，实现原/改双稿按段有序保真核对（拦截「应当→可以」、金额互换、脚注挪句、当事人互换等）、自动段/节回退及仅交付最终 Word 的静默闭环。

### 2026-12-21 知网 MCP 免 `uv` 一键开箱即用与小白安装体验（v2.4 / v2.5）

- 新增 `scripts/setup_env.py` 与 `scripts/setup_cnki_mcp.py`（免 `uv` 隔离 venv、自动打 `0.2.0`/`0.2.1` 登录防自锁与桌面 Edge/Chrome 通道补丁、自动初始化默认档案与客户端注册）；补齐 P0 法学 R1–R6 红队批判三件套；`journal_filter.py` 原生兼容知网网页导出 RefWorks/GB-T 7714 TXT 与 CSV。

### 2026-12-11 架构重构、法源规范与桌面浏览器回退（v2.0 – v2.3）

- 拆分按需参考与 `assets/` 模板；内置 73 刊精确白名单与 `journal_filter.py`；明确六类独立法律来源与法条时点审计；加固 `papercheck`/`citecheck`/`md2docx`/`docxcheck`/`pdfpages`（含 `--auto-start`）；下载器支持知网域名白名单与多桌面浏览器风控回退。

## License

MIT
