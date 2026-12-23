---
name: law-lit-workflow
description: 法学文献与论文端到端工作流：一键安装与知网 MCP（cnki-mcp + cnki-dl）免 uv 自动开通 → P0 选题四问与法学红队批判 → 知网精确白名单检索 → 多桌面浏览器 PDF 下载 → 印刷页码精读 → 证据映射 → 综述/规范/实证写作 → 法学引注核查 → P9.4 自动校对、双稿内容保真与自动回退 → 原生页下注 Word 静默交付。Use when 用户说"按工作流检索论文""跑文献工作流""写法学文献综述""写法学论文""写实证法学论文"或给出法学研究主题要求执行检索到成稿全流程。Do NOT use for 日常法律咨询、劳动维权、合同审查、诉讼/仲裁文书起草或单条法条速查。
---

# 法学文献与论文端到端工作流（law-lit-workflow）

流水线 + 硬门控叠加编排。主线：**P0 选题确认 → P1 知网检索 → P2 全文下载 → P3 转 MD → P3.5 页码锚点 → P4 单篇精读 → P5 综合归纳 → P6 证据映射 → P7 三线写作 → P8 引注规范化 → P9 原生页下注 Word → P9.4 去 AI 味＋版式清理 → P9.5 机械与渲染校验**。

## Important：五大硬参数与硬门控（不可跳过）

- **滚动近五年**：`year_from = 当前系统年份 - 5`，`year_to = 当前系统年份`（可运行 `python "<技能目录>/scripts/journal_filter.py" --years` 获取），**严禁写死年份，且两个参数必须同时传入**。
- **白名单放宽阈值**：白名单内命中 **< 8 篇** 时方可按 P1 规则逐级放宽；**永不收录**硕博学位论文、报纸文章、会议论文。
- **门控 1（P0 起点＋红队门控）**：未完成「选题四问正向立论」（四项全过）＋「法学红队纠错批判」（`scripts/topic_redteam.py --check plan/topic-redteam.md` 返回 0，全部致命项已处置且由**研究者本人终裁确认**），**不得进入检索或起草任何正文**。
- **门控 2（P6 证据门控）**：`plan/evidence-map.md` 不存在，**不得开始 P7 综述或论文正文写作**。
- **门控 3（P7 论文任务包门控）**：整篇论文线（线 B/C）的 `plan/` 三件套（`project-overview.md` / `outline.md` / `progress.md`）及各章任务包未落盘前，**不得起草章节**。
- **门控 4（P9.5 交付门控）**：`papercheck.py`、`citecheck.py`、`docxcheck.py`、**PDF 渲染看图**及结构五查未全部通过前，**不得向用户交付最终成稿**。
- **门控 5（P9.4 保真另存与静默交付门控）**：语言校对与润色**必须保留原稿并另存新稿**，经 `fidelitycheck.py` 双稿比对＋上下文语义复核自动修复/回退通过后再导出最终 Word；**正常仅交付最终一份 Word 论文（不逐条确认、不附差异表）**，仅在自动修复或回退仍无法解决的交付阻塞时告知用户。

## 阶段总览与目录契约

| 阶段 | 执行者 / 核心脚本 | 阶段产出物 |
|---|---|---|
| **P0 选题与红队** | `brainstorming-research` ＋ 四问立论 ＋ `scripts/topic_redteam.py`（R1–R6 红队批判） | `plan/project-overview.md`、`plan/topic-redteam.md`、`plan/outline.md`、`plan/progress.md` |
| **P1 检索** | `cnki-mcp` ＋ `scripts/journal_filter.py`（精确白名单） | `plan/literature-search.md`（含可复现检索日志＋候选表，停下等用户确认） |
| **P2 下载与全文** | `cnki-mcp` `logout` → `cnki-dl` / `scripts/cnki_downloader/download.py` | `%USERPROFILE%\Downloads\知网文献\<日期_主题>\*.pdf`；`plan/sources.md` |
| **P3 转 Markdown** | `scripts/mdconvert.py` | `reading/D编号_短题名.md`（仅供连贯文字交叉校对） |
| **P3.5 页码锚点** | `scripts/pdfpages.py`（**页下注硬前提**） | **`reading/paged/D编号_*.md`（后续精读与引注唯一主源）** |
| **P4 单篇精读** | `paper-reading`（法学 9 维适配，≥10 篇分批并行子代理） | `reading/cards/D编号_精读卡.md` |
| **P5 综合归纳** | `multi-document-summarization`（规模化分组压缩） | `synthesis/综合摘要.md`、`synthesis/evidence-rows-G*.md` |
| **P6 证据映射** | `literature-review`（三态标注硬门控） | `plan/evidence-map.md` |
| **P7 写作（三线）** | 线 A 综述 / 线 B 规范论文 / 线 C 实证论文 ＋ 七条通用约束 | 综述或论文 `.md` 初稿 |
| **P8 引注规范化** | `csl-citation` ＋ `scripts/citecheck.py` | 引注定稿 `.md` |
| **P9 产出 Word** | `docx-official` 版式惯例 ＋ `scripts/md2docx.py`（真页下注） | `output/×××.docx` |
| **P9.4 校对与双稿保真** | 自动润色＋`scripts/fidelitycheck.py`（双稿核对/回退）＋上下文语义复核 | 另存润色稿、静默校对记录与复核后最终 Word |
| **P9.5 交付校验** | `papercheck.py` / `citecheck.py` / `docxcheck.py` ＋ **渲染看图** ＋ 结构五查 | 全部校验通过记录 |

- **工作目录结构**：在当前项目工作目录下建立 `plan/`、`reading/`、`reading/paged/`、`reading/cards/`、`synthesis/`、`output/`。**严禁将 PDF 复制进项目目录**。
- **跨会话断点续作**：中断前直接复制 `assets/handover-template.md` 填全 `plan/HANDOVER.md`（进度、已拍板决策、各产物路径及**本次任务 PDF 子文件夹绝对路径**）；续作首动作先读它并沿用原 PDF 子文件夹。
- **跨宿主与新电脑一键开通（推荐 Python ≥ 3.11）**：首次运行 `python "<技能目录>/scripts/setup_env.py" --install`，自动装齐核心依赖并调用 `scripts/setup_cnki_mcp.py` 免 `uv` 安装 `cnki-mcp`＋`cnki-dl`、自动打补丁、初始化档案并写入客户端 MCP 配置；重启后跑一次 `setup_cnki_mcp.py --login` 完成机构登录即永久直用。离线或 Python 3.10 环境不阻塞，自动走网页导出 TXT/CSV → `journal_filter.py` 降级通路。

---

## P0 选题确认与四问门控

1. 加载 `brainstorming-research`（对话式澄清，一次聚焦一个核心分歧）与 `humanities-thesis` 阶段零，明确文章类型（**期刊论文 / 学位论文 / 文献综述 / 实证论文**）、目标字数、投稿期刊是否有专属引注体例。
2. **选题四问硬门槛**（写入 `plan/project-overview.md`，四项全过方可进入 P1）：
   - **真实存在吗**：该规范冲突、司法同案不同判或制度失灵是否有明确法条、裁判文书或统计支撑（拒绝伪问题）；
   - **尚未解决吗**：既有核心文献是否确实未给出令人信服的解释方案（拒绝低水平重复）；
   - **有研究价值吗**：解决该问题能否产生明确的教义学增量、解释论规则或制度改进意义；
   - **现在能完成吗**：所需文献、裁判样本或实证数据在当前工具链与篇幅内是否可获取、可验证。
3. **法学红队纠错批判（P0 第二步，不与四问重复打卡）**：按 `references/topic-redteam-guide.md` 扮演匿名顶刊审稿人，围绕 **R1–R6 六大法学专属致命盲区**（法条时效与过渡条款／法源位阶错认／伪教义学政策倡议／最强反对说与相反判例／概念与比较法排异／实证选择偏差）运行：
   ```powershell
   python "<技能目录>/scripts/topic_redteam.py" --init plan/topic-redteam.md --title "<题目>" --type "<规范论文|实证论文|文献综述>"
   ```
   填写 ≥3 条有具体法条/学说/判例依据的攻击与应对方案，**必须交由研究者本人拍板填写「研究者终裁」（AI 严禁代填）**，随后跑通 `python "<技能目录>/scripts/topic_redteam.py" --check plan/topic-redteam.md`（未处置 `致命` 项或空壳占位直接阻断）。
4. 产出 `plan/project-overview.md`、`plan/topic-redteam.md`、`plan/outline.md`、`plan/progress.md`，**门控 1 通过后**进入 P1。

## P1 知网检索（精确白名单与可复现日志）

> 详细登录排障与多实例锁清理规则见 `references/cnki-and-pdf-guide.md`。**免 MCP 降级通路（新电脑未装 `cnki-mcp` 时自动启用）**：跳过步骤 1–2，由用户在浏览器检索知网（近五年、勾选核心期刊）→ 点击「导出参考文献（RefWorks/TXT 或 CSV）」→ 将导出文件直接传入步骤 3 的 `journal_filter.py` 即可无缝接续！

1. **只读探路**：先调一次 `cnki-mcp` 的 `get-info-by-detail`（已知法学论文主标题）。返回含摘要记录即直接开始检索（**全程不再调 `login`**）；仅当报 `please call login...` 时调一次 `login` 等 30 秒再探；若连续两次超时，运行 `python "<技能目录>/scripts/cnki_preflight.py" --fix` 清理多实例锁冲突。每次只串行发一个 `cnki-mcp` 调用。
2. **第一轮检索（核心来源）**：先算滚动五年窗口（`year_from = 当前年 - 5`, `year_to = 当前年`），调 `advanced-search`：**检索词必须传 `subject`（主题字段），严禁用 `keywords`**；`year_from` 与 `year_to` 同时传；`source_types=["CSSCI", "北大核心"]`，`sort_by="相关度"`，`limit=50`。
3. **脚本确定性白名单过滤（严禁大模型心算「包含匹配」）**：
   将检索结果（`cnki-mcp` 导出的 JSON，或知网网页导出的 RefWorks/GB/T 7714 `.txt`、`.csv`/`.tsv`）调用本技能自带过滤脚本比对 `references/journal-whitelist.json`（73 刊三体系完整库，自动映射《法律科学(西北政法大学学报)》等副名并剔除硕博/报纸/会议）：
   ```powershell
   python "<技能目录>/scripts/journal_filter.py" --input raw_or_cnki_export.txt --output kept.json --markdown candidates_table.md
   ```
4. **逐级放宽（仅当白名单命中 < 8 篇时）**：
   - **第二轮**：同检索词与年份，**去掉 `source_types`**（捞取 CLSCI 独有集刊/来源），仍跑 `journal_filter.py` 过白名单；
   - **第三轮（仍 < 8 篇）**：加 `--allow-non-whitelist` 放开白名单检索其他法学期刊，仍严格排除学位论文/报纸/会议；
   - **可选定向加密度**：对《中国法学》《法学研究》《中外法学》《东方法学》《政法论丛》等顶刊逐刊定向检索补漏。
5. **法律来源分类检索与登记**：除知网学术文献外，规范与案例来源须分类检索登记——①**法律及行政法规、司法解释**日常经**元典／北大法宝**检索，按争议或行为发生时点适用版本核对并记录数据库标注的**效力状态与版本日期（修正/施行日期）**及过渡条款；②**指导性案例**与**人民法院案例库入库参考案例**的案号/编号以**北大法宝／元典**收录信息为准并注明来源库；③**其他裁判文书**记审级与案号。
6. **落盘可复现检索日志与候选表**：写入 `plan/literature-search.md`，头部含检索日志（研究问题 / 布尔检索串 / 数据库 / 执行日期 / 纳排标准 / 种子文献），下方附候选表（`# | 来源类别 | 题名/案号/法条 | 作者/发布机关 | 期刊/来源库 | 年份/版本日期 | 体系/效力状态 | 链接 | 入选/排除`）。
7. **停下请用户筛选确认**。

## P2 全文下载与任务子目录隔离

1. **创建本次任务专属 PDF 目录**：用户确认入选清单后，立即建立 `%USERPROFILE%\Downloads\知网文献\<YYYY-MM-DD>_<研究主题短名>\`（续作除外），将该目录绝对路径写入 `plan/sources.md` 顶部，并登记每篇入选文献（`D编号 | 题录 | 刊名年期 | 起止页码 | 知网链接 | 体系 | PDF绝对路径 | MD路径`）。
2. **严格执行 P1→P2 释放档案四步协议**（防 `Cookies` / `lockfile` 独占锁冲突）：
   ① 确认本轮所需摘要页 URL 已全部记入 `plan/sources.md` → ② 调用 `cnki-mcp` 的 **`logout`** 释放浏览器档案 → ③ 批量下载 PDF 到本次任务子文件夹（大批量优先用命令行 `python "<技能目录>/scripts/cnki_downloader/download.py" --file urls.txt --out "<本次任务子文件夹>" --delay 4 --open-in-desktop`，**不锁死 Playwright 内置浏览器**，遇风控自动切换桌面 Edge/Chrome 或转交桌面现有浏览器接管；单篇补漏可用 `cnki-dl` 的 `download_papers`） → ④ 若需补检再 `login`。
3. **核验与补缺**：将下载落地（或用户补给归入该目录）的 PDF 规范重命名后，把真实绝对路径与起止印刷页码（缺页码时直接核对 PDF 首页刊眉/版记）回填至 `plan/sources.md`。

## P3 PDF → Markdown

- 输入路径一律取自 `plan/sources.md` 登记的本次任务 PDF 子文件夹（老 `.doc` 文件先转 `.docx`）。
- 运行 `python "<技能目录>/scripts/mdconvert.py" "<PDF文件或任务子目录>" -o reading`（强制 UTF-8 落盘，自动合并断行并仅剔除页首/页尾装饰页码，保留页中表格数字），将 `reading/D编号_*.md` 登记回 `plan/sources.md`。

## P3.5 页码锚点（页下注硬前提，不可跳过）

`mdconvert.py` 不保留印刷页分界，而法学页下注必须精确到具体印刷页。每篇文献必须运行：

```powershell
python "<技能目录>/scripts/pdfpages.py" "reading/paged/D01_短题名.md" "<PDF绝对路径>" --start <起始印刷页码> --expect <预期总页数>
```

- 若物理页数与 `--expect` 不符，脚本默认返回非零退出码告警——**必须回查 PDF 首末页**（区分整期附带的无关目录页与文章自身的英文摘要页），查明后方可加 `--allow-mismatch` 放行并在 `plan/sources.md` 注明。若遇《法学研究》《法制与社会发展》《当代法学》等期刊 PDF 页码倒序抽取（如 `85` 抽为 `５８`），可传 `--auto-start` 自动结合首末页正/倒序页码交叉求解起始印刷页。
- **后续 P4 精读、P6 证据映射、P7 写作引注一律以 `reading/paged/` 为唯一主源**（每页以 `<!-- ===== 印刷页 N ===== -->` 锚定）。

## P4 单篇精读（`paper-reading` 法学适配）

1. 直接复制 `assets/reading-card-template.md` 落盘为 `reading/cards/_模板与说明.md`（含 `## 0.` 至 `## 8.` 标准九节与来源类别/效力元数据字段），不必每次手写模板结构。
2. 法学维度映射：原 Q5（实验设计）映射为**法条/判例/比较法/学说支撑有效性**；原 Q9（表格扫描）映射为**循环论证/引注缺失/结论超范围等薄弱点扫描**（须区分作者自认局限与精读者归纳局限）。
3. 文献 ≥10 篇时分批并行派发子代理（每篇一卡，防主上下文膨胀），要求子代理用脚本在 `reading/paged/` 中校验「逐字摘录 + 页码」达到 **0 失配** 后落盘 `reading/cards/D编号_精读卡.md`。

## P5 多文档综合（`multi-document-summarization`）

- 产出 `synthesis/综合摘要.md`：文档清单（D 编号）→ 共识表 → 冲突表（客观并列分歧，只标不判）→ 跨文档法理洞见 → 既有研究缺口。
- 卡片较多时先分组（每组 3–4 张卡）压缩为 `主张 ｜ 页码:第N页 ｜ ≤25字可引原句`，写入 `synthesis/evidence-rows-G*.md`（可用 `scripts/carddigest.py` 抽查各卡章节齐备性，勿将全部原卡一次性塞入主上下文）。

## P6 证据映射（门控 2）

复制 `assets/evidence-map-template.md` 提炼 `plan/evidence-map.md`，按章节分节组织，字段为：`状态 | 来源类别 | Source ID | 标准引注句柄 | 效力状态/版本日期/来源库/页码 | 核心发现或规范基准 | 支撑本文的具体命题 | 拟落位与注号槽`。
- **来源类别（六选一）**：`法律及行政法规`、`司法解释`、`指导性案例`、`入库参考案例`、`其他裁判文书`、`学术文献`（法条须记适用时点版本与数据库效力状态；指导性案例与入库参考案例须记来源数据库北大法宝/元典）。
- **三态标注**：`【有据】`（有页码/版本/来源库，可加注）、`【推演】`（本文独立法理推演，**严禁伪造出处加注**）、`【争议】`（分歧并列回应）。
- 核心论点 ≥1 条强支撑，研究空白 ≥2 条文献印证；末尾附引用池、关键法条待对照 `flk.npc.gov.cn` 清单与措辞禁令。**无此表严禁进入 P7。**

## P7 写作（三条线 ＋ 七条通用硬约束）

> 写正文时**直接使用中文全角标点**（，。；：？！“”（）），不在正文乱加 `**…**` 加粗；**正文每处脚注标记必须使用唯一递增编号（严禁在正文复写同一 `[^n]`），同一文献再次引用须另起新号且全篇累计 ≤ 3 次**。多技能细则冲突时一律按 `references/conflict-resolutions.md` 裁决。

### 七条通用写作硬约束（线 A / B / C 均强制执行）

1. **反防御性写作与证据链完整**（加载 `anti-defensive-writing`，对照其 `## Core Rule`、`## Preserve Necessary Precision`、`## Detection Checklist`、`## Discouraged Patterns`、`## Final Pass`）：删去纯示弱免责与叠床架屋的对冲词，围绕核心贡献组织主线；实质适用边界与不利判例/反对学说必须保留并正面回应；绝不虚构事实、法条、案号或引文。
2. **结论写作铁律**：结语/结论章用 **1～2 个连贯自然段** 将全文收拢为一两个核心命题，**严禁分点罗列（列表或一、二、三）**，**严禁与摘要（≥14 字）或正文（≥20 字）出现连续字面雷同**（由 `papercheck.py` 强制拦截）。
3. **开头与结尾结构**（加载 `law-paper-opening-ending`）：论文引言按**五步漏斗**（背景切入 → 现状铺陈 → 文献批评三件套 → 「然而」点出真问题 → 「本文拟」宣言＋框架锚点，期刊 800～2000 字）成文；结语按**三段式**逐一回收开头锚点、不引新材料、不设小标题。
4. **人称与自限句约束**（覆盖 `law-paper-opening-ending` 的谦辞要求）：正文「本文认为／笔者认为」等观点宣告式第一人称 **≤ 3 处**（改用无人称法理判断，仅保留引言一次「本文拟……」路标句）；「敬请批评指正／不揣浅陋」等纯客套语**零容忍**；全文自限句最多一句且须指向具体切面（`papercheck.py` 机械计数）。
5. **摘要与关键词铁律**（加载 `law-abstract-writing` 为唯一权威）：
   - **四步公式**：提出规范/司法难题 → 交代研究方法 → 阐释核心分析思路 → 给出结论与完善建议（不写研究意义、文献综述与章节导读）；
   - **零自我指称禁语**：摘要中严禁出现「本文／作者／笔者／文章／本研究／本论文／文中／研究表明」，不加引注；
   - **篇幅与关键词**：期刊论文 **300～400 字**（学位论文 `--thesis` **300～500 字**）；关键词 **3～5 个**，中文分号「`；`」分隔，且每个关键词均须在摘要中出现（`papercheck.py` 全项硬拦截）。
6. **法律来源六分类、效力位阶与目的役使**（严禁将指导性案例混入司法解释）：
   - **法律及行政法规**：宪法统领，按《立法法》位阶（宪法 → 法律 → 行政法规/地方性法规 → 规章）适用，具普遍法律拘束力；政策文件仅作目的性支持，与实定法分层。
   - **司法解释**：两高依法定职权发布，具普遍司法适用效力，须限于解释法律具体应用问题且不抵触上位法。
   - **指导性案例**：两高发布，独立于司法解释；非正式法源，属**“裁判理由参照”**（审理类似案件应当参照，不得单独作为裁判依据）。
   - **人民法院案例库入库参考案例**：最高法审核入库，审理类似案件须检索参考，与指导性案例并列区分、不与司法解释混同。
   - **其他裁判文书**：一般生效裁判，仅具个案说理参考或实证样本价值，无普遍拘束力，引用须交代审级与事实限度。
   - **学术文献**：核心期刊论文与专著，属学说论理与通说/反对说对话支撑，不得替代规范依据。
   - **目的役使**：每处法条与案例引用须直接充当后文主张的规范或说理基准，严禁机械罗列。
7. **段首定理与实质标题**：每自然段首句开门见山亮明本段核心论断；各级章节标题须蕴含实质法理判断与学术对仗动向，杜绝「第一节 现状」「第二节 问题」式空洞标签。

### 三条写作业务线

- **线 A（文献综述）**：采用 `literature-review` 四段式（引言 → 按主题聚合的研究现状 → 批判性研究评述 → 研究空白与定位），结合 `writing-law` 法学文体（若已装 `humanities-thesis`，可辅跑其内置 `review.py` 六维检查）。
- **线 B（整篇规范法学论文）**：由 `paper-orchestration` 总控，`plan/` 三件套与各章任务包齐备后分章起草（选用 `writing-law` 的问题导向 / 规范教义学 / 案例研究 / 比较法结构）；去 AI 味统一留到 **P9.4** 执行。
- **线 C（法学实证/经验研究论文）**：加载 `legal-empirical-research-agent` 为权威约束层，依次完成：①规范问题向因果/组态问题重构 → ②跨学科理论与本土司法情境契合度检查 → ③分析框架独立可编码三自检 → ④数据操作化硬约束（必须写入文书上网率等**选择偏差声明**、严守**「文本未提及 ≠ 客观不存在」**归缺失值而非记 0、披露代理变量测量误差、文书人工编码报告双人背对背 **Cohen's kappa ≥ 0.7**）→ ⑤DID/回归/SEM/fsQCA/扎根方法前提核查 → ⑥至少一种**稳健性检验**如实报告；统计表格呈现参照 `statistical-analysis`。

## P8 引注规范化（`csl-citation` ＋ `citecheck.py`）

- 默认按《法学引注手册（第二版）》著录全套页下注（可调用 `csl-citation` 内置的 `generate_citation.py` 辅助生成标准条目）；**若用户提供了目标期刊引注体例，期刊体例最高优先**。
- 定稿前必须运行 `python "<技能目录>/scripts/citecheck.py" <正文.md>`（可传 `--style`、`--max-repeat`、`--allow-abbrev`）逐项通过 A–I 九项检查。

## P9 产出原生页下注 Word

> 排版细节、WPS/LibreOffice PDF 导出及特殊尾注制交叉引用附录，详见 `references/word-and-rendering-guide.md`。

1. 先跑 `python "<技能目录>/scripts/fixquotes.py" <定稿.md>` 确保无半角直引号残留。
2. 运行本技能自带转换器注入 OOXML 真页下注四要件并生成学术版式（含三线表与法条块引用）：
   ```powershell
   python "<技能目录>/scripts/md2docx.py" "<定稿.md>" "output/<论文名>.docx"
   ```
3. 立即运行 `python "<技能目录>/scripts/docxcheck.py" "output/<论文名>.docx"` 初验通过。

## P9.4 自动语言校对、双稿内容保真与静默交付（门控 5）

> 完整规程见 `references/polish-and-fidelity-guide.md`。本阶段**只做内容保真与语言校对，不加针对检测器的规则**；默认自动润色、自动核对、自动修复或回退，**正常只交付最终一份完整 Word，不要求用户逐条确认，也不在回复中附差异表**。

1. **保留原稿，另存润色稿**：P9 原稿只读不动，润色另存为 `output/<论文名>_润色版.md`（特定当事人可在原稿用 `<!-- parties: ... -->` 标记，转 Word 时忽略）。仅校对工程黑话、模糊归因、英文被动/双破折号与病句标点，**不为改而改，不为过检删内容**。
2. **双稿保真核对（不用单稿 `aicheck.py` 代替）**：
   - 机械核对：跑 `python "<技能目录>/scripts/fidelitycheck.py" "<原稿.md>" "<润色稿.md>" --report "output/<论文名>_校对记录.md"`，按对应段核对法条原文（`>`）与条号、案号、引文、脚注及所在句位置、金额与当事人绑定、日期、数字、已标记当事人及规范模态/例外/条件/否定锚点。
   - 上下文语义复核：AI 结合上下文逐段复查义务强度、适用条件、例外、否定范围与原结论是否漂移，**不以词频相同判定未变**。
3. **自动修复、回退与导出**：查出问题自行修复重查（最多 2 轮）；**拿不准是否等义、无法对齐或重试仍不过的句/段（必要时整节），运行 `fidelitycheck.py --auto-rollback`（可加 `--rollback-blocks`）恢复原文并复查**后继续余稿。终核通过后依次跑 `stripbold.py` → `fixquotes.py` → `md2docx.py` 导出 Word。
4. **静默交付与阻塞例外**：原稿、改稿与校对记录留存 `output/`，正常仅交付最终 `.docx`；**仅自动修复或回退仍无法解决的阻塞才告知用户**（如关键引文无出处、Word 导出失败），须写明缺口，**不编出处，不称未核实稿为定稿**。

## P9.5 交付前机械与渲染校验（门控 4）

**最终复核版必须逐项跑通以下五道机械/视觉校验 + 两道结构质检；若 P9.5 过程中再次修改了正文，交付前必须以原稿基线重跑 `fidelitycheck.py` 与语义复核并重新导出 Word，任一未过严禁交付**：

| 序号 | 校验项 | 执行命令 / 动作 | 硬性通过标准（退出码须为 0） |
|---|---|---|---|
| 1 | 成稿硬指标 | `python "<技能目录>/scripts/papercheck.py" "<成稿.md>" --min-chars 2000`（长篇按目标字数上调如 `--min-chars 8000`；学位论文加 `--thesis`） | 正文字数达标（默认拦截 <2000 字过短稿）；摘要 300～400 字（学位 ≤500）且零自我指称禁语；关键词 3～5 个且可溯源；结论无分点、无大段雷同；第一人称 ≤3、客套语 0；脚注编号连续闭环 |
| 2 | 引注体例 | `python "<技能目录>/scripts/citecheck.py" "<成稿.md>"` | **A–H 项硬拦截**：无违规略写、单篇重复 ≤3 次、非直引已标「参见」、直引注号紧接引号、页码用 `-`、汉字数字无多余空格、外籍作者标国籍、集刊出版信息齐全；**第 I 项（完全重复脚注）为人工确认项，不计入硬拦截退出码** |
| 3 | Word 四要件与加粗 | `python "<技能目录>/scripts/docxcheck.py" "<成稿.docx>"` | `footnotes.xml` 四要件与 ID 集合严丝合缝（**不允许 0 条目对 0 引用假通过**）；正文 0 违规加粗；标题纯黑无主题蓝；0 Markdown 字面符号残留 |
| 4 | 双稿保真与标点复核 | `fidelitycheck.py "<原稿.md>" "<成稿.md>"`、`stripbold.py --check`、`fixquotes.py --check` | 退出码均为 0（`aicheck.py` 仅作单稿语言风格辅助，不替代双稿核对） |
| 5 | **PDF 渲染看图** | 按 `references/word-and-rendering-guide.md` 转 PDF 并渲染逐页看图 | 目视确认脚注位于每页底部、标题纯黑、三线表与缩进正常、无乱码空段 |

### 结构级人工质检（四问回头看 ＋ 投稿前五查）

- **四问回头看**：①**问题聚焦度**（无脱离核心争点的泛泛立法史）；②**结构必要性**（删去任何一节均会导致立论不完整）；③**论据充分性**（法条与判例均有规范涵摄说理，非番号堆砌）；④**回应完整性**（「痛点—成因—对策」严密闭环）。
- **投稿前五查**：①**法条适用时点审计**（按争议或行为发生时点适用的法律版本核对，注意修订前后**过渡条款**；日常经**元典／北大法宝**核对并记录数据库标注的**效力状态与版本日期**；对**直接决定结论的关键条文**，提醒人工到**国家法律法规数据库 `flk.npc.gov.cn`** 对照一次原文）；②**案例引注认证**（**指导性案例**［注明“裁判理由参照”］与**人民法院案例库入库参考案例**的案号/编号以**北大法宝／元典**收录信息为准并在引注处注明**来源数据库**；其他裁判文书交叉核实案号、法院与当事人，杜绝幻觉先例）；③**语境限定检查**（个案推论明示法域与事实边界）；④**二手引证核查**（外文与经典文献不伪装一手直引）；⑤**研究者终审放行**。

---

## 冲突裁决（摘要速览）

完整 12 条冲突裁决与外部配套技能缺失降级表见 `references/conflict-resolutions.md`。核心优先级：**用户投稿期刊体例 > `csl-citation` 第二版 > `writing-law`**；摘要唯一听 `law-abstract-writing`；结论唯一听 P7 结论铁律；P9.4 中**内容保真绝对高于措辞美化，存疑即自动回退原稿，正常仅交付最终 Word**。

## 技能自检（新电脑装完先跑一遍）

1. **一键全套安装（核心依赖＋知网 MCP 自动开通＋自检）**：`python "<技能目录>/scripts/setup_env.py" --install`（单独开通知网 MCP 可跑 `scripts/setup_cnki_mcp.py --install --register-mcp`，首次机构登录跑 `--login`）。
2. **单独跑离线自检（46 项全覆盖）**：`python "<技能目录>/tests/skilltest.py"`（**通过标准：FAIL 数为 0**）。

## 自带脚本、参考与模板清单

- **脚本（`scripts/`）**：`setup_env.py`（一键安装体检）、`setup_cnki_mcp.py`（免 `uv` 开通知网 MCP）、`topic_redteam.py`（P0 红队）、`journal_filter.py`（P1 白名单）、`cnki_preflight.py`（进程锁体检）、`cnki_downloader/`（P2 下载器与 `cnki-dl`）、`mdconvert.py`（P3）、`pdfpages.py`（P3.5）、`carddigest.py`（精读卡抽检）、`citecheck.py`（引注核查）、`md2docx.py`（原生页下注 Word）、`fidelitycheck.py`（P9.4 双稿内容保真核对与自动回退）、`aicheck.py`（单稿语言风格辅助诊断）、`stripbold.py`（去加粗）、`fixquotes.py`（引号规范）、`docxcheck.py`（Word 四要件）、`papercheck.py`（成稿硬指标）。
- **按需参考（`references/`）**：`topic-redteam-guide.md`、`journal-whitelist.json`、`cnki-and-pdf-guide.md`、`polish-and-fidelity-guide.md`、`word-and-rendering-guide.md`、`conflict-resolutions.md`。
- **可复制模板（`assets/`）**：`topic-redteam-template.md`（P0 红队批判模板）、`reading-card-template.md`（P4 精读卡九节模板）、`evidence-map-template.md`（P6 六类法源证据映射表模板）、`handover-template.md`（跨会话断点续作模板）。
