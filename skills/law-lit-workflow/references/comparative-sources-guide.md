# 域外法源与开放全文获取指南（按需单条，不做全量镜像）

本文件是 P1（检索登记）与 P2（全文获取）在**域外法源**上的按需参考。国内主线（知网＋大陆 73 刊白名单＋六大类法源）完全不受本节影响；域外法源只在论文需要比较法支撑时按需启用，并**单列于证据表**，不得当作中国法的直接裁判依据。

## 一、适用范围与首期边界

- 首期打通：**台湾**、**日本**。德国、美国只接**联邦级官方原文入口**与独立回查。
- 首期**不追求**：州法全覆盖、全量法典镜像、完整历史版本库、全站爬虫。
- 台湾裁判开放 API 属**需认证的异动/JID 接口**，本工具**不做匿名关键词搜索**；台湾文献以官方原页与立案检索为主。
- 日本判例检索**并非全量**，只能按案号/关键词回原文，不得据以主张"穷尽检索"。

## 二、来源分工（按需单条）

| 法域 | 法条（按需单条） | 判例／解释（官方或公益源） | 学术文献（先按目录筛，再取开放全文） |
|---|---|---|---|
| **日本** | e-Gov 法令 API v2（按指定日期取条文与履历） | 裁判所判例检索页（按案号回原文；**非全量**） | J-STAGE WebAPI 查元数据 → **开放 PDF 走原刊**；CiNii Research 仅查书目与机构库链接 |
| **台湾** | 优先走 **`taiwan-law` MCP** 的 `search_taiwan_laws`（自带法规镜像，断网亦可用） | 优先走 **`taiwan-law` MCP** 的 `get_taiwan_interpretation`（释字/宪判字）与 `search_taiwan_judgments`（裁判） | 原刊官网开放 PDF（如《台大法学论丛》law.ntu.edu.tw，实测可达）；国图期刊网查书目 |
| **德国** | Gesetze im Internet 现行文本单条页（按需与联邦法律公报核版本）；亦可用联邦法律信息 API | **联邦法律信息 API** `testphase.rechtsinformationen.bund.de/v1/rechtsprechung`（按案号／ECLI／法院＋日期／关键词检索，单篇取主文＋事实＋理由＋要旨＋上下级审链）；rechtsprechung-im-internet.de 为旧入口 | 机构库（如 MPG.PuRe、intRechtDok）开放稿 |
| **美国** | **USC（成文法）** 走 **GovInfo 官方链接服务** `govinfo.gov/link/uscode/<title>/<section>`；**eCFR（联邦行政法规在线汇编）** 走 `ecfr.gov/api/versioner/v1/full/<date>/title-<n>.xml?part=<n>`（**必须接受 gzip，否则 406**） | CourtListener v4 Search（需配置环境变量 `COURTLISTENER_TOKEN`；结果仅作线索，须回法院原文核验）；最高法院案件回 supremecourt.gov | OpenAlex 缓存 PDF（**需免费 key，$0.01/份，免费约 100 份/日**）→ 原刊或法学院机构库开放 PDF |

### 台湾通道（**默认组件**，安装即注册；客户端无关）

`taiwan-law` 是台湾法律科技社群运维的**第三方公共远程 MCP**（`https://legaltech.org.tw/mcp`，非官方司法院服务器），**免密钥、免登录、请求在服务端发出**，故本机无法直连台湾官网（`cons.judicial.gov.tw` DNS 失败、`law.moj.gov.tw` 超时）也不影响使用。

**它是默认组件，不是可选项**：`setup_env.py --install` 会默认注册并启用。使用者只需决定"是否保留启用"——不想用就在客户端 MCP 设置里关掉，或在安装时加 `--no-taiwan` 跳过；已跳过者可用 `setup_cnki_mcp.py --register-taiwan` 单独补注册。

**注册是客户端无关的**（任何支持 MCP 的 agent 都能装）：

| 客户端 | 配置文件 | 写入格式 |
|---|---|---|
| MiMo Desktop / MiMoCode | `~/.config/mimocode/mimocode.jsonc` | JSON，顶层键 `mcp`，含 `"type":"remote"` 与 `"enabled":true` |
| Claude Code / Claude Desktop / Gemini CLI / Cursor / Windsurf / Cline / WorkBuddy / Antigravity | 各自的 `mcp_config.json` / `mcp.json` / `settings.json` | JSON，顶层键 `mcpServers`，`"type":"http"` |
| **Codex** | `~/.codex/config.toml` | **TOML**，追加 `[mcp_servers.taiwan-law]` + `url` |
| 其他任意 agent | — | 打印 JSON/TOML 三种片段，可粘贴到任何客户端的 MCP 设置 |

安全约束：**遇带注释的 `.jsonc` 一律不自动写回**（写回会销毁注释），改为返回可粘贴片段；已存在同名条目则跳过（要覆盖加 `--force-overwrite-mcp`）；每次写入前备份 `.bak`；只对**真实存在**的配置文件动手，不在用户机器上凭空创建目录。

| 需求 | 调用工具 | 数据性质 | 实测状态 |
|---|---|---|---|
| 释字／宪判字全文（含理由书、意见书） | `get_taiwan_interpretation`、`search_taiwan_interpretations`、`get_taiwan_interpretation_citations` | **本地快照**（离线） | ✅ 释字 748 解釋文＋理由书 8220 字 |
| 法规条文（含修法沿革） | `search_taiwan_laws`、`get_taiwan_pcode`、`search_taiwan_regulations` | 官方开放数据**镜像**（週六同步） | ✅ 民法 §184 条文＋pcode＋官方 url |
| 裁判书（含 JID、历审关系） | `search_taiwan_judgments`、`get_taiwan_judgment`、`get_taiwan_judgment_relations` | 司法院开放数据**自建库**（每日更） | ✅ 最高法院 113 台上 1799 等，含 JID |
| 引文核验（**引前必做**） | `verify_taiwan_citations` | 比对官方条文／裁判全文 | ✅ 逐字命中返回 exact；**篡改一字即判 not_found** |
| 立法过程（议案／三读／附带决议） | `get_taiwan_law_progress`、`search_taiwan_bills`、`get_taiwan_law_versions` | 立法院开放数据**镜像**（每日同步） | ✅ 劳基法 388 件提案；道交条例三读 10 笔含附带决议 |
| 行政函释 | `search_moj_interpretations`、`get_moj_draft_announcements` | 法务部主管法规系统（**仅法务部**） | ✅ 消灭时效 10 笔，含字号／要旨／官方 url |

**取用纪律（与既有门控一致）**：

1. **首选 `taiwan-law` MCP**（远程服务，抓取在服务端完成，本机无需代理即可用）。取回结果存为 JSON 后跑
   `python <技能目录>/scripts/foreign_fetch.py source --region TW --from-mcp <结果.json> --ledger plan/sources.md`
   即可按五态＋原因码＋`TW-` 前缀入账。
2. **引文必核**：把条文／裁判当作官方原文引用前，先用 `taiwan-law_verify_taiwan_citations` 核一次（它只验证文字是否存在，**不判断是否支持论点**）。
3. **次选**：直连官方页（`--region TW --url ...`）。部分大陆网络环境中 `cons.judicial.gov.tw` / `law.moj.gov.tw` 可能不可达，故此路仅作备用。
4. **兜底**：人工下载后 `--import-dir` 合法导入。
5. **口径限制**：三读数据集**只收 2023 年起**（更早需用 `search_taiwan_laws` 的沿革栏）；行政函释**只覆盖法务部**；裁判检索宽泛查询会超时，须加法院／年度／案件类型；**无 JID 的候选仅供浏览，不得引为法院见解**。
6. 台湾条目**单列**、编号 `TW-`；引注显示不得出现「国立／國立／中央」（`citecheck.py` J 项硬拦）；台湾法源仅作比较法参考，**不得作为中国法的裁判依据**。

> 备注：`law.ntu.edu.tw`（台大法学论丛原刊）实测可直接访问与下载开放 PDF；若本地直连台湾官方法源站点不可达，建议通过 `taiwan-law` MCP（若已连接）或人工导入。

### 关键口径

1. **日本 e-Gov**：必须记录**法令号、版本 ID、施行日期、条款位置、适用时点**，并核对**附则／过渡条款**。正文 JSON 仍属**试行接口**，关键条文须保留 XML 或官方原页回查。
2. **J-STAGE**：WebAPI 只用来查元数据；**开放 PDF 必须走原刊页面**取。**不得以元数据代替原文**，也不得把 CiNii / OpenAlex 的书目条目当作已读原文。
3. **德国**：Gesetze im Internet 是现行文本，版本正式性以联邦法律公报为准。**联邦裁判**优先用联邦法律信息 API（联邦司法部试运行服务，本机实测可用，单次检索约 20 秒）：
   ```bash
   # 关键词 + 法院 + 文书类型检索
   python <技能目录>/scripts/foreign_fetch.py source --region DE --case "Urlaub Arbeitnehmer" --court BAG --type-group Urteil --limit 5
   # 按 documentNumber 取单篇全文（主文 tenor／事实 Tatbestand／理由 Entscheidungsgründe／要旨 Leitsatz／下级审链）
   python <技能目录>/scripts/foreign_fetch.py source --region DE --full KARE600046727
   ```
   **许可注意**：官方声明数据"拟作为开放数据"，但**正式许可条款尚未确定（预计 2028 年前）**；引用须回官方原文与官方 Fundstelle 核实，并在成果中注明来源。联邦裁判库**属选收**，不声称覆盖全部判例。
4. **美国**：USC 与 eCFR 是两类不同载体，引用时不得混同；eCFR 是在线汇编，正式引用应回 CFR / Federal Register。
5. **CourtListener**：v4 Search **需要 token**（通过环境变量 `COURTLISTENER_TOKEN` 配置免费账号 token 即可启用）。用法：
   `python <技能目录>/scripts/foreign_fetch.py source --region US --case "<检索词>"`
   返回案名、官方引证、法院、裁判日期、案号、被引次数与 `courtlistener.com` 链接。**结果仅作线索**，引用前必须回法院原文核验；最高法院案件回 `supremecourt.gov`。
6. **OpenAlex**：匿名仅做**低频发现**（接口查询几乎免费）；**缓存 PDF 走官方内容接口，需免费 API key**（通过环境变量 `OPENALEX_API_KEY` 配置）。
   - **计费口径（官方文档）**：每次内容下载 **10 credits＝$0.01**；免费账号每日额度 **$1≈100 份 PDF**；无 key 仅 $0.10/日且**同网络所有人共享**。
   - **用法**：`python <技能目录>/scripts/foreign_fetch.py openalex --work-id W123 --out-dir <目录> --ledger plan/sources.md`（默认单任务上限 10 份，`--max-files 100` 可放开；用超遇 429 当次停用该源，**不自动充值**）。
   - **覆盖边界（务必注意）**：OpenAlex 只有**开放获取**论文的缓存 PDF（约 7100 万个 work）。**大陆中文核心期刊几乎不在其中**，中文论文仍只能走知网；OpenAlex 主要用于德/日/美外文与英文文献。
   - **质量边界**：`has_content.pdf` 只表示有副本，**不保证可抽文字**（扫描件、字体无 Unicode 映射的出版社 PDF 都会抽不出字），故仍须过四层验收；抽不出字的转 OCR 并核页图。
   - **版权**：PDF 版权归原权利人，OpenAlex 不额外授权，**仅限个人精读**，不得转存或转发；只启用无预付、无付费计划的免费用量。

## 三、访问红线（不可突破）

- 只走**公开**或**正常授权**路径；遵守各来源使用条款与频率限制。
- **不做全量镜像**；不绕过登录、付费墙、验证码或 403/WAF。
- 仅**读取已有的环境变量网络配置**（`HTTP_PROXY` / `HTTPS_PROXY`）；日志只记录"**是否走代理**"，**绝不写入代理地址、凭证或含 key 的 URL**。
- 默认超时 **15 秒**；同一域两次请求间隔**至少 3 秒**；来源有更严要求时从其要求。
- 失败必须**保留回查链接、状态与原因**，且**不阻塞**其他来源。
- 用户通过正常授权取得的文件，可手动放入本任务目录，用 `--import-dir` 登记；**仅本地精读，不上传、不打包转发**订阅全文。

## 四、文件、版本、证据是三道不同的检查

### 1. 文件层（下载/导入时立即做）

- 记录 **HTTP 状态、实际文件类型、最终来源（含重定向后地址）**。
- **硬拦截**：HTTP 200 但返回 **HTML 假 PDF**；文件头非 `%PDF-`；PDF 无法解析或无页面。
- **仅提示、不单独拒收**：体积偏小、MIME 不符、首页文字未能命中——这些不足以否定一个可解析的真实文件。
- 扫描件、首页是仓储封面、旧文无 DOI、题名繁简差异：**转人工/OCR 待核**，不直接丢弃；OCR 后须核页图。

### 2. 身份与版本层

| 字段 | 取值 | 说明 |
|---|---|---|
| `source_type` | 法令 / 司法解释 / 判例 / 学术文献 …… | 与国内六类法源口径一致 |
| `version_type` | `VoR` 终刊版 / `AM` 作者接受稿 / `WP` 工作论文 / `unknown` | **稿本不得冒充终刊** |
| 载体 | `PDF` / `HTML` / 其他 | 官方 HTML 法条、裁判可正常引用 |
| 法源版本／效力时点 | 版本 ID、施行日期、适用时点 | 仅在法源类条目填写 |
| `locator_type` | `print_page` / `rn` / `para` / `star_page` / `clause` / `unverified` | 定位点类型 |
| 获取状态 | 五态（见下） | 与原因码分开记 |

同时记录：DOI／永久链接、落地路径、获取时间、许可或授权状态、**文件 SHA-256**。

### 3. 实际引注层

- 论文仍走 P3.5：**实际印刷页与页图**核验，不得以稿本定位冒充终刊页码。
- 官方 HTML 法条/裁判可使用**可回查的条、款、段、边码**，**无需为过检转 PDF**。
- 引用具体命题必须有**核实过的定位**；整篇概括无需伪造页码。
- 只拦**实际入稿**的证据错误（引用未核证据、稿本冒充终刊页、法条适用时点未核）；**待核候选不阻断其他材料**。

## 五、五态获取状态与原因码

**五态**：`原刊/仓储PDF已取`、`仅开放HTML`、`待人工下载/核验`、`未找到免费全文`、`额度/来源暂不可用`。

**原因码**（用于区分同一状态下的不同成因）：

| 原因码 | 含义 |
|---|---|
| `NEED_LOGIN` | 需登录或机构认证 |
| `HTTP_403` | 来源拒绝访问（403/WAF） |
| `TIMEOUT` | 请求超时 |
| `HTTP_ERROR` | 其他 HTTP 错误 |
| `PAYWALL` | 明确付费墙 |
| `NO_FREE_SOURCE` | 未找到免费源 |
| `QUOTA` | 额度不足（如缓存配额） |
| `RATE_LIMITED` | 触发 429 限速 |
| `SCAN_PENDING` | 扫描件/封面待人工或 OCR |
| `NOT_PDF` | 返回内容非 PDF（假成功） |
| `UNPARSABLE` | PDF 无法解析 |
| `TITLE_MISMATCH` | 首页文字与预期题名/作者/DOI 不符 |
| `DOMAIN_NOT_ALLOWED` | 域名不在允许清单 |
| `DUPLICATE` | 同一材料重复导入，不重复编号 |

## 六、编号与去重

- 大陆沿用 `D` / `L` / `J` / `G` / `R`；
- 域外加前缀：`TW-` / `JP-` / `DE-` / `US-`（如 `TW-D01`、`JP-D03`）；
- **OpenAlex 下载的缓存 PDF 用 `OA-` 前缀**（如 `OA-D01`）：这类多为英文学术文献、法域不固定，单独成序，**不与大陆 `D` 系列混排**，避免证据映射时把英文文献误当作大陆核心；
- 同一材料**重复导入不重复编号**：按 SHA-256 命中既有行即复用原编号，原因码记 `DUPLICATE`；
- 去重优先 DOI；无 DOI 时按「规范化题名＋刊名＋年份」，法条、裁判与同一论文的不同载体**不重复凑数**。

## 六之二、记账、定位与「读过多少」的纪律（真实事故后的固化条款）

### 1. 台账必须用脚本维护，不要手工编辑 Markdown 表格

`plan/sources.md` 由多个工具写入，**行尾可能是 CRLF**；用字符串精确替换编辑表格时，肉眼看起来完全一致却必然报
`String to replace not found`。改用 `scripts/ledger.py`（按行解析、按 ID 定位，不依赖整行字面匹配）：

```bash
python <技能目录>/scripts/ledger.py check plan/sources.md      # 硬校验：ID 唯一/前缀合法/列数不错位/状态与 locator 合规/可引性
python <技能目录>/scripts/ledger.py stats plan/sources.md      # 五态统计 + 可引/不可引计数
python <技能目录>/scripts/ledger.py normalize plan/sources.md  # 统一行尾为 LF（手工编辑前先跑一次）
python <技能目录>/scripts/ledger.py upsert plan/sources.md --id JP-D03 --set "法域=JP" --set "获取状态=原刊/仓储PDF已取"
python <技能目录>/scripts/ledger.py remove plan/sources.md --id DE-D01
```

- `upsert` 按表头自适应列数，**不会让表格错位**；列数不符时拒绝写入并提示。
- `check` 的**「不可作为有据材料」**判定是硬纪律：**学术文献未取得全文、或 `read_coverage=仅元数据` 者，一律不得进入拟入选清单、不得承担论证**（法源类 `L/J/G/R/F` 若有官方 HTML 条款段码定位则可引）。
- `locator_type` 只接受枚举值；未核实一律记 `unverified`，**不得写成「print_page（待确认）」这类混合值**。

### 2. `read_coverage`：读过多少就写多少，写作不得越界

台账与精读卡都必须记 **`read_coverage`**，三选一：`全篇通读` ／ `仅关键说理段（列明边码或页码区间）` ／ `仅元数据`。

- 标 `仅关键说理段` 者：正文只能就所列段落作论断，**不得概括未核段落**，更不得写成「该文/该判决认为……」的全篇立场；
- 标 `仅元数据` 者：**不得承担任何论证**；
- 这是对「文本未提及 ≠ 客观不存在」在**阅读层面**的对应约束：没读到的部分，既不能说它支持你，也不能说它反对你。

### 3. 域外裁判的边码引用与语境限度

- 定位优先用 `rn`（边码）、`para`（段号）、`star_page`（星页码）、`clause`（条款项），**无须为过检转 PDF**；
- 精读卡必须列出**「边码—命题对照表」**与**三条引用限度**（见 `assets/reading-card-template.md` 第 9 节）：
  ① 该判决/该法源**自身的规范语境**（适用哪部法、何种法律关系）；
  ② **可借用**的仅为「思考方式／构造逻辑」；
  ③ **不得**表述为「该国法对本题已有立场」；判决未涉及本题事实时必须明示。
- 典型陷阱：某判决的注意义务概念确实借自侵权法，但**其语境是竞争法＋广告审查**，借来的只是「可识别性→义务强度」的思考方式，**不是**民事侵权注意义务规则本身。这类「语境落差」必须写进正文，而不是只在卡片里记一句。

### 4. 域外文件按法域建子目录

任务下载目录内**按法域分设子文件夹**：`JP/`、`DE/`、`TW/`、`US/`；大陆 PDF 放根目录。落地路径回填台账后，`check` 可核对路径与法域前缀是否自洽。

### 5. 域外 MCP 的导出目录硬约束（易踩）

部分域外 MCP（如 `german-legal`）**只允许把导出文件写进它自己的导出目录**（环境变量 `GLMCP_EXPORT_DIR`，Windows 默认
`%LOCALAPPDATA%\german-legal-mcp\exports`）。直接把 `save_path` 指向任务目录会报
`save_path must be inside GLMCP_EXPORT_DIR`。

正确做法：**先让 MCP 导出到它自己的目录 → 再复制**到任务目录的 `<法域>/` 子目录 → 用 `ledger.py upsert` 登记（SHA-256 与路径回填）。
同理，检索平台的导出缓存用完应清空，避免把整批全文长期留在缓存目录。

## 七、命令速查

```bash
# 单件法源查询
python <技能目录>/scripts/foreign_fetch.py source --region JP --law-id 129AC0000000089 --article 1 --asof 2024-04-01
python <技能目录>/scripts/foreign_fetch.py source --region DE --law bgb --article 823
python <技能目录>/scripts/foreign_fetch.py source --region DE --case "Urlaub Arbeitnehmer" --court BAG --type-group Urteil --limit 5
python <技能目录>/scripts/foreign_fetch.py source --region DE --full KARE600046727
python <技能目录>/scripts/foreign_fetch.py source --region US --ecfr-title 40 --ecfr-part 260 --asof 2024-01-01
python <技能目录>/scripts/foreign_fetch.py source --region US --usc-title 5 --usc-section 555
python <技能目录>/scripts/foreign_fetch.py source --region US --case "Chevron"        # 需 COURTLISTENER_TOKEN；已配则直接返回结构化案由清单
python <技能目录>/scripts/foreign_fetch.py source --region TW --url "<官方原文页>"
python <技能目录>/scripts/foreign_fetch.py source --region TW --from-mcp <taiwan-law结果.json> --ledger plan/sources.md

# OpenAlex 缓存 PDF（需 OPENALEX_API_KEY；$0.01/份，免费约 100 份/日）
python <技能目录>/scripts/foreign_fetch.py openalex --work-id W2741809807 --out-dir "<任务目录>" --ledger plan/sources.md
python <技能目录>/scripts/foreign_fetch.py openalex --work-id W111 W222 W333 --out-dir "<任务目录>" --max-files 100

# 开放 PDF 下载（四层验收）
python <技能目录>/scripts/foreign_fetch.py fetch --region JP --url "<原刊开放 PDF>" \
    --out-dir "<本次任务目录>" --expect-title "<题名关键词>" --ledger plan/sources.md

# 本地合法导入
python <技能目录>/scripts/foreign_fetch.py import --region TW --import-dir "<本次任务目录>" --ledger plan/sources.md
```

## 八、官方回查入口（备查）

- 《中国法学》中文引注 PDF / 外文引注 PDF / 资料附件通知（体例底稿，见 `zhongguofaxue-citation-guide.md`）
- 台湾：释字 748 官方原文页（cons.judicial.gov.tw）；裁判开放 API 说明（opendata.judicial.gov.tw，需认证接口）
- 日本：e-Gov 法令 API v2（laws.e-gov.go.jp/api/2）；J-STAGE WebAPI 手册（jstage.jst.go.jp）
- 美国：eCFR（ecfr.gov）、USC（uscode.house.gov）、GovInfo（govinfo.gov）、CourtListener v4 Search 认证变更说明
- 德国：Gesetze im Internet（gesetze-im-internet.de）、联邦法律信息 API 说明（docs.rechtsinformationen.bund.de）
- 开放全文：OpenAlex 缓存 PDF 说明与用量示例（help.openalex.org）

> 以上入口仅作**人工回查**线索。凡未能实测成功的来源，一律在交付日志中如实记为「未实测」或「实测失败（原因）」，不得虚构成功记录。
