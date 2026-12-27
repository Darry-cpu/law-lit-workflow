---
name: law-lit-workflow
description: 法学文献与论文端到端工作流：一键安装与免 uv 知网 MCP（cnki-mcp 检索 + cnki-dl 下载）→ P0 选题四问与法学红队批判（含法域启用决策）→ 知网核心刊精确白名单检索（大陆 CLSCI/CSSCI/北大核心；可选台湾 TSSCI 与德/日/美外文，按法域隔离匹配）→ 域外官方法源单条查询与开放 PDF 硬验收（或本地合法导入）→ 多桌面浏览器 PDF 下载 → 印刷页码／边码／段号定位精读 → 六类法源证据映射（域外单列）→ 综述/规范/实证写作 → 按《中国法学》体例的中外文五语种引注核查 → P9.4 自动校对、双稿保真与自动回退 → P9.5 一键总检与原生页下注 Word 静默交付。Use when 用户说"按工作流检索论文""跑文献工作流""写法学文献综述""写法学论文""写实证法学论文"或给出法学研究主题要求执行检索到成稿全流程。Do NOT use for 日常法律咨询、劳动维权、合同审查、诉讼/仲裁文书起草或单条法条速查。
---

# 法学文献与论文端到端工作流（law-lit-workflow）

流水线 + 五道硬门控编排。主线：**P0 选题与红队 → P1 知网检索 → P2 全文下载 → P3 转 MD → P3.5 页码锚点 → P4 单篇精读 → P5 多文档综合 → P6 证据映射 → P7 三线写作 → P8 引注规范化 → P9 原生页下注 Word → P9.4 自动校对与双稿保真 → P9.5 一键总检与渲染验收**。

## Important：五大硬参数与五道硬门控（不可跳过）

- **滚动近五年**：`year_from = 当前年份 - 5`，`year_to = 当前年份`（`python "<技能目录>/scripts/journal_filter.py" --years` 获取），**严禁写死年份，两参数必同传**；该窗口**仅约束大陆知网主线**，德/日/美外文期刊豁免，台湾 TSSCI 按需且单列。
- **白名单放宽阈值**：精确命中 **< 8 篇** 方可逐级放宽；**永不收录**硕博学位论文、报纸、会议论文。
- **法域隔离**：`--region CN`（默认）行为与旧版完全一致；`TW/DE/JP/US/ALL` 只在被指定或被 P0 确认启用时使用，**严禁跨法域混配**（日本『法學』≠大陆《法学》），**严禁子串包含匹配**。
- **文献配比仅作参考**：总 15–20、大陆核心 10–14、德日美 3–5 是本项目比较法稿件的参考值，**不是刊物要求、也不作为放行条件**；按 DOI 去重，法条、裁判与同一论文的不同载体不重复凑数。
- **门控 1（P0 起点＋红队）**：完成「选题四问立论」（四项全过）＋「法学红队批判」（`scripts/topic_redteam.py --check plan/topic-redteam.md` 返回 0，致命项全处置且**研究者本人终裁**）＋「法域启用决策」（默认 `CN`；需比较法时写明启用哪些法域），**方可进入 P1**。
- **门控 2（P6 证据）**：`plan/evidence-map.md` 未落盘，**不得开始 P7 写作**；域外法源须单列一节并标注 `version_type` / `locator_type` / `retrieval_status`。
- **门控 3（P7 任务包）**：整篇论文线（B/C）的 `plan/` 三件套（`project-overview.md` / `outline.md` / `progress.md`）与各章任务包未落盘前，**不得起草章节**。
- **门控 4（P9.5 交付）**：正式交付必须提供可读原稿（`--original`）与绑定当前双稿 SHA-256 的独立语义复核记录（`--review`），由 `scripts/gatecheck.py` 全新原子导出 Word、逐段核对正文/表格/脚注/引用位置并生成四方绑定清单；**证据定位硬拦**：`version_type` 非 `VoR` 或 `locator_type = unverified` 的条目写成「第N页」终刊格式即阻断；交付前须过 `--verify-delivery`、**PDF 渲染看图**与结构质检，**任一未过或 Word 被替换严禁交付**。
- **门控 5（P9.4 保真与静默交付）**：语言校对**必须保留原稿并另存新稿**（输出路径严禁以任何路径写法或链接指向原稿），经 `fidelitycheck.py` 双稿核对＋独立语义复核自动修复/回退通过后再由 `gatecheck.py` 原子导出 Word（先写临时文件，失败不动原稿与上次合格 Word）；**正常只交付最终一份 Word（不逐条确认、不附差异表）**，仅在回退超 50% 时附一行极简说明，仅在自动修复/回退无法解决的交付阻塞时告知用户。

## 阶段总览与目录契约

| 阶段 | 核心执行 / 脚本 | 阶段产出物 |
|---|---|---|
| **P0 选题与红队** | `brainstorming-research` ＋ 四问 ＋ `topic_redteam.py` | `plan/project-overview.md`、`plan/topic-redteam.md`、`plan/outline.md`、`plan/progress.md` |
| **P1 检索** | `cnki-mcp` ＋ `journal_filter.py`（大陆精确白名单；`--region` 支持 TW/DE/JP/US/ALL；`--budget-check` 配比体检） | `plan/literature-search.md`（检索日志＋候选表，停下等确认） |
| **P2 全文下载** | `logout` → `cnki_downloader/download.py` / `cnki-dl`；域外走 `foreign_fetch.py`（source / fetch / import） | `%USERPROFILE%\Downloads\知网文献\<日期_主题>\*.pdf`；`plan/sources.md`（含域外五态＋原因码台账） |
| **P3 / P3.5 转译锚点** | `mdconvert.py` ＋ `pdfpages.py --locator-mode print\|rn\|para\|manuscript`（**页下注硬前提**） | `reading/*.md`；**`reading/paged/D编号_*.md`（精读与引注唯一主源）** |
| **P4 / P5 精读综合** | `paper-reading`（9 维法学）＋ `carddigest.py` ＋ `multi-document-summarization` | `reading/cards/D编号_精读卡.md`；`synthesis/综合摘要.md` |
| **P6 证据映射** | `literature-review`（六类法源＋三态标注＋域外单列＋版本/定位字段） | `plan/evidence-map.md` |
| **P7 三线写作** | 线 A 综述 / 线 B 规范 / 线 C 实证 ＋ 七条硬约束 | 综述或论文 `.md` 初稿 |
| **P8 / P9 引注出稿** | 《中国法学》体例（`zhongguofaxue-citation-guide.md`）＋ `citecheck.py`（五语种）＋ `md2docx.py`（真斜体） | 引注定稿 `.md`；原稿 `output/<论文名>.docx` |
| **P9.4 校对与保真** | 自动润色 ＋ `fidelitycheck.py`（双稿核对/回退）＋ 语义复核 | 另存润色稿、静默校对记录与复核后最终 `.docx` |
| **P9.5 总检与看图** | `gatecheck.py`（6 项串联）＋ PDF 渲染看图 ＋ 结构质检 | 机械全绿＋视觉与结构复核记录 |

- **项目目录**：在项目下建 `plan/`、`reading/`、`reading/paged/`、`reading/cards/`、`synthesis/`、`output/`；**PDF 严禁复制进项目目录**。
- **跨会话续作**：中断前复制 `assets/handover-template.md` 填全 `plan/HANDOVER.md`（含**本次任务 PDF 子文件夹绝对路径**）；续作首动作读它并沿用原 PDF 目录。
- **新电脑一键开通（推荐 Python ≥ 3.11）**：首次运行 `python "<技能目录>/scripts/setup_env.py" --install`，自动装齐核心库并调用 `setup_cnki_mcp.py` 免 `uv` 安装 `cnki-mcp`＋`cnki-dl`、自动打补丁、初始化档案并写入客户端 MCP 配置；重启后跑一次 `setup_cnki_mcp.py --login` 完成机构登录即永久直用。未装 MCP 时不阻塞，自动走网页导出 TXT/CSV → `journal_filter.py` 降级通路。

---

## P0 选题确认与法学红队门控

1. 加载 `brainstorming-research` 与 `humanities-thesis` 阶段零，明确文章类型（**期刊 / 学位 / 综述 / 实证**）、字数与目标期刊引注体例。
2. **选题四问硬门槛**（写入 `plan/project-overview.md`，四项全过）：**真实存在吗**（规范冲突或司法失灵有法条/判例支撑）、**尚未解决吗**（既有核心文献未解）、**有研究价值吗**（教义学或制度增量）、**现在能完成吗**（样本与工具链可达）。
3. **法学红队批判（反向证伪，不与四问重复打卡）**：按 `references/topic-redteam-guide.md` 围绕 **R1–R6 六大法学致命盲区**（法条时效与过渡条款／法源位阶错认／伪教义学政策倡议／最强反对说与相反判例／概念与比较法排异／实证选择偏差）初始化并填写 ≥3 条有据攻击：
   ```powershell
   python "<技能目录>/scripts/topic_redteam.py" --init plan/topic-redteam.md --title "<题目>" --type "<规范论文|实证论文|文献综述>"
   ```
   **「研究者终裁」须由研究者本人填写（AI 严禁代签）**，跑通 `topic_redteam.py --check plan/topic-redteam.md`（未处置 `致命` 项或占位词直接阻断）并落盘 `plan/` 四件套后进入 P1。
4. **法域启用决策（写入 `plan/project-overview.md`）**：默认 `CN`，**不把域外路径强加给普通国内稿件**；确需比较法时写明启用哪些法域（`TW`/`DE`/`JP`/`US`）及理由。启用域外时，该稿件的文献配比参考值为总 15–20、大陆核心 10–14、德日美 3–5（台湾按需单列），**仅供参考、不作放行条件**。

## P1 知网检索（精确白名单与分类法源）

> 登录排障、多实例锁与免 MCP 网页导出详规见 `references/cnki-and-pdf-guide.md`；域外来源分工与访问红线见 `references/comparative-sources-guide.md`。

1. **只读探路**：串行调一次 `cnki-mcp` 的 `get-info-by-detail`（已知法学论文主标题），返回含摘要即直接检索（不再调 `login`）；报需登录时仅调一次 `login`；连续两次超时**先跑只读 `scripts/cnki_preflight.py` 诊断并汇报，不自动执行 `--fix`**（征得确认后再清）。若使用 `cnki-search-dl-mcp` 的 `check-journal-index`，非精确匹配返回候选清单绝不猜第一条，且收录标签须保留年份口径。
2. **第一轮检索**：算滚动五年窗口，调 `advanced-search`——**检索词必传 `subject`（禁用 `keywords`，多概念勿在单字段内用空格拼接，分传 `subject`＋`abstract` 或用 `easy-search` 补捞）**，`year_from`/`year_to` 同传，`source_types=["CSSCI", "北大核心"]`，`sort_by="相关度"`，`limit=50`。**国内主线条件一律不变**。
3. **脚本确定性白名单过滤（禁心算包含匹配）**：将 `cnki-mcp` JSON 或网页导出的 RefWorks/GB-T 7714 `.txt`、`.csv` 传入：
   ```powershell
   python "<技能目录>/scripts/journal_filter.py" --input raw_or_export.txt --output kept.json --markdown candidates_table.md
   ```
   - **检索与获取解耦**：先按相关性与来源质量筛齐候选（**含闭源顶刊**），再补全文；**严禁因顶刊闭源而用名单外低质量开放文章静默替代**。
   - **域外候选**（仅在 P0 启用时）：`--region TW|DE|JP|US|ALL`，读取 `references/foreign-journal-whitelist.json` 对应法域目录；`--region ALL` 逐法域独立匹配、多命中即报歧义，**绝不跨法域猜刊**。台湾刊名自动剥离「国立/國立/中央」并规范为《中国法学》体例刊名，原始刊名另存。
4. **逐级放宽（仅命中 < 8 篇时）**：第二轮去 `source_types` 捞 CLSCI 独有集刊仍过白名单；第三轮仍 < 8 篇加 `--allow-non-whitelist`（仍禁学位/报纸/会议）；可按需对顶刊逐刊补检。
5. **规范与案例分类检索登记**：① **法律及行政法规、司法解释**经**元典／北大法宝**按争议/行为发生时点适用版本核对，记录**效力状态、版本日期与过渡条款**；② **指导性案例**与**人民法院案例库入库参考案例**以**北大法宝／元典**收录案号/编号为准并注明来源库；③ **其他裁判文书**记审级与案号；④ **域外法源**（启用时）单列登记，注明法域、法源版本/效力时点与定位类型。
6. 写入 `plan/literature-search.md`（检索日志＋候选表含来源类别、法域、文献类型、同行评审状态与效力状态），**停下等用户筛选确认**；启用域外时另跑 `journal_filter.py --budget-check` 出配比体检。

## P2 全文下载与任务子目录隔离

1. 建专属目录 `%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<主题短名>\`（续作沿用旧目录），绝对路径写入 `plan/sources.md` 顶部并登记 D 编号台账。
2. **P1→P2 释放锁四步**（详规见 `references/cnki-and-pdf-guide.md`）：① 拿全 URL 写入 `plan/sources.md` → ② 调 `cnki-mcp` 的 **`logout`** 释放档案锁（独立 `cnki-search-dl-mcp` 用独立目录 `~/.cnki-search-dl-mcp` 或 `CNKI_CDP_URL` 免手动） → ③ 批量下载（优先 `python "<技能目录>/scripts/cnki_downloader/download.py" --file urls.txt --out "<任务子目录>" --delay 4`，默认单批 500／单日 3000 硬上限与全局限速、默认不自动弹窗，遇首个 `captcha_blocked`/`rate_limited`/`auth_required` 立即停整批写 `failed_urls.txt`，`permission_denied`/`no_download_button` 单独分类；单篇补漏用 `cnki-dl`） → ④ 需补检再 `login`。
3. 重命名落地 PDF（或归档外部补给 PDF），核对首页刊眉补全真实路径与起止印刷页码回填 `plan/sources.md`。
4. **域外全文（仅在 P0 启用时）走 `scripts/foreign_fetch.py`**（详规见 `references/comparative-sources-guide.md`）：① `source` 单件法源查询（日本 e-Gov、德国 Gesetze im Internet、美国 GovInfo USC／eCFR／CourtListener、台湾官方页）；② `fetch` 开放 PDF 硬验收（非 `%PDF-` 或 HTML 假 PDF 拒收，其余转人工/OCR 待核）；③ `import --import-dir` 本地合法文件 SHA-256 去重入账；④ `openalex --work-id` 按需缓存 PDF（需 `OPENALEX_API_KEY`，默认单任务上限 10 份；大陆中文仍走知网）。未知合法域名可用 `--allow-domain <host>` 放行或走 `import`；域外 PDF 按法域分存 `JP/`、`DE/`、`TW/`、`US/` 子目录，台账统一用 `ledger.py check|stats|normalize|upsert|remove` 维护。
5. **台湾通道（默认组件，客户端无关注册）**：`taiwan-law` 为第三方公共远程 MCP（`https://legaltech.org.tw/mcp`，免密钥免登录），`setup_env.py --install` 默认注册并启用（`--no-taiwan` 可跳过，`setup_cnki_mcp.py --register-taiwan` 可单补，11 类客户端适配与 JSONC/TOML 保护见 `comparative-sources-guide.md`）。取数后经 `foreign_fetch.py source --region TW --from-mcp <结果.json> --ledger plan/sources.md` 按 `TW-` 前缀入账，引用官方原文前先用 `verify_taiwan_citations` 核引文；未启用时降级为直连或人工导入。

## P3 PDF → Markdown

- 仅从 `plan/sources.md` 登记的任务目录读取（`.doc` 先转 `.docx`），运行 `python "<技能目录>/scripts/mdconvert.py" "<任务目录>" -o reading`（UTF-8 落盘，保留表格数字），回填 `plan/sources.md`。

## P3.5 页码锚点（页下注硬前提，不可跳过）

```powershell
python "<技能目录>/scripts/pdfpages.py" "reading/paged/D01_短题名.md" "<PDF绝对路径>" --start <起始印刷页> --expect <预期总页数>
```

- 页数不符默认非零告警，须回查首末页后再决定是否加 `--allow-mismatch` 并在 `plan/sources.md` 注明；遇倒序页码（如《法学研究》）可传 `--auto-start` 自动求解。**后续精读与引注一律以 `reading/paged/` 为唯一主源**。
- **定位类型**：`--locator-mode print`（默认，印刷页）｜`rn`（德文边码）｜`para`（段号）｜`manuscript`（稿本：文件头写入 `MANUSCRIPT_ONLY_DO_NOT_CITE_AS_VOR_PAGE` 警示，**只可标注稿本自身定位，严禁冒充终刊印刷页**）。官方 HTML 法条/裁判可直接用条、款、段、边码定位，**无须为过检转 PDF**。

## P4 单篇精读（`paper-reading` 法学适配）

- 复制 `assets/reading-card-template.md` 落盘为 `reading/cards/_模板与说明.md`（0–9 十节含法源元数据与**域外专用节**）。法学映射：Q5 → **法条/判例/比较法/学说支撑有效性**；Q9 → **论证薄弱点扫描**（区分作者自认与精读者归纳）。
- **`read_coverage` 必填**：`全篇通读`／`仅关键说理段（列明边码或页码区间）`／`仅元数据`；**P7 写作不得越界**——标关键段者不得概括未核段落、不得写成全篇立场；标仅元数据者不得承担论证（`ledger.py check` 判不可引）。
- **域外裁判须填第 9 节**：边码—命题对照表 ＋ 三条引用限度（自身规范语境／仅借思考方式／不得称「该国法已有立场」）。
- 文献 ≥10 篇时分批并行子代理（每篇一卡），脚本回检 `reading/paged/` 达 **0 失配** 后落盘 `reading/cards/D编号_精读卡.md`。

## P5 多文档综合（`multi-document-summarization`）

- 产出 `synthesis/综合摘要.md`（文档清单 → 共识表 → 冲突表［只标不判］→ 跨文档洞见 → 研究缺口）。卡片多时按 3–4 张分组压缩至 `synthesis/evidence-rows-G*.md`，可用 `scripts/carddigest.py` 抽检齐备性。

## P6 证据映射（门控 2）

- 复制 `assets/evidence-map-template.md` 提炼 `plan/evidence-map.md`，按章组织：`状态 | 来源类别 | Source ID | 标准引注句柄 | 效力状态/版本日期/来源库 | version_type | locator_type | retrieval_status | 页码或定位 | 核心发现或规范基准 | 支撑本文的具体命题 | 拟落位与注号槽`。
- **来源类别（大陆六选一）**：`法律及行政法规`、`司法解释`、`指导性案例`、`入库参考案例`、`其他裁判文书`、`学术文献`。**域外专用类别**（仅限域外来源，不与大陆六类混记）：`宪法解释`（台湾释字/宪判字等，不得归为大陆「司法解释」）、`法令`、`裁判书`、`官方页面`。
- **三态标注**：`【有据】`（可加注）、`【推演】`（**严禁伪造出处加注**）、`【争议】`（并列回应）。核心论点 ≥1 条强支撑，空白 ≥2 条文献印证；末尾附引用池、关键法条待对照 `flk.npc.gov.cn` 清单与措辞禁令。**无此表严禁进 P7。**
- **三道检查分开记**：`version_type`（`VoR`/`AM`/`WP`/`unknown`，无此概念写「非适用」）、`locator_type`（`print_page`/`rn`/`para`/`star_page`/`clause`/`unverified`）、`retrieval_status`（五态）。稿本可精读并标注稿本自身定位，**不得冒充终刊印刷页**。
- **域外条目另须标 `read_coverage`**；未取全文或仅元数据者不得进拟入选清单、不得担论证（`ledger.py check` 机检）。
- **域外法源单列一节**，编号加 `TW-`/`JP-`/`DE-`/`US-`，仅作比较法参考，**不得作为中国法的直接裁判依据**；旧项目未启用域外时**无需补填**新字段。

## P7 写作（三条线 ＋ 七条通用硬约束）

> 正文直接使用中文全角标点，不在正文乱加 `**…**`；**正文每处脚注须唯一递增 `[^n]`，同一文献再引须另起新号且全篇 ≤ 3 次**。冲突一律按 `references/conflict-resolutions.md` 裁决。

### 七条通用写作硬约束（线 A / B / C 均强制）

1. **反防御与证据完整**（`anti-defensive-writing`）：删示弱免责与叠床对冲词，围绕核心贡献展开；实质适用边界与反对学说/不利判例须保留并正面回应；绝不虚构事实、法条、案号或引文。
2. **结论铁律**：结语/结论用 **1～2 个连贯自然段** 收拢核心命题，**严禁分点罗列**，**严禁与摘要（≥14 字）或正文（≥20 字）连续雷同**。
3. **首尾结构**（`law-paper-opening-ending`）：引言按**五步漏斗**（背景 → 现状 → 文献批评 → 「然而」真问题 → 「本文拟」宣言与框架，800～2000 字）；结语三段回收锚点、不引新材、不设小标题。
4. **人称与客套约束**（覆盖谦辞要求）：观点宣告式第一人称（本文认为/笔者认为）正文 **≤ 3 处**；纯客套语（敬请批评指正/不揣浅陋）**零容忍**；自限句至多一句且指向具体切面。
5. **摘要与关键词铁律**（唯一听 `law-abstract-writing`）：四步公式（难题 → 方法 → 思路 → 结论建议）；**零自我指称禁语**（禁出现「本文／作者／笔者／文章／本研究／本论文／文中／研究表明」），不加注；期刊 **300～400 字**（学位 `--thesis` **300～500 字**）；关键词 **3～5 个**中文分号「`；`」分隔且均须在摘要中出现。
6. **六类法律来源、效力位阶与目的役使**（严禁将指导性案例混入司法解释）：
   - **法律及行政法规**：宪法统领，按《立法法》位阶适用，具普遍拘束力；政策文件仅作目的性支持，与实定法分层。
   - **司法解释**：两高法定职权发布，具普遍司法适用效力，不抵触上位法。
   - **指导性案例**：两高发布，独立于司法解释；非正式法源，属**“裁判理由参照”**（不得单独作裁判依据）。
   - **人民法院案例库入库参考案例**：最高法审核入库，审理类似案件须检索参考，与指导性案例并列区分。
   - **其他裁判文书**：仅具个案说理参考或实证样本价值，须交代审级与事实限度。
   - **学术文献**：学说论理与对话支撑，不替代规范依据。所有法条与案例须直服后文命题（目的役使），杜绝机械罗列。
7. **段首定理与实质标题**：段首亮本段核心论断；章节标题蕴含实质法理判断与学术对仗，杜绝空洞标签。

### 三条写作业务线

- **线 A（文献综述）**：`literature-review` 四段式 ＋ `writing-law` 法学文体。
- **线 B（规范法学论文）**：`paper-orchestration` 总控，`plan/` 三件套与各章任务包齐备后分章起草（`writing-law` 教义学/案例/比较法结构）；校对润色统一留到 **P9.4**。
- **线 C（法学实证论文）**：`legal-empirical-research-agent` 权威约束：① 规范→因果/组态重构 → ② 理论与本土司法契合检查 → ③ 框架可编码三自检 → ④ 数据硬约束（文书上网率**选择偏差声明**、**「文本未提及 ≠ 客观不存在」**归缺失值不记 0、代理变量误差披露、双人编码 **Cohen's kappa ≥ 0.7**）→ ⑤ DID/回归/SEM/fsQCA/扎根前提核查 → ⑥ 至少一种**稳健性检验**如实报告（表格参照 `statistical-analysis`）。

## P8 引注规范化（《中国法学》体例 ＋ `citecheck.py`）

- **默认体例为《中国法学》**（细则见 `references/zhongguofaxue-citation-guide.md`，覆盖中文及英、德、日、法五语种）；**用户提供目标期刊体例时以该刊为准**（`--style`），本文件规则不得强加给其他刊物。
- 投稿默认**中外文统一不采用略写**：中文「前注X／同上注」为刊方明文；英文 `Id.`/`supra note`、法文 `Ibid.`/`op. cit.`、德文 `(Fn. X)` 属**本项目面向投稿的保守默认**，可显式传 `--allow-abbrev` 放宽。
- 定稿前跑通 `python "<技能目录>/scripts/citecheck.py" <定稿.md>`：A–H 硬拦、I 项人工确认，另加 **J**（台湾文献禁「国立/國立/中央」）、**K**（英文页码一律 `p.`，禁 `pp.`）、**L**（英文文章名斜体不加引号）、**M**（中外文混排时句末句号随末条语种）。
- 台湾期刊「卷期＋公元年」格式（如 `第47卷第4期（2018年）`）**按期刊处理**，不误判为集刊；刊名显示按有依据别名规范化，**原题名、机构元数据与引文不动**。
- **标点保护底线**：`fixquotes.py` 只转换中文语境半角引号，**不改**西文撇号（`Harper's`、`L'État`）、西文引号、`«»`、日文 `「」『』`，不对整条脚注盲切盲搜。

## P9 产出原生页下注 Word

> 排版细节与 PDF 渲染见 `references/word-and-rendering-guide.md`。

1. 跑 `fixquotes.py <定稿.md>` 清半角直引号，再运行 `python "<技能目录>/scripts/md2docx.py" "<定稿.md>" "output/<论文名>.docx"` 注入 OOXML 真页下注四要件与三线表/块引用。
2. 立即运行 `docxcheck.py "output/<论文名>.docx"` 初验通过。

## P9.4 自动语言校对、双稿内容保真与静默交付（门控 5）

> 完整规程见 `references/polish-and-fidelity-guide.md`。本阶段**只做内容保真与语言校对，不加针对检测器的规则**；默认自动润色、自动核对、自动修复或回退，**正常只交付最终一份 Word，不逐条确认、不附差异表**。

1. **保留原稿，另存润色稿**：P9 原稿只读不动，润色另存为 `output/<论文名>_润色版.md`（输出不得以相对路径或链接指向原稿；特定当事人可在原稿用 `<!-- parties: ... -->` 标记）。仅校对工程黑话、硬禁用词、模糊归因、英文被动/双破折号与病句标点，**不为改而改，不为过检删内容**。
2. **双稿脚本核对 ＋ 独立语义复核（二者缺一不可）**：
   - 先跑 `python "<技能目录>/scripts/fidelitycheck.py" "<原稿.md>" "<润色稿.md>" --report "output/<论文名>_校对记录.md"`，核对法条/案号/引文/脚注位置/金额/日期/数字/当事人/模态锚点，并取得原稿与改稿的 SHA-256。
   - **脚本通过不能代替语义复核**：单独做一次语义复核（推荐独立复核子代理直接同时读原稿与改稿），逐段核查**义务强度、适用条件、例外、否定范围、主体与论证结论**，将结果与当前双稿 SHA-256 写入 `output/<论文名>_语义复核.json`（JSON 格式见指南）。
3. **自动修复、局部回退与重查**：发现问题自行修复（最多 2 轮）；**拿不准是否等义、无法对齐或重试仍不过的句/段（必要时整节），跑 `fidelitycheck.py --auto-rollback`（可加 `--rollback-blocks`）恢复原文**，然后重跑脚本核对与独立语义复核（刷新复核 JSON 哈希），再跑 `stripbold.py` 与 `fixquotes.py`。
4. **静默交付与例外红线**：原稿、润色稿、语义复核与绑定清单留存 `output/`，正常仅交付最终 `.docx`（回退超 50% 仅附一句极简说明）；**仅自动修复或回退仍无法解决的阻塞才简短告知用户**（如关键引文无出处、Word 导出失败），**不编出处，不称未核实稿为定稿**。

## P9.5 正式交付放行门控与渲染质检（门控 4）

**正式交付必须绑定原稿、最终 Markdown、独立语义复核记录与全新导出的 Word；若复核后再改正文，必须重新语义复核、重新导出、重新验收；验完后 Word 被替换也不得交付**：

1. **全新原子导出＋四方 SHA-256 绑定放行（必跑，退出码须为 0）**：
   ```powershell
   python "<技能目录>/scripts/gatecheck.py" "<复核稿.md>" "<最终.docx>" --original "<原稿.md>" --review "<语义复核.json>" --min-chars 2000
   ```
   （长篇上调 `--min-chars` 如 `8000`；学位加 `--thesis`；有期刊体例传 `--style`。缺 `--original`、原稿不可读、复核记录缺失/过期/不匹配、或输出指向原稿一律拒放；先过 5 道 Markdown 门控再全新导出到临时 `.docx` 并跑 `docxcheck --source-md` 核对正文/表格/脚注/引用位置，全过后才原子替换目标 Word 并写四方 SHA-256 绑定清单 `<最终.docx>.manifest.json`，失败绝不动原稿与上次合格 Word。）
2. **交付前防替换复验＋PDF 渲染看图**：按 `references/word-and-rendering-guide.md` 转 PDF 逐页看图确认脚注落于页底、标题纯黑、三线表正常；正式交稿前跑 `python "<技能目录>/scripts/gatecheck.py" --verify-delivery "<最终.docx>.manifest.json"` 确认四方校验值零篡改。
3. **结构级人工质检（四问回头看 ＋ 投稿前五查）**：
   - **四问回头看**：① 问题聚焦度；② 结构必要性；③ 论据充分性（规范涵摄说理非番号堆砌）；④ 回应完整性（痛点—成因—对策闭环）。
   - **投稿前五查**：① **法条适用时点审计**（按争议/行为发生时点适用版本＋过渡条款核对；日常经元典/北大法宝记效力状态与版本日期；**直接决定结论的关键条文提醒人工对照国家法律法规数据库 `flk.npc.gov.cn` 原文**）；② **案例引注认证**（指导性案例［注明“裁判理由参照”］与入库参考案例案号以北大法宝/元典为准并注明来源库；其他裁判文书交叉核实）；③ **语境限定检查**；④ **二手引证核查**；⑤ **研究者终审放行**。

---

## 冲突裁决（摘要速览）

完整 15 条冲突裁决与外部配套技能缺失降级矩阵见 `references/conflict-resolutions.md`。核心优先级：**目标刊物体例 > 《中国法学》默认体例 > `csl-citation` 第二版 > `writing-law`**；摘要唯一听 `law-abstract-writing`；结论唯一听 P7 结论铁律；P9.4 中**内容保真绝对高于措辞美化，存疑自动回退，正常仅交付最终 Word**；「滚动近五年＋大陆白名单」**只约束大陆主线**，域外法源**仅作比较法参考、不得作为中国法裁判依据**。

## 技能自检（新电脑装完先跑一遍）

1. **一键全套安装（核心依赖＋知网 MCP＋自检）**：`python "<技能目录>/scripts/setup_env.py" --install`（单独开通知网 MCP 跑 `setup_cnki_mcp.py --install --register-mcp`，首次机构登录跑 `--login`）。
2. **离线自检**：`python "<技能目录>/tests/skilltest.py"`（**通过标准：FAIL 数为 0**；含五语种引注、法域隔离、假 PDF 拦截、稿本冒充终刊页等新增用例）。

## 自带组件速查

- **核心脚本（18 个 + 共享 `_md_utils.py` + `cnki_downloader/`）**：`setup_env`、`setup_cnki_mcp`、`topic_redteam`、`journal_filter`、`foreign_fetch`、`ledger`、`cnki_preflight`、`mdconvert`、`pdfpages`、`carddigest`、`citecheck`、`md2docx`、`fidelitycheck`、`stripbold`、`fixquotes`、`docxcheck`、`papercheck`、`gatecheck`。
- **按需参考（`references/`，9 份）**：`topic-redteam-guide.md`、`journal-whitelist.json`、`foreign-journal-whitelist.json`、`cnki-and-pdf-guide.md`、`comparative-sources-guide.md`、`zhongguofaxue-citation-guide.md`、`polish-and-fidelity-guide.md`、`word-and-rendering-guide.md`、`conflict-resolutions.md`。
- **标准模板（`assets/`，4 份）**：`topic-redteam-template.md`、`reading-card-template.md`、`evidence-map-template.md`、`handover-template.md`。
