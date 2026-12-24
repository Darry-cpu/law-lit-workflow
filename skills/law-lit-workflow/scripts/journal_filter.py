# -*- coding: utf-8 -*-
"""法学核心期刊白名单确定性匹配与检索结果过滤工具（P1 阶段专用）。

为什么必须用脚本而非大模型心算「包含匹配」：
白名单中含有双字刊名《法学》《法理》。若使用子串包含匹配，任何含“法学”二字的非核心刊物
（如《时代法学》《青年法学》《某某学院学报（法学版）》）都会误命中《法学》。
本脚本读取 references/journal-whitelist.json 与 references/foreign-journal-whitelist.json，
执行书名号/卷期后缀剥离与别名映射后的**精确集合匹配**，同时自动剔除硕博学位论文、报纸与
会议论文，并标注完整多体系标签。

法域隔离（`--region`）：
  CN（默认）  大陆 CLSCI / CSSCI / 北大核心，读取 journal-whitelist.json，行为与旧版完全一致；
  TW          台湾 TSSCI 法律学门，读取 foreign-journal-whitelist.json 的 TW 目录；
  DE / JP / US 德 / 日 / 美核心期刊，读取同名 JSON 的对应目录；
  ALL         逐个法域独立尝试，仅在恰好命中单一法域时报该法域，多法域同时命中视为歧义。

硬约束：
  * 严禁子串包含匹配（防德国 AG / CR / DB / WM / JZ、美国 HLR / YLJ / IDEA 误命中）；
  * 严禁跨法域混配（日本『法學』不得与大陆《法学》混同）；
  * 台湾期刊自动剥离“国立/國立/中央”并规范化为《中国法学》体例刊名。

用法::

    # 1) 单刊或多刊查询（默认大陆法域，输出格式与旧版一致）
    python journal_filter.py --check "法学" "时代法学" "法律科学(西北政法大学学报)" "政法论丛"

    # 2) 按法域查询
    python journal_filter.py --region TW --check "台大法学论丛" "國立臺灣大學法學論叢"
    python journal_filter.py --region DE --check "ZStW" "JZ" "AG"
    python journal_filter.py --region ALL --check "法学" "法學"

    # 3) 过滤 cnki-mcp 导出的 JSON 或知网网页导出的 RefWorks/GB-T 7714(.txt) / CSV(.csv)
    python journal_filter.py --input raw_results.json --output filtered.json --markdown table.md
    python journal_filter.py --region JP --input jstage_export.csv --budget-check
"""
from __future__ import annotations

import argparse
import csv
import datetime
import io
import json
import pathlib
import re
import sys

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_WHITELIST = SKILL_ROOT / "references" / "journal-whitelist.json"
DEFAULT_FOREIGN_WHITELIST = SKILL_ROOT / "references" / "foreign-journal-whitelist.json"

REGIONS = ("CN", "TW", "DE", "JP", "US", "ALL")

# 稿件配比参考值（本项目比较法稿件的参考区间，不是刊物要求，也不是放行条件）
BUDGET_REFERENCE = {
    "total": (15, 20),
    "CN": (10, 14),
    "foreign_de_jp_us": (3, 5),
}

ISSUE_SUFFIX = re.compile(
    r"(?:\s*[\(（]?\d{4}\s*年?\s*第?\s*[\d期卷辑总\-—]+[\)）]?$"
    r"|\s*第\s*[\d一二三四五六七八九十百]+\s*[卷辑期].*$)"
)

# 域外刊名的卷期/年份后缀（比中文更宽松：第54卷第2期、2025年、（2025）、Vol.56、No.1）
FOREIGN_ISSUE_SUFFIX = re.compile(
    r"(?:"
    r"\s*第\s*[\d一二三四五六七八九十百]+\s*[卷期辑]"
    r"|\s*[\(（]\s*\d{4}\s*[\)）]"
    r"|\s*\d{4}\s*年"
    r"|\s*Vol\.?\s*\d+"
    r"|\s*No\.?\s*\d+"
    r"|\s*pp?\.\s*[\d\-]+"
    r")+\s*$",
    re.I,
)

TW_FORBIDDEN_PREFIX = re.compile(r"^(?:国立|國立|中央)\s*")
TW_FORBIDDEN_TERMS = ("国立", "國立", "中央")


# --------------------------------------------------------------------------------------
# 通用：白名单读取
# --------------------------------------------------------------------------------------
def load_whitelist(path: pathlib.Path = DEFAULT_WHITELIST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_foreign_whitelist(path: pathlib.Path = DEFAULT_FOREIGN_WHITELIST) -> dict:
    """读取域外期刊白名单。

    该文件的 aliases 中存在仅大小写不同的冗余键（如 ZFA / ZfA），Python 标准 json
    会保留两者；本函数不做删除，交由索引层按 casefold 折叠处理（折叠后指向同刊即无歧义）。
    """
    return json.loads(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------
# 大陆（CN）匹配层——与旧版逻辑保持一致
# --------------------------------------------------------------------------------------
def normalize_journal_name(raw: str, aliases: dict[str, str]) -> str:
    s = (raw or "").strip()
    s = s.strip("《》〈〉<>\"'“”‘’ ")
    s = re.sub(r"\s+", " ", s)
    if s in aliases:
        return aliases[s]
    s_no_issue = ISSUE_SUFFIX.sub("", s).strip()
    if s_no_issue in aliases:
        return aliases[s_no_issue]
    # 统一圆括号为全角后再查一次别名
    s_fw = s_no_issue.replace("(", "（").replace(")", "）")
    if s_fw in aliases:
        return aliases[s_fw]
    # 若形如「××（××大学学报）」且主刊名在三体系内，由 match_journal 二次判定
    return s_fw


def match_journal(raw_journal: str, wl: dict) -> tuple[str, list[str]]:
    """返回 (规范化刊名, 命中的体系标签列表)。未命中则体系列表为空。"""
    aliases: dict[str, str] = wl.get("aliases", {})
    systems: dict[str, list[str]] = wl.get("systems", {})
    norm = normalize_journal_name(raw_journal, aliases)
    if not norm:
        return "", []

    # 大小写不敏感精确匹配（兼容英文刊 China Legal Science 等）
    lower_map: dict[str, str] = {}
    sys_sets: dict[str, set[str]] = {}
    for sys_name, journals in systems.items():
        s_set = set()
        for j in journals:
            s_set.add(j.lower())
            lower_map[j.lower()] = j
        sys_sets[sys_name] = s_set

    candidates = [norm]
    # 兼容知网偶发附带的「（××大学学报）」副名，但不放开「（法学版）」以免误中普通高校学报法学版
    m_univ = re.match(r"^(.+?)（[^）]*大学学报）$", norm)
    if m_univ:
        candidates.append(m_univ.group(1).strip())

    for cand in candidates:
        cl = cand.lower()
        tags = [sys_name for sys_name in ("CLSCI", "CSSCI", "北大核心") if cl in sys_sets.get(sys_name, set())]
        if tags:
            return lower_map.get(cl, cand), tags

    return norm, []


# --------------------------------------------------------------------------------------
# 域外匹配层：严格法域隔离的精确集合匹配
# --------------------------------------------------------------------------------------
def normalize_foreign_name(raw: str) -> str:
    """去书名号/引号/首尾空白、压缩空格、剥离卷期年份后缀。不做任何子串处理。"""
    s = (raw or "").strip()
    s = s.strip("《》〈〉<>\"'“”‘’「」『』.,;，；。")
    s = re.sub(r"\s+", " ", s).strip()
    s = FOREIGN_ISSUE_SUFFIX.sub("", s).strip()
    s = s.strip("《》〈〉\"'“”‘’「」『』.,;，；。").strip()
    return s


def strip_tw_forbidden_prefix(name: str) -> tuple[str, bool]:
    """台湾刊名/机构名剥离「国立/國立/中央」，返回 (剥离后名称, 是否命中禁用词)。"""
    hit = any(t in name for t in TW_FORBIDDEN_TERMS)
    stripped = TW_FORBIDDEN_PREFIX.sub("", name).strip()
    return (stripped or name), hit


def build_foreign_index(region_body: dict) -> dict:
    """为单一法域构建大小写折叠后的精确查找索引（name / alias / abbrev 三张表）。

    三张表均记录「折叠键 -> 目标刊名集合」，集合大小 >1 说明存在歧义，命中时报冲突而非猜测。
    """
    name_map: dict[str, set[str]] = {}
    abbrev_map: dict[str, set[str]] = {}
    abbrev_compact: dict[str, set[str]] = {}
    meta: dict[str, dict] = {}

    for j in region_body.get("journals", []):
        name = (j.get("name") or "").strip()
        if not name:
            continue
        meta[name] = j
        name_map.setdefault(name.casefold(), set()).add(name)
        abbrev = (j.get("abbrev") or "").strip()
        if abbrev:
            abbrev_map.setdefault(abbrev.casefold(), set()).add(name)
            abbrev_map.setdefault(abbrev.casefold().rstrip(".").strip(), set()).add(name)
            # 紧凑形式：去句点与空格，兼容 Harv.L.Rev. / Harv. L. Rev. 等同写差异（仍为整串精确比对）
            abbrev_compact.setdefault(re.sub(r"[.\s]", "", abbrev).casefold(), set()).add(name)

    alias_map: dict[str, set[str]] = {}
    for al, target in (region_body.get("aliases") or {}).items():
        al = (al or "").strip()
        target = (target or "").strip()
        if not al or not target:
            continue
        # 别名目标必须真实存在，否则忽略该别名（不凭空造刊）
        if target not in meta:
            continue
        alias_map.setdefault(al.casefold(), set()).add(target)

    return {
        "name": name_map,
        "abbrev": abbrev_map,
        "abbrev_compact": abbrev_compact,
        "alias": alias_map,
        "meta": meta,
    }


def match_foreign_in_region(raw: str, region: str, idx: dict) -> dict:
    """在单一法域内做精确匹配。返回 dict（命中含 canonical/type/group/system/matched_by）。"""
    norm = normalize_foreign_name(raw)
    if not norm:
        return {"region": region, "matched": False, "reason": "空刊名"}

    candidates: list[tuple[str, str]] = []  # (候选名, 匹配方式)
    base = norm
    forbidden_hit = False
    if region == "TW":
        base, forbidden_hit = strip_tw_forbidden_prefix(norm)
        candidates.append((base, "name-direct"))
        if base != norm:
            candidates.append((norm, "name-direct"))
    else:
        candidates.append((norm, "name-direct"))

    for cand, how in candidates:
        cf = cand.casefold()
        lookups = [
            ("alias", cf),
            ("name", cf),
            ("abbrev", cf),
            ("abbrev", cf.rstrip(".").strip()),
            ("abbrev_compact", re.sub(r"[.\s]", "", cand).casefold()),
        ]
        for table, key in lookups:
            hits = idx.get(table, {}).get(key)
            if not hits:
                continue
            if len(hits) > 1:
                return {
                    "region": region,
                    "matched": False,
                    "conflict": True,
                    "reason": f"{table} 折叠键「{cand}」命中多刊：{sorted(hits)}",
                }
            canon = next(iter(hits))
            j = idx["meta"][canon]
            return {
                "region": region,
                "matched": True,
                "canonical": canon,
                "type": j.get("type", ""),
                "group": j.get("group", ""),
                "abbrev": j.get("abbrev", ""),
                "system": idx.get("system", ""),
                "matched_by": f"{table}:{how}",
                "forbidden_term_hit": forbidden_hit,
                "input": norm,
            }

    return {
        "region": region,
        "matched": False,
        "forbidden_term_hit": forbidden_hit,
        "input": norm,
        "reason": "该法域目录内无精确匹配",
    }


def match_foreign(raw: str, region: str, fwl: dict, cn_wl: dict | None = None) -> dict:
    """按法域匹配；ALL 时逐法域独立尝试（含大陆），多法域命中视为歧义。"""
    regions = fwl.get("regions", {})
    if region == "ALL":
        results = []
        if cn_wl:
            canon, tags = match_journal(raw, cn_wl)
            if tags:
                results.append(
                    {
                        "region": "CN",
                        "matched": True,
                        "canonical": canon,
                        "type": " / ".join(tags),
                        "group": "",
                        "abbrev": "",
                        "system": "CLSCI/CSSCI/北大核心",
                        "matched_by": "cn-whitelist",
                        "forbidden_term_hit": False,
                        "input": raw,
                    }
                )
        for rg in ("TW", "DE", "JP", "US"):
            idx = build_foreign_index(regions[rg])
            idx["system"] = regions[rg].get("system", "")
            r = match_foreign_in_region(raw, rg, idx)
            if r.get("matched"):
                results.append(r)
        if len(results) == 1:
            return results[0]
        if len(results) > 1:
            return {
                "region": "ALL",
                "matched": False,
                "conflict": True,
                "reason": "跨法域多命中，禁止混配：" + "、".join(f"{r['region']}:{r['canonical']}" for r in results),
            }
        return {"region": "ALL", "matched": False, "reason": "各法域目录内均无精确匹配"}

    body = regions.get(region)
    if not body:
        return {"region": region, "matched": False, "reason": f"白名单无 {region} 法域目录"}
    idx = build_foreign_index(body)
    idx["system"] = body.get("system", "")
    return match_foreign_in_region(raw, region, idx)


# --------------------------------------------------------------------------------------
# 文献类型 / 同行评审状态
# --------------------------------------------------------------------------------------
def classify_doc_kind(item: dict) -> str:
    """归类文献类型（Article / Note / Comment / 判例评释 / 工作论文 / 未知）。"""
    raw = " ".join(
        str(item.get(k) or "")
        for k in ("document_type", "type", "db", "genre", "article_type", "文献类型")
    )
    low = raw.lower()
    if re.search(r"判例评释|判决评释|评释|案例评析|case ?note|anmerkung", low):
        return "判例评释"
    if re.search(r"工作论文|working ?paper|preprint|讨论稿|discussion ?paper", low):
        return "工作论文"
    if re.search(r"\bnote\b|札记|短评", low):
        return "Note"
    if re.search(r"\bcomment\b|评论文章", low):
        return "Comment"
    if re.search(r"期刊|论文|article|journal|杂志", low):
        return "Article"
    return "未知"


def peer_review_status(region: str, jtype: str) -> str:
    """同行评审状态。凡白名单未明确标注者一律记「未知」，不做推测美化。"""
    t = (jtype or "").strip()
    if not t:
        return "未知"
    if re.search(r"实务期刊|商业综合志|商业志|报纸", t):
        return "非同行评审（实务/商业刊物）"
    if re.search(r"TSSCI|核心|学术期刊|旗舰法律评论", t):
        return "未知（名单标注为学术类，评审制度未核实）"
    return "未知"


NON_ARTICLE_PAT = re.compile(
    r"法律|法规|条例|司法解释|决定|判决|裁定|案例|裁判|法条|statute|regulation|case|judgment",
    re.I,
)


def is_non_article(item: dict) -> bool:
    """法条、裁判等非学术文献不参与期刊配比计数（避免凑数）。"""
    kind = classify_doc_kind(item)
    if kind in ("判例评释",):
        return False  # 判例评释属学术文献
    blob = " ".join(str(item.get(k) or "") for k in ("document_type", "type", "source_type", "文献类型"))
    if kind in ("Article", "Note", "Comment", "工作论文"):
        return False
    return bool(NON_ARTICLE_PAT.search(blob))


def dedupe_key(item: dict, region: str) -> str:
    """去重键：优先 DOI，其次（规范化题名 + 刊名 + 年份）。同一论文不同载体只算一篇。"""
    doi = str(item.get("doi") or item.get("DOI") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    title = re.sub(r"\s+", "", str(item.get("title") or "")).casefold()
    journal = str(item.get("canonical_journal") or item.get("journal") or "").casefold()
    year = str(item.get("year") or "")[:4]
    return f"{region}|{title}|{journal}|{year}"


# --------------------------------------------------------------------------------------
# 排除规则（学位/报纸/会议）
# --------------------------------------------------------------------------------------
def is_excluded_doc(item: dict, wl: dict) -> tuple[bool, str]:
    """检测是否为永不收录的学位论文、报纸或会议论文。"""
    bad_words: list[str] = wl.get("excluded_doc_keywords", [])
    doc_type = str(item.get("document_type") or item.get("type") or item.get("db") or "")
    source = str(item.get("journal") or item.get("source") or item.get("publicationTitle") or "")
    url = str(item.get("url") or item.get("link") or "")

    if any(k in doc_type for k in bad_words):
        return True, f"文献类型排除({doc_type})"
    if re.search(r"硕|博|学位论文|报纸|会议|dissertation|thesis|newspaper|conference", doc_type, re.I):
        return True, f"文献类型排除({doc_type})"
    if re.search(r"大学$|研究院$|党校$|报$", source) and "学报" not in source and "评论" not in source:
        if source.endswith("报"):
            return True, f"疑似报纸({source})"
        return True, f"疑似学位授予单位({source})"
    if any(seg in url.lower() for seg in ("cdmd", "cmfd", "cdfd", "ccnd", "cpfd")):
        return True, "知网库代码属硕博/报纸/会议库"
    return False, ""


def rolling_five_year_window(today: datetime.date | None = None) -> tuple[int, int]:
    cur = (today or datetime.date.today()).year
    return cur - 5, cur


# --------------------------------------------------------------------------------------
# 输入解析（知网 JSON / RefWorks / GB-T 7714 / CSV / TSV）
# --------------------------------------------------------------------------------------
def _parse_refworks_txt(raw_text: str) -> list[dict]:
    """解析知网网页导出的 RefWorks 格式（RT/T1/A1/JF/YR/OP/LK 等字段）。"""
    items: list[dict] = []
    cur: dict = {}

    def flush() -> None:
        nonlocal cur
        if cur.get("title"):
            items.append(cur)
        cur = {}

    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            flush()
            continue
        m = re.match(r"^([A-Z0-9]{2})\s+(.*)$", s)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "RT":
            if cur:
                flush()
            cur["document_type"] = val
        elif tag in ("T1", "TI"):
            cur["title"] = val
        elif tag in ("A1", "AU"):
            authors = cur.setdefault("authors", [])
            for part in re.split(r"[;；、,，]", val):
                if part.strip():
                    authors.append(part.strip())
        elif tag in ("JF", "JO", "T2"):
            cur["journal"] = val
        elif tag in ("YR", "PY"):
            cur["year"] = val[:4]
        elif tag in ("LK", "UR"):
            cur["url"] = val
    flush()
    return items


def _parse_gbt7714_txt(raw_text: str) -> list[dict]:
    """解析知网网页导出的 GB/T 7714 参考文献纯文本行。"""
    type_map = {"J": "期刊", "D": "学位论文", "N": "报纸", "C": "会议论文", "M": "专著"}
    items: list[dict] = []
    pat = re.compile(
        r"^(?:\[\d+\]\s*)?(?P<authors>[^.。]+?)[.。]\s*"
        r"(?P<title>.+?)\s*\[(?P<dtype>[A-Z]+)(?:/[A-Z]+)?\][.。]\s*"
        r"(?P<journal>[^,，.。]+?)[,，]\s*(?P<year>\d{4})"
    )
    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            continue
        m = pat.match(s)
        if not m:
            continue
        dtype_code = m.group("dtype").upper()
        authors = [a.strip() for a in re.split(r"[,，、;；]", m.group("authors")) if a.strip()]
        items.append(
            {
                "title": m.group("title").strip(),
                "authors": authors,
                "journal": m.group("journal").strip(),
                "year": m.group("year"),
                "document_type": type_map.get(dtype_code, dtype_code),
                "url": "",
            }
        )
    return items


def _parse_delimited_table(raw_text: str, delimiter: str) -> list[dict]:
    """解析知网 / J-STAGE / OpenAlex 等导出的 CSV / TSV 表格（自动识别常见中英文列名）。"""
    reader = csv.DictReader(io.StringIO(raw_text), delimiter=delimiter)
    items: list[dict] = []
    for row in reader:
        norm_row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}

        def pick(*keys: str) -> str:
            for k in keys:
                if norm_row.get(k.lower()):
                    return norm_row[k.lower()]
            return ""

        title = pick("title", "题名", "篇名", "标题", "article title")
        if not title:
            continue
        author_raw = pick("author", "authors", "作者", "第一作者")
        authors = [a.strip() for a in re.split(r"[;；、,，]", author_raw) if a.strip()]
        journal = pick("journal", "source", "publicationtitle", "来源", "期刊", "文献来源", "刊名")
        date_val = pick("year", "date", "发表时间", "年份", "出版年", "年", "publication year")
        m_yr = re.search(r"(19|20)\d{2}", date_val)
        year = m_yr.group(0) if m_yr else date_val[:4]
        dtype = pick("document_type", "type", "db", "文献类型", "来源库", "数据库")
        url = pick("url", "link", "链接", "网址", "doi", "DOI")
        item = {
            "title": title,
            "authors": authors,
            "journal": journal,
            "year": year,
            "document_type": dtype,
            "url": url,
        }
        doi = pick("doi")
        if doi:
            item["doi"] = doi
        items.append(item)
    return items


def load_input_items(path: pathlib.Path) -> list[dict]:
    """自动识别 JSON / CSV / TSV / 知网 RefWorks 或 GB/T 7714 导出的 TXT 文献列表。"""
    raw_text = path.read_text(encoding="utf-8-sig")
    suffix = path.suffix.lower()

    if suffix == ".json":
        raw_data = json.loads(raw_text)
        return raw_data if isinstance(raw_data, list) else (raw_data.get("results") or raw_data.get("items") or [])
    if suffix == ".csv":
        return _parse_delimited_table(raw_text, ",")
    if suffix == ".tsv":
        return _parse_delimited_table(raw_text, "\t")

    # .txt 或其他扩展名：依次尝试 JSON → RefWorks → GB/T 7714 → 制表符表格
    stripped = raw_text.lstrip()
    if stripped.startswith(("[", "{")):
        raw_data = json.loads(raw_text)
        return raw_data if isinstance(raw_data, list) else (raw_data.get("results") or raw_data.get("items") or [])
    if re.search(r"(?m)^(?:RT|T1)\s+", raw_text):
        return _parse_refworks_txt(raw_text)
    gbt = _parse_gbt7714_txt(raw_text)
    if gbt:
        return gbt
    if "\t" in raw_text:
        return _parse_delimited_table(raw_text, "\t")
    return []


# --------------------------------------------------------------------------------------
# 配比体检
# --------------------------------------------------------------------------------------
def budget_check(items: list[dict], fwl: dict, cn_wl: dict, allow_non_whitelist: bool) -> int:
    """按去重后的学术文献统计配比，并核对参考区间（仅供参考，不作为放行条件，恒返回 0）。"""
    buckets: dict[str, dict[str, dict]] = {}
    for item in items:
        if is_non_article(item):
            continue
        raw_j = str(item.get("journal") or item.get("source") or item.get("publicationTitle") or "")
        region = ""
        canon = ""
        metas: dict = {}

        cn_canon, cn_tags = match_journal(raw_j, cn_wl)
        if cn_tags:
            region, canon = "CN", cn_canon
            metas = {"type": " / ".join(cn_tags), "system": "CLSCI/CSSCI/北大核心"}
        else:
            for rg in ("TW", "DE", "JP", "US"):
                body = fwl.get("regions", {}).get(rg)
                if not body:
                    continue
                idx = build_foreign_index(body)
                idx["system"] = body.get("system", "")
                r = match_foreign_in_region(raw_j, rg, idx)
                if r.get("matched"):
                    region, canon = rg, r["canonical"]
                    metas = {"type": r.get("type", ""), "system": r.get("system", "")}
                    break
        if not region:
            if not allow_non_whitelist:
                continue
            region, canon = "非名单", cn_canon or raw_j
            metas = {"type": "未收录", "system": "-"}

        key = dedupe_key(item, region)
        bucket = buckets.setdefault(region, {})
        if key not in bucket:
            enriched = dict(item)
            enriched["_kind"] = classify_doc_kind(item)
            enriched["_pr"] = peer_review_status(region, metas.get("type", ""))
            enriched["canonical_journal"] = canon
            bucket[key] = enriched

    counts = {rg: len(v) for rg, v in buckets.items()}
    total = sum(counts.values())
    foreign = sum(counts.get(rg, 0) for rg in ("DE", "JP", "US"))

    print("=" * 66)
    print("文献配比体检（参考值，非刊物要求，也不作为放行条件）")
    print("=" * 66)
    print(f"  去重后学术文献总数：{total} 篇")
    for rg in ("CN", "TW", "DE", "JP", "US", "非名单"):
        if counts.get(rg):
            kinds: dict[str, int] = {}
            prs: dict[str, int] = {}
            for it in buckets[rg].values():
                kinds[it["_kind"]] = kinds.get(it["_kind"], 0) + 1
                prs[it["_pr"]] = prs.get(it["_pr"], 0) + 1
            print(f"    {rg:<4} {counts[rg]:>3} 篇 | 类型 {kinds} | 评审状态 {prs}")
    print(f"  其中德/日/美外文期刊：{foreign} 篇（台湾单列，不计入外文三项）")

    lo, hi = BUDGET_REFERENCE["total"]
    clo, chi = BUDGET_REFERENCE["CN"]
    flo, fhi = BUDGET_REFERENCE["foreign_de_jp_us"]
    cn_n = counts.get("CN", 0)
    print()
    print(f"  参考区间核对：总数 {lo}-{hi}（实际 {total}）｜大陆核心 {clo}-{chi}（实际 {cn_n}）"
          f"｜德日美 {flo}-{fhi}（实际 {foreign}）")
    hints: list[str] = []
    if not (lo <= total <= hi):
        hints.append(f"总文献数 {total} 不在 {lo}-{hi} 参考区间，请按实际选题需要判断是否补检")
    if not (clo <= cn_n <= chi):
        hints.append(f"大陆核心 {cn_n} 篇不在 {clo}-{chi} 参考区间")
    if not (flo <= foreign <= fhi):
        hints.append(f"德/日/美外文 {foreign} 篇不在 {flo}-{fhi} 参考区间（台湾 TSSCI 另计）")
    if hints:
        print("  提示：")
        for h in hints:
            print(f"    - {h}")
        print("  说明：以上仅为比较法稿件的配比参考，不构成投稿要求，也不会阻断流程。")
    else:
        print("  结论：各项均落在参考区间内。")

    print()
    print("  目录自检（以本机白名单文件实际条目为准）：")
    cn_all = set()
    for lst in cn_wl.get("systems", {}).values():
        cn_all.update(lst)
    print(f"    大陆三体系并集：{len(cn_all)} 刊（CLSCI {len(cn_wl.get('systems', {}).get('CLSCI', []))} / "
          f"CSSCI {len(cn_wl.get('systems', {}).get('CSSCI', []))} / "
          f"北大核心 {len(cn_wl.get('systems', {}).get('北大核心', []))}）")
    for rg, body in fwl.get("regions", {}).items():
        print(f"    {rg}: {len(body.get('journals', []))} 刊（system={body.get('system', '-')}）")
    print()
    print("  去重口径：优先 DOI；无 DOI 时按「规范化题名＋刊名＋年份」；法条、裁判与同一论文的不同载体不重复计数。")
    return 0


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="法学核心期刊白名单精确匹配与检索过滤（支持法域隔离）")
    ap.add_argument("--whitelist", default=str(DEFAULT_WHITELIST), help="大陆白名单 JSON 路径")
    ap.add_argument("--foreign-whitelist", default=str(DEFAULT_FOREIGN_WHITELIST), help="域外白名单 JSON 路径")
    ap.add_argument("--region", default="CN", choices=REGIONS, help="法域：CN（默认）/TW/DE/JP/US/ALL")
    ap.add_argument("--check", nargs="*", help="直接测试一个或多个刊名是否命中白名单")
    ap.add_argument("--years", action="store_true", help="输出按当前系统年份滚动计算的五年窗口（year_from, year_to）")
    ap.add_argument("--input", help="待过滤的文献文件（支持 JSON、知网网页导出的 RefWorks/GB-T 7714 TXT 及 CSV/TSV）")
    ap.add_argument("--output", help="过滤后保留条目的 JSON 输出路径")
    ap.add_argument("--markdown", help="可选：同时导出供 plan/literature-search.md 使用的候选 Markdown 表格")
    ap.add_argument("--allow-non-whitelist", action="store_true", help="P1 第三轮放宽模式：仅排除学位/报纸/会议，不强制白名单")
    ap.add_argument("--budget-check", action="store_true", help="按去重后的学术文献输出配比体检（含大陆/台湾/德日美分区计数）")
    a = ap.parse_args()

    cn_wl = load_whitelist(pathlib.Path(a.whitelist))
    fwl: dict = {"regions": {}}
    if a.region != "CN" or a.budget_check:
        fp = pathlib.Path(a.foreign_whitelist)
        if fp.is_file():
            fwl = load_foreign_whitelist(fp)
        elif a.region != "CN":
            print(f"[阻断] 未找到域外白名单：{fp}。请确认 references/foreign-journal-whitelist.json 存在。")
            return 2
        else:
            print(f"[提示] 未找到域外白名单 {fp}，配比体检将仅统计大陆部分。")

    if a.years:
        yf, yt = rolling_five_year_window()
        print(json.dumps({"year_from": yf, "year_to": yt}, ensure_ascii=False))
        if not a.check and not a.input and not a.budget_check:
            return 0

    if a.check:
        for raw in a.check:
            if a.region == "CN":
                canon, tags = match_journal(raw, cn_wl)
                status = " / ".join(tags) if tags else "✗ 非白名单"
                print(f"{raw} -> 规范名:「{canon}」 | 体系: {status}")
            else:
                r = match_foreign(raw, a.region, fwl, cn_wl)
                if r.get("matched"):
                    warn = ""
                    if r.get("forbidden_term_hit"):
                        warn = "  [需去除“国立/國立/中央”字样]"
                    print(
                        f"{raw} -> 规范名:「{r['canonical']}」 | 法域: {r['region']} | "
                        f"类型: {r.get('type') or '未知'} | 体系: {r.get('system') or '-'}{warn}"
                    )
                else:
                    print(f"{raw} -> ✗ 未命中（法域 {a.region}）：{r.get('reason', '')}")
        if not a.input and not a.budget_check:
            return 0

    if not a.input:
        if a.budget_check:
            return budget_check([], fwl, cn_wl, a.allow_non_whitelist)
        all_union = set()
        for lst in cn_wl["systems"].values():
            all_union.update(lst)
        yf, yt = rolling_five_year_window()
        print(
            f"白名单加载成功：CLSCI {len(cn_wl['systems']['CLSCI'])} 刊 / "
            f"CSSCI(含扩展与集刊) {len(cn_wl['systems']['CSSCI'])} 刊 / "
            f"北大核心 {len(cn_wl['systems']['北大核心'])} 刊 / "
            f"三体系并集 {len(all_union)} 刊 | 当前滚动五年窗口：{yf}-{yt}"
        )
        if fwl.get("regions"):
            parts = [f"{rg} {len(b.get('journals', []))} 刊" for rg, b in fwl["regions"].items()]
            print("域外白名单： " + " / ".join(parts))
        return 0

    items = load_input_items(pathlib.Path(a.input))
    if a.budget_check:
        budget_check(items, fwl, cn_wl, a.allow_non_whitelist)

    kept = []
    rejected = []
    for item in items:
        excl, reason = is_excluded_doc(item, cn_wl)
        if excl:
            rejected.append({"item": item, "reason": reason})
            continue
        raw_j = str(item.get("journal") or item.get("source") or item.get("publicationTitle") or "")
        enriched = dict(item)
        if a.region == "CN":
            canon, tags = match_journal(raw_j, cn_wl)
            if not tags and not a.allow_non_whitelist:
                rejected.append({"item": item, "reason": f"非白名单期刊({raw_j})"})
                continue
            enriched["canonical_journal"] = canon or raw_j
            enriched["systems"] = tags
            enriched["region"] = "CN"
            jtype_for_pr = " / ".join(tags)
        else:
            r = match_foreign(raw_j, a.region, fwl, cn_wl)
            if not r.get("matched") and not a.allow_non_whitelist:
                rejected.append({"item": item, "reason": f"非法域白名单期刊({raw_j})：{r.get('reason', '')}"})
                continue
            enriched["canonical_journal"] = r.get("canonical") or raw_j
            enriched["systems"] = [r.get("system")] if r.get("system") else []
            enriched["region"] = r.get("region") or a.region
            jtype_for_pr = r.get("type") or " ".join(enriched.get("systems") or [])
            if r.get("forbidden_term_hit"):
                enriched["citation_warning"] = "刊名需去除“国立/國立/中央”字样"
        enriched["doc_kind"] = classify_doc_kind(item)
        enriched["peer_review"] = peer_review_status(enriched["region"], jtype_for_pr)
        kept.append(enriched)

    print(f"输入 {len(items)} 条 -> 入选候选 {len(kept)} 条，排除 {len(rejected)} 条（阈值核查：{'≥8 达标' if len(kept) >= 8 else '<8 需进入下一轮放宽'}）")

    if a.output:
        out_p = pathlib.Path(a.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")

    if a.markdown:
        lines = [
            "| # | 题名 | 作者 | 期刊 | 年份 | 法域 | 文献类型 | 同行评审状态 | 体系 | 链接 | 入选/排除 |",
            "|---|------|------|------|------|------|----------|--------------|------|------|-----------|",
        ]
        for idx, it in enumerate(kept, 1):
            title = str(it.get("title") or "").replace("|", "｜")
            raw_auth = it.get("author") or it.get("authors") or ""
            if isinstance(raw_auth, list):
                author = "、".join(str(x).strip() for x in raw_auth if str(x).strip()).replace("|", "｜")
            else:
                author = str(raw_auth).replace("|", "｜")
            journal = str(it.get("canonical_journal") or it.get("journal") or "")
            year = str(it.get("year") or it.get("date") or "")[:4]
            sys_str = " / ".join(it.get("systems") or ["非白名单法学刊"])
            url = str(it.get("url") or it.get("link") or "")
            prefix = "" if it.get("region") == "CN" else f"{it.get('region')}-"
            lines.append(
                f"| {prefix}D{idx:02d} | {title} | {author} | {journal} | {year} | {it.get('region', 'CN')} | "
                f"{it.get('doc_kind', '未知')} | {it.get('peer_review', '未知')} | {sys_str} | {url} | 待确认 |"
            )
        md_p = pathlib.Path(a.markdown)
        md_p.parent.mkdir(parents=True, exist_ok=True)
        md_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
