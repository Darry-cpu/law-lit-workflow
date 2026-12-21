# -*- coding: utf-8 -*-
"""法学三体系核心期刊白名单确定性匹配与检索结果过滤工具（P1 阶段专用）。

为什么必须用脚本而非大模型心算「包含匹配」：
白名单中含有双字刊名《法学》《法理》。若使用子串包含匹配，任何含“法学”二字的非核心刊物
（如《时代法学》《青年法学》《某某学院学报（法学版）》）都会误命中《法学》。
本脚本读取 references/journal-whitelist.json，执行书名号/卷期后缀剥离与别名映射后的
**精确集合匹配**，同时自动剔除硕博学位论文、报纸与会议论文，并标注完整多体系标签。

用法::

    # 1) 单刊或多刊查询
    python journal_filter.py --check "法学" "时代法学" "法律科学(西北政法大学学报)" "政法论丛"

    # 2) 过滤 cnki-mcp 导出的 JSON 或知网网页导出的 RefWorks/GB-T 7714(.txt) / CSV(.csv)
    python journal_filter.py --input raw_results.json --output filtered.json --markdown table.md
    python journal_filter.py --input cnki_refworks.txt --markdown table.md
    python journal_filter.py --input cnki_export.csv --markdown table.md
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

ISSUE_SUFFIX = re.compile(
    r"(?:\s*[\(（]?\d{4}\s*年?\s*第?\s*[\d期卷辑总\-—]+[\)）]?$"
    r"|\s*第\s*[\d一二三四五六七八九十百]+\s*[卷辑期].*$)"
)


def load_whitelist(path: pathlib.Path = DEFAULT_WHITELIST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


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
    """解析知网导出的 CSV / TSV 表格（自动识别常见中文/英文列名）。"""
    reader = csv.DictReader(io.StringIO(raw_text), delimiter=delimiter)
    items: list[dict] = []
    for row in reader:
        norm_row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}

        def pick(*keys: str) -> str:
            for k in keys:
                if norm_row.get(k.lower()):
                    return norm_row[k.lower()]
            return ""

        title = pick("title", "题名", "篇名", "标题")
        if not title:
            continue
        author_raw = pick("author", "authors", "作者", "第一作者")
        authors = [a.strip() for a in re.split(r"[;；、,，]", author_raw) if a.strip()]
        journal = pick("journal", "source", "publicationtitle", "来源", "期刊", "文献来源")
        date_val = pick("year", "date", "发表时间", "年份", "出版年", "年")
        m_yr = re.search(r"(19|20)\d{2}", date_val)
        year = m_yr.group(0) if m_yr else date_val[:4]
        dtype = pick("document_type", "type", "db", "文献类型", "来源库", "数据库")
        url = pick("url", "link", "链接", "网址")
        items.append(
            {
                "title": title,
                "authors": authors,
                "journal": journal,
                "year": year,
                "document_type": dtype,
                "url": url,
            }
        )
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


def main() -> int:
    ap = argparse.ArgumentParser(description="法学核心期刊白名单精确匹配与检索过滤")
    ap.add_argument("--whitelist", default=str(DEFAULT_WHITELIST), help="白名单 JSON 路径")
    ap.add_argument("--check", nargs="*", help="直接测试一个或多个刊名是否命中白名单")
    ap.add_argument("--years", action="store_true", help="输出按当前系统年份滚动计算的五年窗口（year_from, year_to）")
    ap.add_argument("--input", help="待过滤的文献文件（支持 cnki-mcp JSON、知网网页导出的 RefWorks/GB-T 7714 TXT 及 CSV/TSV）")
    ap.add_argument("--output", help="过滤后保留条目的 JSON 输出路径")
    ap.add_argument("--markdown", help="可选：同时导出供 plan/literature-search.md 使用的候选 Markdown 表格")
    ap.add_argument("--allow-non-whitelist", action="store_true", help="P1 第三轮放宽模式：仅排除学位/报纸/会议，不强制白名单")
    a = ap.parse_args()

    wl = load_whitelist(pathlib.Path(a.whitelist))

    if a.years:
        yf, yt = rolling_five_year_window()
        print(json.dumps({"year_from": yf, "year_to": yt}, ensure_ascii=False))
        if not a.check and not a.input:
            return 0

    if a.check:
        for raw in a.check:
            canon, tags = match_journal(raw, wl)
            status = " / ".join(tags) if tags else "✗ 非白名单"
            print(f"{raw} -> 规范名:「{canon}」 | 体系: {status}")
        if not a.input:
            return 0

    if not a.input:
        all_union = set()
        for lst in wl["systems"].values():
            all_union.update(lst)
        yf, yt = rolling_five_year_window()
        print(
            f"白名单加载成功：CLSCI {len(wl['systems']['CLSCI'])} 刊 / "
            f"CSSCI(含扩展与集刊) {len(wl['systems']['CSSCI'])} 刊 / "
            f"北大核心 {len(wl['systems']['北大核心'])} 刊 / "
            f"三体系并集 {len(all_union)} 刊 | 当前滚动五年窗口：{yf}-{yt}"
        )
        return 0

    items = load_input_items(pathlib.Path(a.input))

    kept = []
    rejected = []
    for item in items:
        excl, reason = is_excluded_doc(item, wl)
        if excl:
            rejected.append({"item": item, "reason": reason})
            continue
        raw_j = str(item.get("journal") or item.get("source") or item.get("publicationTitle") or "")
        canon, tags = match_journal(raw_j, wl)
        if not tags and not a.allow_non_whitelist:
            rejected.append({"item": item, "reason": f"非白名单期刊({raw_j})"})
            continue
        enriched = dict(item)
        enriched["canonical_journal"] = canon or raw_j
        enriched["systems"] = tags
        kept.append(enriched)

    print(f"输入 {len(items)} 条 -> 入选候选 {len(kept)} 条，排除 {len(rejected)} 条（阈值核查：{'≥8 达标' if len(kept) >= 8 else '<8 需进入下一轮放宽'}）")

    if a.output:
        out_p = pathlib.Path(a.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(kept, ensure_ascii=False, indent=2), encoding="utf-8")

    if a.markdown:
        lines = [
            "| # | 题名 | 作者 | 期刊 | 年份 | 体系 | 链接 | 入选/排除 |",
            "|---|------|------|------|------|------|------|-----------|",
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
            lines.append(f"| D{idx:02d} | {title} | {author} | {journal} | {year} | {sys_str} | {url} | 待确认 |")
        md_p = pathlib.Path(a.markdown)
        md_p.parent.mkdir(parents=True, exist_ok=True)
        md_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
