# 多技能冲突裁决与配套技能降级矩阵（按需参考）

本工作流编排多项学术写作与法学专项 Skill。跨技能规则冲突一律按以下 **15 条终局裁决** 执行；缺少外部配套 Skill 时按文末矩阵平滑降级。

---

## 一、15 条终局冲突裁决

1. **默认引注体例**：**《中国法学》引注体例为默认**（见 `references/zhongguofaxue-citation-guide.md`）；`csl-citation`（《法学引注手册》第二版）作为兜底与补充，**优先于** `writing-law` 旧示例与 `literature-review` 的 GB/T 7714 顺序编码制。
2. **中文库检索权限**：`literature-review` 中「AI 不能搜中文库」的旧限制不适用；检索执行以本技能 P1 为准，从 `literature-review` 仅取文献综合方法、`evidence-claim map` 与综述四段式。
3. **规划与门控分工**：`brainstorming-research` 管 P0 对话立项与起点门控；`paper-orchestration` 管 P7 整篇论文线分章任务包；二者前后衔接、互不覆盖。
4. **精读维度适配**：`paper-reading` 9 维框架在法学中按 P4 映射（Q5 → 论证支撑体系；Q9 → 薄弱点扫描），「忠实原文、无则写无」与 `humanities-thesis` R1–R3 同向。
5. **目标期刊体例最高优先（覆盖第 1 条）**：用户提供目标期刊《引注体例》时一律以期刊为准，通过 `scripts/citecheck.py`（`--style` / `--max-repeat` / `--allow-abbrev`）机械核查。
6. **起草力度与校对分工**：P7 起草期由 `anti-defensive-writing` 管表达力度（去示弱套话、保留实质边界与反对说）＋ `writing-law` 管教义学文体；系统语言校对统一留到 P9.4 执行，避免起草期反复打断论证。
7. **首尾与结论协调**：`law-paper-opening-ending` 管引言五步漏斗与结语首尾回收，但**P7 结论铁律（1–2 个连贯自然段、禁列表分点、禁与摘要/正文连续雷同）优先于模板套话**。
8. **人称与客套覆盖**：P7 第四条**覆盖** `law-paper-opening-ending` 的谦辞与客套要求——观点宣告式第一人称正文 ≤3 处，纯客套语零容忍，自限句至多一句且指向具体切面。
9. **摘要与关键词唯一权威**：唯一听 `law-abstract-writing`（四步公式、零自我指称禁语、期刊 300～400 字／学位 ≤500 字、3～5 个中文分号关键词且均可溯源），覆盖 `humanities-thesis` 摘要模板，由 `scripts/papercheck.py` 硬拦截。
10. **机械校验与深度质检分工**：P9.5 的 `gatecheck.py` 六道机械门控与人工「四问回头看＋投稿前五查」互不替代，**不得以机械通过为由省略法条时点审计与案例核验**。
11. **实证论文线权威约束**：P7 线 C 以 `legal-empirical-research-agent` 为权威约束层（选择偏差声明、缺失值不记 0、kappa ≥ 0.7、稳健性检验），配合 `statistical-analysis` 呈现表格，同样过 P9.5 全门控。
12. **P9.4 内容保真、自动回退与静默交付裁决**：P9.4 只做内容保真与法学语言校对（不加针对检测器的规则），**内容保真绝对优先于措辞美化**。必须以 `scripts/fidelitycheck.py` 原/改双稿比对＋上下文语义复核为门控（绝不凭词频相同放行）；存疑、无法对齐或重试仍不过的句/段/整节自动回退为原稿，不得为过检删内容；正常仅交付最终 Word（回退超 50% 仅附一句极简说明，不贴差异表），仅遇自动修复/回退均无法解决的阻塞才中断并告知缺口。详规见 `references/polish-and-fidelity-guide.md`。
13. **「滚动近五年＋大陆 73 刊」的适用范围**：该组合**仅约束大陆知网主线**（`journal_filter.py --region CN`）。台湾 TSSCI 按需启用并**单列**；德/日/美外文期刊**豁免滚动近五年**，按 `references/foreign-journal-whitelist.json` 对应法域目录筛选。国内原条件一律不变。
14. **域外法源的效力定位**：域外法源（含台湾地区法源）**仅作比较法参考**，**不得**直接作为中国法的裁判依据；在 `plan/evidence-map.md` 中**单列一节**，编号加 `TW-`/`JP-`/`DE-`/`US-` 前缀。
15. **定位类型与版本类型不得混用**：官方 HTML 法条/裁判可用可回查的条、款、段、边码定位（`clause`/`para`/`rn`/`star_page`），**无须为过检转 PDF**；但 `version_type` 非 `VoR`（AM/WP/unknown）或 `locator_type = unverified` 的条目，**不得**写成「第N页」终刊印刷页格式，由 `scripts/gatecheck.py` 硬拦。

---

## 二、配套技能缺失时的平滑降级表

| 配套技能 | 阶段 | 未安装时的内嵌降级方案 |
|---|---|---|
| `brainstorming-research` / `humanities-thesis` | P0 / P7 | 直接按 `SKILL.md` P0 对话澄清、选题四问与 `topic_redteam.py` 产出 `plan/` 四件套 |
| `paper-reading` | P4 | 直接复制 `assets/reading-card-template.md` 按 9 维法学字段与 0 失配回检填卡 |
| `multi-document-summarization` | P5 | 直接按「清单 → 共识 → 冲突（只标不判）→ 洞见 → 缺口」产出 `synthesis/综合摘要.md` |
| `literature-review` | P6 / P7A | 复制 `assets/evidence-map-template.md` 产出证据映射表，综述按四段式成文 |
| `paper-orchestration` | P7B | 主代理按 `plan/outline.md` 为每章生成任务包，分章起草 |
| `writing-law` / `anti-defensive-writing` / `law-paper-opening-ending` / `law-abstract-writing` | P7 | 核心约束已内嵌于 `SKILL.md` P7 七条铁律，由 `papercheck.py` 机械兜底 |
| `legal-empirical-research-agent` / `statistical-analysis` | P7C | 直接按 `SKILL.md` 线 C 六步硬约束执行实证设计与稳健性报告 |
| `csl-citation` | P8 | 默认按 `references/zhongguofaxue-citation-guide.md`（《中国法学》）著录脚注，并用 `scripts/citecheck.py` 校验 |
| 域外法源工具（`foreign_fetch` / 各官方入口） | P1 / P2 | 用 `scripts/foreign_fetch.py` 单条查询与开放 PDF 验收；全部失败时改走浏览器人工下载 + `--import-dir` 合法导入，不阻塞国内主线 |
| `docx-official` | P9 | 直接用 `scripts/md2docx.py` 注入四要件真页下注、三线表与中文学术版式 |
| `legal-paper-framework-humanizer-zh` | P9.4 | 按 `references/polish-and-fidelity-guide.md` 执行克制语言校对，并跑通 `scripts/fidelitycheck.py` 双稿保真核对与自动回退闭环 |
