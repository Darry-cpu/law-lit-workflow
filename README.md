# law-lit-workflow（v3.6）

法学文献与论文**端到端工作流 Skill**：一键安装 → P0 选题四问与法学红队批判 → 知网核心期刊精确白名单检索 → 域外法源（日本／德国／美国／台湾）按需获取 → 印刷页／边码定位精读 → 六类法源证据映射 → 三线写作 → 《中国法学》五语种引注核查 → 原生页下注 Word 静默交付。

兼容 MiMo Desktop / MiMoCode、Claude Code、Cursor、Windsurf、Antigravity、WorkBuddy 等所有支持 `SKILL.md` 与 MCP 的 AI 助手。

> **本文件说明的是 v3.6（2026-12-27）**。相较 v3.0.1 的增量见文末「变更记录」。

---

## 一、它解决什么问题

法学论文的文献工作有四个反复出错的环节，靠提示词约束不住，只能靠机械门控：

| 环节 | 常见失误 | 本技能的解法 |
|---|---|---|
| 期刊筛选 | 大模型心算「包含匹配」，把《时代法学》当成《法学》 | 73 刊精确白名单脚本过滤，子串绝不误命中 |
| 页码 | 引注页码凭印象写，回源查不到 | 物理页→印刷页确定性映射，页数不符即非零退出 |
| 引注 | 体例飘、略写乱用、伪造出处 | 《中国法学》五语种体例 + A–M 项机械核查 |
| 交付 | Word 里其实是假脚注，脚注不落页底 | 注入 OOXML 真页下注，四方 SHA-256 绑定放行 |

---

## 二、安装

### 1. 复制技能目录

把 `skills/law-lit-workflow` 整个复制到任一技能根目录（三者按你的客户端选其一）：

```bash
# MiMo Desktop / MiMoCode
~/.config/mimocode/skills/
# Claude Code / 通用 Agent Skills
~/.agents/skills/
# 其他
~/.workbuddy/skills/
```

### 2. 一键安装依赖（推荐 Python ≥ 3.11）

```bash
python <技能目录>/scripts/setup_env.py --install
```

它会装齐写作核心依赖（`pypdf`、`python-docx`、`lxml`、`markitdown[pdf]`、`pypdfium2`），并在**独立隔离环境**里安装知网 MCP（`cnki-mcp` 检索 + `cnki-dl` 下载），**全程不依赖 `uv`**；PyPI 受阻时自动切国内镜像。

同时会**默认注册两个 MCP**（都不需要另买服务）：

| MCP | 性质 | 需要配置吗 |
|---|---|---|
| `cnki-mcp` ＋ `cnki-dl` | 本地（隔离环境内） | 首次需在浏览器完成一次学校/机构登录：`setup_cnki_mcp.py --login` |
| **`taiwan-law`** | **第三方公共远程服务**（`https://legaltech.org.tw/mcp`，台湾法律科技社群运维，非司法院官方服务器） | **不需要**：免密钥、免登录，安装即注册并启用 |

**`taiwan-law` 是默认组件，不是可选项**——它承载台湾释字/宪判字、法规条文、裁判、立法过程与法源引文核验；不想用可在客户端 MCP 设置里关掉，或安装时加 `--no-taiwan` 跳过（之后用 `setup_cnki_mcp.py --register-taiwan` 可单独补注册）。

**注册是客户端无关的**，自动探测并对各家写对应格式：

| 客户端 | 写入位置与格式 |
|---|---|
| MiMo Desktop / MiMoCode | `~/.config/mimocode/mimocode.jsonc`（JSON，顶层键 `mcp`，含 `enabled`） |
| Claude Code / Claude Desktop / Gemini CLI / Cursor / Windsurf / Cline / WorkBuddy / Antigravity | 各自配置（JSON，顶层键 `mcpServers`） |
| **Codex** | `~/.codex/config.toml`（**TOML**，追加 `[mcp_servers.taiwan-law]`） |
| 其他任意 agent | 打印 JSON/TOML 三种片段，粘到该客户端的 MCP 设置即可 |

安全约束：带注释的 `.jsonc` **一律不自动写回**（避免销毁注释），改为给粘贴片段；已存在同名条目则跳过；每次写入前备份 `.bak`；只对**真实存在**的配置文件动手，不在你机器上凭空建目录。

### 3. 自检（装完必跑）

```bash
python <技能目录>/tests/skilltest.py
```

**通过标准：`FAIL = 0`。当前 v3.3 为 86 项全过**（含正向冒烟、逆向门控拦截、多语种/台账回归，以及台湾默认组件与客户端无关注册的全量回归测试）。

---

## 三、流水线与五道硬门控

`P0 选题与红队 → P1 检索 → P2 全文下载 → P3 转 MD → P3.5 定位锚点 → P4 精读 → P5 综合 → P6 证据映射 → P7 写作 → P8 引注 → P9 页下注 Word → P9.4 校对与双稿保真 → P9.5 总检与渲染验收`

| 门控 | 内容 | 未过后果 |
|---|---|---|
| **1 起点＋红队** | 选题四问全过 ＋ R1–R6 红队致命项全处置 ＋ **研究者本人终裁** ＋ 法域启用决策 | 不得进入检索或起草 |
| **2 证据** | `plan/evidence-map.md` 落盘，六类法源／三态标注／域外单列 | 不得开始 P7 写作 |
| **3 任务包** | `plan/` 三件套与各章任务包齐备 | 不得起草章节 |
| **4 交付** | `gatecheck.py` 全新原子导出＋四方 SHA-256 绑定＋PDF 渲染看图；**证据定位硬拦** | 不得交付成稿 |
| **5 保真** | 校对必须另存新稿（禁覆盖原稿）；`fidelitycheck.py` 双稿核对＋独立语义复核 | 不得进入交付 |

**硬参数**：滚动近五年 `year_from = 当前年-5`、`year_to = 当前年`（脚本获取，严禁写死）；白名单命中 <8 篇方可逐级放宽；永不收录硕博学位论文、报纸、会议论文。

---

## 四、域外法源通道（v3.1 起新增，全部本机实测）

> 详细分工、访问红线与记账纪律见 `references/comparative-sources-guide.md`。

| 法域 | 法条 | 判例／解释 | 文献全文 |
|---|---|---|---|
| **日本** | e-Gov 法令 API v2（按指定日期取条文＋附则，记法令号／版本 ID／施行日期） | 裁判所检索页（非全量） | J-STAGE 原刊开放 PDF |
| **德国** | Gesetze im Internet 现行文本；§ 条文单条 | **联邦法律信息 API**（`testphase.rechtsinformationen.bund.de/v1/rechtsprechung`，按案号／ECLI／法院＋日期／关键词检索，取主文＋事实＋理由＋要旨＋上下级审链） | 机构库开放稿 |
| **美国** | USC 走 **GovInfo 官方链接服务**；eCFR 走 versioner API（**须接受 gzip，否则 406**） | CourtListener v4 Search（需 `COURTLISTENER_TOKEN`；结果仅作线索，须回法院原文核验） | OpenAlex 缓存 PDF |
| **台湾** | 优先走已连接的 **`taiwan-law` MCP**（远程服务，本机无需代理）：释字／宪判字离线快照、法规官方镜像、裁判自建库、立法过程、法务部函释、引文核验 | | 原刊官网开放 PDF |

**统一入口** `scripts/foreign_fetch.py`：

```bash
# 单件法源
python foreign_fetch.py source --region JP --law-id 129AC0000000089 --article 1 --asof 2024-04-01
python foreign_fetch.py source --region DE --law bgb --article 823
python foreign_fetch.py source --region DE --case "Urlaub Arbeitnehmer" --court BAG --type-group Urteil
python foreign_fetch.py source --region DE --full KARE600046727
python foreign_fetch.py source --region US --ecfr-title 40 --ecfr-part 260 --asof 2024-01-01
python foreign_fetch.py source --region US --usc-title 5 --usc-section 555
python foreign_fetch.py source --region US --case "Chevron deference"
python foreign_fetch.py source --region TW --from-mcp <taiwan-law结果.json> --ledger plan/sources.md

# 开放 PDF（四层验收：真 PDF 签名 / 可解析 / 页数 / 首页文字；体积与 MIME 仅提示不拒收）
python foreign_fetch.py fetch --region JP --url "<原刊开放PDF>" --out-dir "<任务目录>" --ledger plan/sources.md

# 本地合法取得者导入入账（SHA-256 去重）
python foreign_fetch.py import --region TW --import-dir "<任务目录>" --ledger plan/sources.md

# OpenAlex 缓存 PDF（需 OPENALEX_API_KEY；$0.01/份，免费约 100 份/日；默认单任务 10 份）
python foreign_fetch.py openalex --work-id W2741809807 --out-dir "<任务目录>"
```

**安全设计**：只走公开或正常授权路径，不绕过登录／付费墙／验证码／WAF；仅读既有环境变量代理，日志只记「是否走代理」，绝不写代理地址或含 key 的 URL；默认超时 15 秒、同域请求间隔 ≥3 秒；失败保留回查链接与原因码，不阻塞国内主线。

**域名策略**：精确域名白名单 ＋ 学术机构后缀（`*.ac.jp`、`*.repo.nii.ac.jp` 等）自动放行；其余合法来源用 `--allow-domain <host>` 显式放行（仅本次进程有效），或改走 `import --import-dir`。

---

## 五、引注体例：《中国法学》（默认）

细则见 `references/zhongguofaxue-citation-guide.md`，每条规则标注依据强度（【刊方明文】／【本项目默认】／【仅提示】）。

- **优先级**：目标刊物体例（`--style`） ＞ 《中国法学》默认 ＞ 通用手册
- **投稿不采用略写**：中文「前注X／同上注」为刊方明文；英文 `Id.`／`supra note`、法文 `Ibid.`／`op. cit.`、德文 `(Fn. X)` 为**本项目面向投稿的保守默认**，可 `--allow-abbrev` 放宽
- **五语种**：中文、英、德、日、法，含混排句末标点随末条语种
- **`citecheck.py` A–M 项**：A 略写／B 重复超限／C 缺引领词／D 注号位置／E 页码短横线／F 数字空格／G 外籍作者国籍／H 集刊出版信息／I 完全重复（人工确认）／**J 台湾文献禁「国立·國立·中央」**／**K 英文页码一律 `p.` 禁 `pp.`**／**L 英文文章名斜体不加引号**／**M 混排句末标点**
- **标点保护**：`fixquotes.py` 只转中文语境半角引号，不改西文撇号（`Harper's`、`L'État`）、西文引号、`«»`、日文 `「」『』`

---

## 六、台账与记账纪律（v3.2 新增，来自真实事故）

**`plan/sources.md` 必须用脚本维护，不要手工编辑 Markdown 表格**——该文件由多工具写入、行尾常为 CRLF，肉眼看着一样却会报 `String to replace not found`。

```bash
python ledger.py check     plan/sources.md   # 硬校验：ID 唯一/前缀/列数错位/状态与 locator 合规/可引性
python ledger.py stats     plan/sources.md   # 五态统计＋可引/不可引计数
python ledger.py normalize plan/sources.md   # 统一行尾为 LF
python ledger.py upsert    plan/sources.md --id JP-D03 --set "法域=JP" --set "获取状态=原刊/仓储PDF已取"
python ledger.py remove    plan/sources.md --id DE-D01
```

三条硬纪律：

1. **未取全文不得充当证据**：学术文献未取得全文、或 `read_coverage = 仅元数据` 者，`check` 判为**不可作为有据材料**，不得进入拟入选清单、不得承担论证。
2. **`read_coverage` 必填**（台账与精读卡都要）：`全篇通读`／`仅关键说理段（列明边码或页码区间）`／`仅元数据`。**P7 写作不得越界**——标关键段者不得概括未核段落、不得写成全篇立场。
3. **`locator_type` 只接受枚举值**（`print_page`／`rn`／`para`／`star_page`／`clause`／`unverified`）；未核实一律记 `unverified`，不得写「print_page（待确认）」这类混合值。

**域外裁判另须填精读卡第 9 节**：边码—命题对照表 ＋ 三项引用限度（自身规范语境／可借用者仅为思考方式／不得称「该国法已有立场」）。

**MCP 导出目录限制**：`german-legal` 等 MCP 只允许写入其自有导出目录（`GLMCP_EXPORT_DIR`）。先经 MCP 导出，**再复制**到任务目录的 `<法域>/` 子目录，不能让 MCP 直写。任务目录按法域分 `JP/`、`DE/`、`TW/`、`US/`，大陆 PDF 放根目录。

---

## 七、目录结构

```
skills/law-lit-workflow/
├── SKILL.md                     # 主控（渐进式披露，< 30 KB）
├── scripts/                     # 18 个核心脚本 + _md_utils.py + cnki_downloader/
│   ├── setup_env.py             # 一键环境安装与体检
│   ├── setup_cnki_mcp.py        # 知网 MCP 免 uv 安装/打补丁/注册
│   ├── topic_redteam.py         # P0 R1–R6 红队门控
│   ├── journal_filter.py        # 期刊白名单精确过滤（大陆/台/德/日/美，--budget-check）
│   ├── foreign_fetch.py         # 域外法源查询 / PDF 验收 / 导入 / OpenAlex
│   ├── ledger.py                # 台账程序化维护与硬校验
│   ├── cnki_preflight.py        # 知网进程与锁体检（--fix）
│   ├── mdconvert.py             # PDF→MD（含乱码预警）
│   ├── pdfpages.py              # 物理页→印刷页/边码/段号锚点
│   ├── carddigest.py            # 精读卡抽检
│   ├── citecheck.py             # 《中国法学》五语种引注核查 A–M
│   ├── md2docx.py               # 原生页下注 Word（真斜体）
│   ├── fidelitycheck.py         # 双稿保真核对与自动回退
│   ├── stripbold.py / fixquotes.py / docxcheck.py / papercheck.py
│   └── gatecheck.py             # P9.5 交付放行门控
├── references/                  # 9 份按需参考
│   ├── journal-whitelist.json           # 大陆 73 刊三体系白名单
│   ├── foreign-journal-whitelist.json   # 台 TSSCI 12＋德 30＋日 27＋美 31
│   ├── comparative-sources-guide.md     # 域外分工、红线、记账纪律
│   ├── zhongguofaxue-citation-guide.md  # 《中国法学》五语种引注
│   ├── topic-redteam-guide.md / cnki-and-pdf-guide.md
│   ├── polish-and-fidelity-guide.md / word-and-rendering-guide.md
│   └── conflict-resolutions.md          # 15 条冲突裁决
├── assets/                      # 4 份可复制模板
│   ├── reading-card-template.md         # 精读卡（0–9 节，含域外专用节）
│   ├── evidence-map-template.md / topic-redteam-template.md / handover-template.md
└── tests/
    └── skilltest.py             # 86 项离线自检
```

---

## 八、依赖与环境

| 组件 | 要求 | 说明 |
|---|---|---|
| Python | **≥ 3.10**（全自动知网 MCP 建议 ≥ 3.11） | 自检会探测可用解释器 |
| `pypdf`、`python-docx`、`lxml` | 必选 | PDF 与 Word 处理 |
| `markitdown[pdf]`、`pypdfium2` | 必选／推荐 | 转 MD；PDF 渲染看图 |
| `pdfminer.six` | 推荐 | 字体缺 Unicode 映射时的 PDF 抽取回退 |
| 知网 MCP（`cnki-mcp`／`cnki-dl`） | 可选 | 未装时自动降级为「网页导出 TXT/CSV → `journal_filter.py`」 |
| `OPENALEX_API_KEY` | 可选 | OpenAlex 缓存 PDF；免费额度约 100 份/日 |
| `COURTLISTENER_TOKEN` | 可选 | 美国判例检索（免费账号可得） |

**降级策略**：任何外部 MCP 缺失都不阻塞主流程；域外通道全部失败时保留回查链接与原因码，改走人工导入。

---

## 九、已知限制（如实声明）

- **知网 MCP 连接**：MiMo 等客户端的 MCP 连接在会话开始时固定，会话中途重连通常需**新开对话**或重启客户端才生效。
- **大陆中文核心期刊不在 OpenAlex 覆盖内**：OpenAlex 只有开放获取论文的缓存 PDF；中文核心仍只能走知网。
- **台湾官方法源直连受限**：部分大陆网络环境下 `cons.judicial.gov.tw`（DNS 解析失败）与 `law.moj.gov.tw`（超时）直连不可达。**这已由默认组件 `taiwan-law` 覆盖**（远程服务、请求在服务端发出），不需要用户挂代理；只有该组件被手动停用时才回落到直连或人工导入。另注：该组件的法务部函释仅覆盖法务部，三读数据集只收 2023 年起。
- **德国数据许可未定**：德国联邦法律信息 API 官方声明数据「拟作为开放数据」，但**正式许可条款预计 2028 年前才确定**，引用须回官方原文与 Fundstelle 核实。
- **PDF 抽取的字体陷阱**：部分日本期刊与官方 PDF 使用无 Unicode 映射的 CID 字体，`pypdf` 会抽出乱码（脚本已能判别并回退 `pdfminer`，仍失败时明确提示转 OCR）。
- **仅作比较法参考**：域外法源不得作为中国法的裁判依据；台账单列、编号前缀隔离。
- **本工作流不替代研究者判断**：红队终裁、法条时点审计、案例认证、投稿前五查均由研究者本人完成。

---

## 十、变更记录

### v3.6（2026-12-27）——实测 17 项知网链路 Bug（T1–T17）全面修复（同步 `cnki-search-dl-mcp` v0.4.1）
- **根治离屏滑块模板误报（T1–T4）**：`scripts/cnki_downloader/download.py` 废弃不判视口且不看 `opacity` 的 `locator.is_visible()`，将腾讯滑块 `#tcaptcha_transform_dy` 与验证/频控/权限文案统一为浏览器端 `_JS_IS_VISUALLY_ON_SCREEN` 单一判据（严格校验视口相交 + 元素及所有祖先 `opacity > 0.01`，排除 `y ≈ -1000000, opacity: 0` 预加载隐藏模板），并移除裸词 `"安全验证"`，10 篇实测零误报全通过
- **实时运行态清单 + 可选后台模式与无头模式（T6, T8, T14）**：`download.py` 改为批前及每篇落地后原子刷新 `download_manifest.json`（新增 `state: "running" | "completed"`、`pid`、`summary.processed`）；`server.py` 新增 `background=True`（秒级返回 PID 与实时清单路径，避免 MCP 客户端 30 秒 `-32001` 超时）及可选 `headless=True` / `--headless` / `CNKI_DL_HEADLESS=1`
- **自动解释器发现、缓存错位诊断与档案锁即时报错（T9–T11, T16）**：`download.py` 的 `_find_playwright_python()` 扩展扫描 `cnki-venv`、`uv/tools/cnki-mcp`、`uv/tools/cnki-search-dl-mcp`、`PATH` 知网 CLI 同级环境及 `~/.cnki-mcp` 自动委托；`cnki_preflight.py` 集成 `diagnose_playwright_browsers()` 直接定位多缓存修订号错位；`setup_cnki_mcp.py` 注入的 `_launch_cnki_context` 启动前即做档案锁检测，锁被占用时立刻明确报错不再卡满 30 秒超时
- **补齐全部文档缺口与回归测试（T5, T7, T12–T17）**：`SKILL.md`、`references/cnki-and-pdf-guide.md` 与 `scripts/cnki_downloader/README.md` 补齐 `subject`（`SU=`）与 `keywords`（`KY=`）语义差异及多词拼接静默失真警示、知网 `v=` 链接 10 分钟时效、解释器选用、`-32001` 超时排查、真假滑块区分与 `PLAYWRIGHT_BROWSERS_PATH` 排障路径；自检 88 → **89 项**

### v3.5（2026-12-27）——同步 `cnki-search-dl-mcp` v0.4.0 四项安全加固
- **撞验证码/频控/未登录整批即停 & 细分状态**：`scripts/cnki_downloader/download.py` 遇到第一篇 `captcha_blocked`、`rate_limited` 或 `auth_required` 立即中止整批（剩余篇目标记为 `skipped_after_block` 并写入 `failed_urls.txt`），绝不继续请求后续篇目，也不再跨 Playwright / Edge / Chrome 重试验证码；单独细分 `permission_denied`（权限不足/未订购/跳转付费页）、`no_download_button`（无下载按钮）与 `download_failed`；`scripts/cnki_downloader/server.py` 默认关闭 `open_in_desktop_on_block=False`，显式开启 `--open-in-desktop` 时最多打开 5 个标签页且间隔 0.5 秒
- **默认双重硬上限与全局共享限速器**：`download.py` / `server.py` 默认启用单批硬上限 500 篇（`CNKI_BATCH_LIMIT` / `--batch-limit`）、单日硬上限 3000 次（`CNKI_DAILY_LIMIT` / `--daily-limit`，保留 100 次软提醒）及进程内全局共享限速器（默认 `CNKI_RATE_LIMIT_RPS=1.0`）；`scripts/setup_cnki_mcp.py` 的 `patch_cnki_mcp_package()` 新增幂等修补 `cnki_mcp/core/ratelimit.py`，修复上游每次调用新建 `RateLimiter()` 导致 1 次/秒限速失效的问题
- **新旧服务隔离与只读诊断纪律**：`scripts/cnki_preflight.py` 将内置 `cnki-mcp` 与独立一体化 `cnki-search-dl-mcp` 按家族分离统计，`--fix` 绝不跨服务误杀对方及其活链浏览器；`SKILL.md` 与 `references/cnki-and-pdf-guide.md` 改为连续超时先跑只读 `cnki_preflight.py` 汇报、禁止 AI 自动执行 `--fix`，并明确客户端只留一套知网入口
- **严格期刊查询规程对齐 & 自检扩充**：`SKILL.md` 与 `references/cnki-and-pdf-guide.md` 同步标注使用 `cnki-search-dl-mcp` v0.4.0 的 `check-journal-index` 时，非精确匹配须以「非精确匹配」候选列表交用户确认、收录标签须保留年份口径；自检 86 → **88 项**（新增撞码即停/单批单日硬上限/权限与无按钮分类、体检服务家族隔离与全局限速器补丁回归用例）

### v3.4（2026-12-27）——知网检索与下载链路全面加固（同步 `cnki-search-dl-mcp` v0.3.1）
- **下载器精准状态分类与防假 PDF**：`scripts/cnki_downloader/download.py` 区分 `success`、`auth_required`（`.icon-notlogged` 与 `fsso.cnki.net`/`login.cnki.net`/CARSI/SSO 重定向）、`captcha_blocked`（`#tcaptcha_transform_dy` 视口可见判定 + 页面可见验证文案）、`caj_only`、`invalid_page`、`daily_limit_reached`；所有落地 PDF 强制校验非空与 `%PDF-` 魔数头；修复多引擎回退时覆盖不可重试失败的缺陷
- **下载清单与一键断点续下**：每次自动写出 `download_manifest.json`，存在未完成项时生成 `failed_urls.txt`（可直接 `--file failed_urls.txt` 续下，全成功时自动清理旧文件）；URL 校验改为不依赖 `v=` 参数顺序且自动保序去重；Playwright 修订号精确匹配，缺失时直切桌面 Edge/Chrome
- **轻量本地日频计数与可选 CDP 直连**：新增 `~/.cnki-mcp/download_quota.json` 原子锁日计数（默认 100 次温和提醒、不强制拦截；支持 `--daily-limit` / `CNKI_DAILY_LIMIT` 可选硬上限）；支持 `--format pdf|caj|auto`、`--profile` 与 `--cdp-url` / `CNKI_CDP_URL` 直连现有 Chrome
- **`cnki-dl` MCP 服务安全与防卡死修复**：`scripts/cnki_downloader/server.py` 改为前置域名白名单校验＋临时 UTF-8 文件 `--file` 传参（防命令行参数注入与长命令行溢出），子进程输出重定向至临时日志文件并设 `stdin=DEVNULL`（根治 Windows 匿名管道继承挂起）
- **体检与检索指南更新**：`scripts/cnki_preflight.py` 适配 `CNKI_CDP_URL`、今日下载尝试计数、跨平台 POSIX `ps` 与独立 `cnki-search-dl-mcp` 识别，且 `--fix` 不再掩盖缺失浏览器/Cookies；`SKILL.md` 与 `references/cnki-and-pdf-guide.md` 补充 `advanced-search` 多概念分字段纪律与可选独立一体化 [`cnki-search-dl-mcp`](https://github.com/Darry-cpu/cnki-search-dl-mcp) 安装路径

### v3.3（2026-12-24）——台湾法源 MCP 转为默认组件、客户端无关注册
- **`taiwan-law` 从「可选 MCP」改为「默认组件」**：`setup_env.py --install` 默认注册并启用（远程、免密钥、免登录）。使用者只决定「是否保留启用」，不再是「有没有装」。跳过用 `--no-taiwan`，补注册用 `setup_cnki_mcp.py --register-taiwan`
- **新增客户端无关注册器**：自动探测并对 MiMo（`mcp` 键）、Claude Code／Claude Desktop／Gemini CLI／Cursor／Windsurf／Cline／WorkBuddy／Antigravity（`mcpServers`）写 JSON，对 **Codex 写 TOML**（`[mcp_servers.taiwan-law]`）；覆盖 11 类客户端
- **安全约束**：带注释的 `.jsonc` 一律不自动写回（改为给三种格式的粘贴片段）；已存在同名条目跳过；写前备份 `.bak`；只对真实存在的配置文件动手
- 新增 `--print-config` 的**多格式输出**（通用 JSON／MiMo JSON／Codex TOML）
- 自检 79 → **86 项**（含 Codex TOML 原地覆盖、JSONC/TOML 保护、`--no-taiwan` 透传等回归测试）

### v3.2（2026-12-24）——台账与记账纪律
- **新增 `scripts/ledger.py`**：台账程序化 `check`／`stats`／`normalize`／`upsert`／`remove`；按表头自适应列数；硬校验 ID 唯一与前缀、列数错位、五态与 `locator_type` 合法性；**「未取全文／仅元数据」判为不可作为有据材料**
- **新增必填字段 `read_coverage`**（全篇通读／仅关键说理段／仅元数据），并规定 P7 写作不得越界
- 精读卡新增**第 9 节「域外裁判专用节」**：边码—命题对照表＋三项引用限度＋获取路径记账
- 域外指南新增「记账、定位与读过多少的纪律」：MCP 导出目录限制、法域子目录、边码引用规范
- `foreign_fetch.py` 域名策略改进：学术机构后缀（`*.ac.jp`、`*.repo.nii.ac.jp` 等）自动放行 ＋ `--allow-domain` 显式放行 ＋ 可执行的补救提示
- 自检 69 → **79 项**（含两轮代码审计补齐的回归用例）

### v3.1（2026-12-24）——域外法源与五语种引注
- 新增 `scripts/foreign_fetch.py`：日本 e-Gov／J-STAGE、德国 Gesetze im Internet 与联邦法律信息 API、美国 USC（GovInfo）／eCFR／CourtListener、台湾 MCP 结果入账、OpenAlex 缓存 PDF；PDF 四层硬验收
- `journal_filter.py` 新增 `--region TW/DE/JP/US/ALL` 与 `--budget-check`；法域隔离精确匹配，严禁跨法域混配与子串误中
- `citecheck.py` 升级为《中国法学》五语种 A–M 项；修复台湾「卷期＋公元年」被误判为集刊
- `fixquotes.py` 保护西文撇号与引号；`fidelitycheck.py` 扩域外条码与页码锚点；`md2docx.py`／`docxcheck.py` 支持脚注真斜体
- `pdfpages.py` 新增 `--locator-mode print|rn|para|manuscript`；乱码判别＋`pdfminer` 回退；整期 PDF 多点采样求起始页
- `gatecheck.py` 新增「稿本冒充终刊页」硬拦；`evidence-map-template.md` 新增版本/定位/获取状态字段
- 新增 `references/comparative-sources-guide.md`、`references/zhongguofaxue-citation-guide.md`
- 自检 54 → 69 项

### v3.0.1（2026-12-23）
- P9.5 四方 SHA-256 绑定、全新原子导出与同文件防护

---

## 十一、许可

技能代码与文档：随本仓库分发。使用第三方数据源时须遵守各来源的使用条款：

- 知网、北大法宝、元典等商业数据库：须由使用者本人合法取得并遵守其订阅协议
- 政府公开数据（司法院、全国法规数据库、立法院、Gesetze im Internet、eCFR、USC 等）：按各来源开放条款使用
- OpenAlex：PDF 版权归原权利人，OpenAlex 不额外授权，**仅限个人精读**
- 本技能不提供、不打包任何受版权限制的原文
