# -*- coding: utf-8 -*-
"""P9.4 原稿与润色稿双稿内容保真核对与自动回退脚本（law-lit-workflow）。

设计原则：
1. 绝不以单稿扫描替代双稿比对，也绝不以整篇词频相同判定未变；
2. 按章节与对应段落逐一对齐核对：
   - 法条/文献块引用（`> ` 原文逐字一致）与法条条号（有序序列）；
   - 案号（普通案号、指导性案例号、人民法院案例库入库编号，有序序列）；
   - 正文直接引文（中文双引号 `“...”` 逐字有序一致）；
   - 脚注定义（逐条一致）与正文 `[^n]` 所在段、有序序列、句序号及分句上下文锚点（拦截挪句）；
   - 数字、日期、金额（每段有序序列 + 金额主语邻域绑定，拦截同段/跨段互换）；
   - 已标记当事人（`<!-- parties: ... -->` / `--parties` / 标准诉讼身份前缀，每段有序序列）；
   - 义务强度/规范模态分级序列（强制肯定 / 强制禁止 / 授权裁量 / 倡导弱义务，拦截「应当→可以」及同段互换）；
   - 例外/但书标记、严格适用条件标记与核心否定极性标记（有序序列，防缩小/扩大例外或翻转否定范围）；
   - 反删减保底（防止为通过校验删掉正文内容）。
3. 自动回退与复查闭环：
   - 开启 `--auto-rollback` 后，对机械核查未通过的段落、AI 上下文复核标记存疑的段落（`--rollback-blocks`）、
     以及段落结构无法对齐的整节（或 `--rollback-sections`），自动恢复为原稿对应段/节，
     同时保留其余已合规润色的段落，并立即重新执行全量双稿复查；
   - 检查记录静默落盘至 `--report` 指定文件，不打扰正常 Word 交付。

用法::

    python scripts/fidelitycheck.py 原稿.md 润色稿.md
    python scripts/fidelitycheck.py 原稿.md 润色稿.md --parties "甲公司,乙公司" --report output/校对记录.md
    python scripts/fidelitycheck.py 原稿.md 润色稿.md --auto-rollback --out 复核稿.md --report output/校对记录.md
    python scripts/fidelitycheck.py 原稿.md 润色稿.md --auto-rollback --rollback-blocks B3 --out 复核稿.md
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import pathlib
import re
import secrets
import sys

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _md_utils import (
    file_sha256,
    is_same_physical_file,
    split_body_and_footnotes,
    strip_html_comments,
)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
PARTIES_COMMENT_RE = re.compile(r"<!--\s*parties\s*[:：]\s*([^>]+?)\s*-->", re.IGNORECASE)
PARTIES_INLINE_RE = re.compile(r"【\s*当事人\s*[:：]\s*([^】]+?)\s*】")

HAN_RE = re.compile(r"[\u3007\u4e00-\u9fff]")
FN_MARK_RE = re.compile(r"\[\^(\d+)\]")
QUOTE_RE = re.compile(r"“([^”\n]+)”")

# 1. 法条引用（书名号法条 + 独立条款号）
STATUTE_REF_RE = re.compile(
    r"(?:《[^》\n]{2,30}》)?第[一二三四五六七八九十百千零〇\d]+条"
    r"(?:第[一二三四五六七八九十\d]+款)?(?:第[一二三四五六七八九十\d]+项)?"
)

# 2. 案号与案例库编号
CASE_NO_RE = re.compile(
    r"[（(]\d{4}[）)][\u4e00-\u9fff]{1,6}\d*[\u4e00-\u9fff]{1,6}\d+号"
    r"|指导(?:性)?案例第?\d+号"
    r"|第\d+号指导性案例"
    r"|入库编号\s*[\dA-Za-z-]+"
)

# 2b. 域外法条与页码锚点（P9.4 润色不得丢失域外法源定位）
#     § 823 / § 32 II / Rn. 19 / Art. 78 / Vol.56:1 / p.1-73 / pp.193 / S. 630 / BVerfGE 75 / U.S. 837 / 1頁以下
FOREIGN_ANCHOR_RE = re.compile(
    r"§{1,2}\s*\d+[a-zA-Z]?(?:\s*(?:IV|VI|VII|VIII|I{1,3}|V|\d+))?"
    r"|\bRn\.\s*\d+"
    r"|\bArt\.\s*\d+"
    r"|\bVol\.\s*\d+(?::\s*\d+)?"
    r"|\bpp?\.\s*\d+(?:\s*[-–]\s*\d+)?"
    r"|\bS\.\s*\d+"
    r"|\bBVerfGE\s*\d+"
    r"|\bBGH\s+[A-Z]+\s+\d{4}"
    r"|\bU\.S\.\s*\d+"
    r"|\bF\.(?:2d|3d|4th)\s+\d+"
    r"|\d+\s*頁"
)

# 3. 金额（阿拉伯数字或中文金额；排除“二元结构/一元化/十分”等普通词误报）
AMOUNT_RE = re.compile(
    r"(?:人民币|美元|欧元|港币|日元|英镑|RMB|USD|¥|￥|\$)\s*"
    r"(?:\d+(?:,\d{3})*(?:\.\d+)?|[一二三四五六七八九十百千万亿两零〇壹贰叁肆伍陆柒捌玖拾佰仟]+)"
    r"\s*(?:余)?(?:万亿元|亿元|万元|千元|百元|万余元|亿余元|元)?(?:\d+角(?:\d+分)?)?"
    r"|\d+(?:,\d{3})*(?:\.\d+)?\s*(?:余)?(?:万亿元|亿元|万元|千元|百元|万余元|亿余元|元)(?:\d+角(?:\d+分)?)?"
    r"|[一二三四五六七八九十百千万亿两零〇壹贰叁肆伍陆柒捌玖拾佰仟]+\s*(?:余)?(?:万亿元|亿元|万元|千元|百元|万余元|亿余元)"
    r"|[壹贰叁肆伍陆柒捌玖拾佰仟]{1,12}元"
    r"|[一二三四五六七八九十百千万亿两零〇]{2,12}元"
)

# 4. 日期（具体年月日 / 年月 / 年份）
DATE_RE = re.compile(
    r"\d{4}年\d{1,2}月\d{1,2}日"
    r"|\d{4}年\d{1,2}月"
    r"|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{4}[-/.]\d{1,2}"
    r"|(?:19|20)\d{2}年"
    r"|[一二三四五六七八九十〇零]{4}年[一二三四五六七八九十]{1,3}月(?:[一二三四五六七八九十]{1,3}日)?"
)

# 5. 数字（去掉脚注编号 [^n] 后抽取全部阿拉伯数字/百分比/小数）
NUMBER_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?%?")

# 6. 诉讼身份引导的当事人自动抽取（仅作补充，优先使用 <!-- parties: ... --> 与 --parties）
PARTY_ROLE_RE = re.compile(
    r"(?:原告|被告|上诉人|被上诉人|申请人|被申请人|第三人|被告人|被害人|债权人|债务人|当事人)"
    r"([甲乙丙丁戊己庚辛][\u4e00-\u9fff]{0,6}(?:公司|企业|银行|法院|某)?"
    r"|[\u4e00-\u9fff]{2,8}(?:有限责任公司|股份有限公司|有限公司|集团公司|公司|银行|某))"
)

# 7. 义务强度 / 规范模态词（按位置有序抽取，防“应当→可以”及同段互换）
#    仅收录无歧义法律模态词，避免对“回应/相应/不可避免/无须”等普通词误报。
MODALITY_SPECS: list[tuple[str, str]] = [
    ("prohibitive", r"不得|严禁|禁止|严厉禁止|不准|不应|无权|不可以"),
    (
        "mandatory",
        r"应当|必须|应予|务必"
        r"|(?<![无毋不])须(?:依法|经|由|在|向|对|予|严格|同时|结合)?"
        r"|(?<![回相适对反效应供])应(?:结合|审查|认定|驳回|适用|遵循|承担|保障|尊重|依法|按照|依据|由|对|向|将|在|从|该)",
    ),
    ("permissive", r"可以|有权|可予|准予|允许"),
    ("advisory", r"原则上|宜(?:由|采取|采用|坚持|区分|结合)?|提倡|鼓励"),
]
MODALITY_MASTER_RE = re.compile(
    "|".join(f"(?P<{cls}>{pat})" for cls, pat in MODALITY_SPECS)
)

# 8. 适用条件 / 例外 / 否定范围关键锚点（按位置有序抽取，避免对“未来”等普通词误报）
EXCEPTION_RE = re.compile(
    r"除[^，。；\n]{1,18}外|另有规定|除外|除非|但书|豁免|不适用|不在此限"
)
STRICT_COND_RE = re.compile(
    r"仅当|仅限于|仅在|只有在|唯有|须同时满足|同时具备|以[^，。；\n]{1,18}为前提|以[^，。；\n]{1,18}为条件"
)
NEGATION_SCOPE_RE = re.compile(
    r"并非|不是|不构成|不承担|不具有|不存在|不享有|不受|不予"
    r"|未(?!来)(?:能|经|依法|获|予|构成|满|达|必|曾|履行|规定|明示|同意|批准|通知)"
    r"|无须|无需|免除|免予|排除适用"
)

SENT_SPLIT_RE = re.compile(r"(?<=[。！？；])")


@dataclasses.dataclass
class Block:
    block_id: str        # e.g. B1, B2...
    section_idx: int     # 0-based section index
    section_title: str   # heading text (empty for preamble)
    kind: str            # heading / blockquote / table / paragraph
    raw: str             # original lines joined with \n
    start_line: int      # 1-based start line in source file


@dataclasses.dataclass
class ParsedDoc:
    sections: list[tuple[int, str, list[Block]]]
    blocks: list[Block]
    footnotes_header: str | None
    footnotes: dict[int, str]
    footnote_order: list[int]
    marked_parties: list[str]
    trailing_blank: bool


def extract_marked_parties(text: str, extra_parties: list[str] | None = None) -> list[str]:
    """收集已标记当事人（CLI --parties + 文内 <!-- parties: ... --> + 【当事人：...】 + 标准诉讼身份名）。"""
    found: list[str] = []
    seen: set[str] = set()

    def _add(item: str) -> None:
        s = item.strip()
        if len(s) >= 2 and s not in seen:
            seen.add(s)
            found.append(s)

    for p in extra_parties or []:
        _add(p)
    for m in PARTIES_COMMENT_RE.finditer(text):
        for seg in re.split(r"[,，、；;]", m.group(1)):
            _add(seg)
    for m in PARTIES_INLINE_RE.finditer(text):
        for seg in re.split(r"[,，、；;]", m.group(1)):
            _add(seg)
    for m in PARTY_ROLE_RE.finditer(text):
        _add(m.group(1))
    # 长名优先匹配，防止短前缀抢占长公司名
    return sorted(found, key=len, reverse=True)


def parse_document(text: str, extra_parties: list[str] | None = None) -> ParsedDoc:
    """将论文 Markdown 解析为按章节组织的有序块列表与脚注定义字典，支持无损重构写回。"""
    trailing_blank = text.endswith("\n")
    raw_body_lines, footnotes, _, footnote_order, footnotes_header = split_body_and_footnotes(
        text, preserve_multiline_defs=True
    )
    body_lines = list(enumerate(raw_body_lines, 1))

    # 将正文按空行/标题/块引用/表格切分为稳定语义块，同时归属到章节
    blocks: list[Block] = []
    sec_idx = 0
    sec_title = "__PREAMBLE__"
    buf: list[str] = []
    buf_kind: str | None = None
    buf_start = 1

    def flush_block() -> None:
        nonlocal buf, buf_kind
        if not buf or buf_kind is None:
            buf = []
            buf_kind = None
            return
        bid = f"B{len(blocks) + 1}"
        blocks.append(
            Block(
                block_id=bid,
                section_idx=sec_idx,
                section_title=sec_title,
                kind=buf_kind,
                raw="\n".join(buf),
                start_line=buf_start,
            )
        )
        buf = []
        buf_kind = None

    for lineno, line in body_lines:
        stripped = line.strip()
        if not stripped:
            flush_block()
            continue
        m_h = HEADING_RE.match(line)
        if m_h:
            flush_block()
            # 仅一级标题以上的章节标题（## 及以下）切新节；文首 # 标题留在前言节
            if len(m_h.group(1)) >= 2:
                sec_idx += 1
                sec_title = m_h.group(2).strip()
            buf = [line]
            buf_kind = "heading"
            buf_start = lineno
            flush_block()
            continue
        if stripped.startswith(">"):
            if buf_kind != "blockquote":
                flush_block()
                buf_kind = "blockquote"
                buf_start = lineno
            buf.append(line)
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            if buf_kind != "table":
                flush_block()
                buf_kind = "table"
                buf_start = lineno
            buf.append(line)
            continue
        if buf_kind != "paragraph":
            flush_block()
            buf_kind = "paragraph"
            buf_start = lineno
        buf.append(line)
    flush_block()

    sections_map: dict[int, tuple[str, list[Block]]] = {}
    for b in blocks:
        if b.section_idx not in sections_map:
            sections_map[b.section_idx] = (b.section_title, [])
        sections_map[b.section_idx][1].append(b)
    sections = [(idx, title, blks) for idx, (title, blks) in sorted(sections_map.items())]

    marked_parties = extract_marked_parties(text, extra_parties=extra_parties)
    return ParsedDoc(
        sections=sections,
        blocks=blocks,
        footnotes_header=footnotes_header,
        footnotes=footnotes,
        footnote_order=footnote_order,
        marked_parties=marked_parties,
        trailing_blank=trailing_blank,
    )


def render_document(doc: ParsedDoc, block_overrides: dict[str, str], section_overrides: dict[int, list[Block]], fn_overrides: dict[int, str]) -> str:
    """根据段级/节级/脚注级回退映射重建完整 Markdown 文本。"""
    out_blocks: list[str] = []
    for sec_idx, _title, blks in doc.sections:
        if sec_idx in section_overrides:
            for orig_b in section_overrides[sec_idx]:
                out_blocks.append(orig_b.raw)
            continue
        for b in blks:
            out_blocks.append(block_overrides.get(b.block_id, b.raw))

    body_text = "\n\n".join(out_blocks)
    if doc.footnote_order or fn_overrides:
        fn_lines: list[str] = []
        if doc.footnotes_header:
            fn_lines.append(doc.footnotes_header)
            fn_lines.append("")
        all_ids = list(doc.footnote_order)
        for fid in sorted(fn_overrides):
            if fid not in all_ids:
                all_ids.append(fid)
        for fid in all_ids:
            val = fn_overrides.get(fid, doc.footnotes.get(fid, ""))
            fn_lines.append(f"[^{fid}]: {val}")
        full = body_text + "\n\n" + "\n".join(fn_lines)
    else:
        full = body_text
    return full + ("\n" if doc.trailing_blank else "")


def _strip_comments_and_quotes_for_modality(s: str) -> str:
    """移除 HTML 注释、脚注标记与直接引文内部（引文单独做逐字核对，避免干扰正文模态统计）。"""
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = FN_MARK_RE.sub("", s)
    s = QUOTE_RE.sub("“”", s)
    return s


def _split_sentences_outside_quotes(text: str) -> list[str]:
    """按中文句末标点切句，避免把双引号内部句号拆碎。"""
    sents: list[str] = []
    buf: list[str] = []
    in_quote = False
    for ch in text:
        buf.append(ch)
        if ch == "“":
            in_quote = True
        elif ch == "”":
            in_quote = False
        elif ch in "。！？；" and not in_quote:
            s = "".join(buf).strip()
            if s:
                sents.append(s)
            buf = []
    tail = "".join(buf).strip()
    if tail:
        sents.append(tail)
    return sents or [text]


def _han_bigrams(s: str) -> set[str]:
    h = "".join(HAN_RE.findall(s))
    if len(h) < 2:
        return set(h)
    return {h[i : i + 2] for i in range(len(h) - 1)}


def _overlap_ratio(a: str, b: str) -> float:
    sa, sb = _han_bigrams(a), _han_bigrams(b)
    if not sa or not sb:
        return 1.0 if (not sa and not sb) else 0.0
    return len(sa & sb) / min(len(sa), len(sb))


def _extract_footnote_contexts(text: str) -> list[tuple[int, int, str]]:
    """返回段落内每个脚注标号的 (脚注ID, 所在句序号, 所在句去掉脚注标号的文本)。"""
    sents = _split_sentences_outside_quotes(text)
    out: list[tuple[int, int, str]] = []
    for s_idx, sent in enumerate(sents):
        clean_sent = FN_MARK_RE.sub("", sent).strip()
        for m in FN_MARK_RE.finditer(sent):
            out.append((int(m.group(1)), s_idx, clean_sent))
    return out


def _extract_ordered_parties(text: str, parties: list[str]) -> list[str]:
    if not parties:
        return []
    pat = re.compile("|".join(re.escape(p) for p in parties))
    return pat.findall(text)


def _extract_modalities(text: str) -> list[tuple[str, str]]:
    cleaned = _strip_comments_and_quotes_for_modality(text)
    return [(m.lastgroup or "", m.group(0)) for m in MODALITY_MASTER_RE.finditer(cleaned)]


def _extract_amount_bindings(text: str, parties: list[str]) -> list[tuple[str, str]]:
    """为段落中每笔金额记录 (最近前文当事人或前 6 字主语锚点, 金额)，防止靠倒装掩盖金额互换。"""
    cleaned = FN_MARK_RE.sub("", text)
    bindings: list[tuple[str, str]] = []
    for m in AMOUNT_RE.finditer(cleaned):
        prefix = cleaned[max(0, m.start() - 24) : m.start()]
        # 截断到最近一个分句标点之后
        prefix = re.split(r"[，。；：！？\n]", prefix)[-1]
        anchor = ""
        if parties:
            p_hits = _extract_ordered_parties(prefix, parties)
            if p_hits:
                anchor = p_hits[-1]
        if not anchor:
            anchor = "".join(HAN_RE.findall(prefix))[-4:]
        bindings.append((anchor, m.group(0)))
    return bindings


def compare_block_pair(
    orig: Block,
    rev: Block,
    parties: list[str],
    *,
    min_retention: float = 0.65,
) -> list[tuple[str, str]]:
    """对比单个对齐段落/块，返回 [(错误码, 中文说明)]。空列表代表完全通过。"""
    issues: list[tuple[str, str]] = []
    o_raw, r_raw = orig.raw.strip(), rev.raw.strip()

    # 0. 法条/文献块引用（> ...）必须逐字一致
    if orig.kind == "blockquote" or rev.kind == "blockquote":
        o_norm = "\n".join(ln.strip() for ln in o_raw.splitlines())
        r_norm = "\n".join(ln.strip() for ln in r_raw.splitlines())
        if o_norm != r_norm:
            issues.append(("STATUTE_BLOCKQUOTE_MODIFIED", "法条或文献块引用（>）被改动，须与原稿逐字一致"))
        return issues

    # 跳过纯 HTML 注释行
    o_nocomment = re.sub(r"<!--.*?-->", "", o_raw, flags=re.S).strip()
    r_nocomment = re.sub(r"<!--.*?-->", "", r_raw, flags=re.S).strip()
    if not o_nocomment and not r_nocomment:
        return issues

    # 1. 反删减保底（不许通过删内容过检）
    o_han = len(HAN_RE.findall(FN_MARK_RE.sub("", o_nocomment)))
    r_han = len(HAN_RE.findall(FN_MARK_RE.sub("", r_nocomment)))
    if o_han >= 20 and r_han < o_han * min_retention:
        issues.append(
            ("EXCESSIVE_DELETION", f"字数异常缩减（原 {o_han} 字 → 改 {r_han} 字，低于保留下限 {int(min_retention * 100)}%）")
        )

    # 2. 法条条号（有序序列）
    o_stat = STATUTE_REF_RE.findall(o_nocomment)
    r_stat = STATUTE_REF_RE.findall(r_nocomment)
    if o_stat != r_stat:
        issues.append(("STATUTE_REF_MISMATCH", f"法条条号不一致：原 {o_stat} vs 改 {r_stat}"))

    # 3. 案号与案例库编号（有序序列）
    o_case = CASE_NO_RE.findall(o_nocomment)
    r_case = CASE_NO_RE.findall(r_nocomment)
    if o_case != r_case:
        issues.append(("CASE_NO_MISMATCH", f"案号/入库编号不一致：原 {o_case} vs 改 {r_case}"))

    # 3b. 域外法条与页码锚点（§ / Rn. / Art. / Vol. / p. / S. / BVerfGE / U.S. / 頁）
    o_foreign = FOREIGN_ANCHOR_RE.findall(o_nocomment)
    r_foreign = FOREIGN_ANCHOR_RE.findall(r_nocomment)
    if o_foreign != r_foreign:
        issues.append(("FOREIGN_ANCHOR_MISMATCH", f"域外法条/页码锚点不一致：原 {o_foreign} vs 改 {r_foreign}"))

    # 4. 直接引文（双引号内容逐字有序一致）
    o_quotes = QUOTE_RE.findall(o_nocomment)
    r_quotes = QUOTE_RE.findall(r_nocomment)
    if o_quotes != r_quotes:
        issues.append(("DIRECT_QUOTE_MISMATCH", f"直接引文（“…”）发生改动：原 {o_quotes} vs 改 {r_quotes}"))

    # 5. 脚注标号及其所在句位置与语境锚点（防挪句！）
    o_fns = _extract_footnote_contexts(o_nocomment)
    r_fns = _extract_footnote_contexts(r_nocomment)
    o_fn_ids = [x[0] for x in o_fns]
    r_fn_ids = [x[0] for x in r_fns]
    if o_fn_ids != r_fn_ids:
        issues.append(("FOOTNOTE_ID_MISMATCH", f"段内脚注标号增删或顺序改变：原 {o_fn_ids} vs 改 {r_fn_ids}"))
    else:
        o_sents = _split_sentences_outside_quotes(o_nocomment)
        r_sents = _split_sentences_outside_quotes(r_nocomment)
        same_sent_count = len(o_sents) == len(r_sents)
        for (fid, o_sidx, o_ctx), (_, r_sidx, r_ctx) in zip(o_fns, r_fns):
            ov = _overlap_ratio(o_ctx, r_ctx)
            if (same_sent_count and o_sidx != r_sidx) or ov < 0.35:
                issues.append(
                    (
                        "FOOTNOTE_POSITION_SHIFT",
                        f"脚注 [^{fid}] 位置疑似挪动到别句（原第 {o_sidx + 1} 句「{o_ctx[:18]}…」→ "
                        f"改第 {r_sidx + 1} 句「{r_ctx[:18]}…」，语境重叠度 {ov:.2f}）",
                    )
                )

    # 6. 金额（有序序列 + 主语/当事人绑定，防互换！）
    o_amt = AMOUNT_RE.findall(FN_MARK_RE.sub("", o_nocomment))
    r_amt = AMOUNT_RE.findall(FN_MARK_RE.sub("", r_nocomment))
    if o_amt != r_amt:
        issues.append(("AMOUNT_MISMATCH", f"金额变动或顺序互换：原 {o_amt} vs 改 {r_amt}"))
    elif o_amt:
        o_bind = _extract_amount_bindings(o_nocomment, parties)
        r_bind = _extract_amount_bindings(r_nocomment, parties)
        if parties:
            o_party_bind = [(a, v) for a, v in o_bind if a in parties]
            r_party_bind = [(a, v) for a, v in r_bind if a in parties]
            if o_party_bind != r_party_bind:
                issues.append(("AMOUNT_PARTY_BINDING_SHIFT", f"金额与当事人对应关系改变：原 {o_party_bind} vs 改 {r_party_bind}"))

    # 7. 日期（有序序列）
    o_dates = DATE_RE.findall(FN_MARK_RE.sub("", o_nocomment))
    r_dates = DATE_RE.findall(FN_MARK_RE.sub("", r_nocomment))
    if o_dates != r_dates:
        issues.append(("DATE_MISMATCH", f"日期变动或顺序改变：原 {o_dates} vs 改 {r_dates}"))

    # 8. 数字（去掉脚注编号后的全部阿拉伯数字，有序序列）
    o_nums = NUMBER_RE.findall(FN_MARK_RE.sub("", o_nocomment))
    r_nums = NUMBER_RE.findall(FN_MARK_RE.sub("", r_nocomment))
    if o_nums != r_nums:
        issues.append(("NUMBER_MISMATCH", f"数字变动或顺序改变：原 {o_nums} vs 改 {r_nums}"))

    # 9. 已标记当事人（有序序列）
    if parties:
        o_p = _extract_ordered_parties(o_nocomment, parties)
        r_p = _extract_ordered_parties(r_nocomment, parties)
        if o_p != r_p:
            issues.append(("PARTY_MISMATCH", f"已标记当事人变动或顺序互换：原 {o_p} vs 改 {r_p}"))

    # 10. 义务强度 / 规范模态分级（按有序类别序列比对：拦截“应当→可以”及同段互换！）
    o_mod = _extract_modalities(o_nocomment)
    r_mod = _extract_modalities(r_nocomment)
    o_mod_cls = [c for c, _ in o_mod]
    r_mod_cls = [c for c, _ in r_mod]
    if o_mod_cls != r_mod_cls:
        issues.append(
            (
                "MODALITY_DRIFT",
                f"义务强度/规范模态发生变化：原 {[f'{w}({c})' for c, w in o_mod]} vs "
                f"改 {[f'{w}({c})' for c, w in r_mod]}",
            )
        )

    # 11. 例外/但书与严格适用条件（有序序列）
    o_mod_txt = _strip_comments_and_quotes_for_modality(o_nocomment)
    r_mod_txt = _strip_comments_and_quotes_for_modality(r_nocomment)
    o_exc = EXCEPTION_RE.findall(o_mod_txt)
    r_exc = EXCEPTION_RE.findall(r_mod_txt)
    if o_exc != r_exc:
        issues.append(("EXCEPTION_DRIFT", f"例外/但书条款内容或边界变化：原 {o_exc} vs 改 {r_exc}"))

    o_cond = STRICT_COND_RE.findall(o_mod_txt)
    r_cond = STRICT_COND_RE.findall(r_mod_txt)
    if len(o_cond) != len(r_cond):
        issues.append(("CONDITION_DRIFT", f"严格适用条件限定词变化：原 {o_cond} vs 改 {r_cond}"))

    # 12. 核心否定范围锚点（数量或强否定翻转）
    o_neg = NEGATION_SCOPE_RE.findall(o_mod_txt)
    r_neg = NEGATION_SCOPE_RE.findall(r_mod_txt)
    if len(o_neg) != len(r_neg):
        issues.append(("NEGATION_SCOPE_DRIFT", f"否定范围关键表达数量变化：原 {o_neg} vs 改 {r_neg}"))

    return issues


def run_comparison(
    orig_doc: ParsedDoc,
    rev_doc: ParsedDoc,
    parties: list[str],
    *,
    min_retention: float = 0.65,
) -> dict:
    """执行全篇章节对齐、段落逐一比对与脚注定义比对。"""
    section_errors: list[tuple[int, str, str]] = []
    block_errors: dict[str, list[tuple[str, str]]] = {}
    block_orig_map: dict[str, Block] = {}
    changed_clean_blocks: list[str] = []
    unchanged_blocks: list[str] = []
    fn_errors: list[tuple[int, str]] = []

    orig_sec_map = {idx: (title, blks) for idx, title, blks in orig_doc.sections}
    rev_sec_map = {idx: (title, blks) for idx, title, blks in rev_doc.sections}

    # 章节数量不匹配时，将受影响章节整体标记为不可对齐
    if len(orig_doc.sections) != len(rev_doc.sections):
        section_errors.append(
            (
                -1,
                "__WHOLE_DOC__",
                f"章节总数不一致（原稿 {len(orig_doc.sections)} 节 vs 改稿 {len(rev_doc.sections)} 节），无法按节对齐",
            )
        )
    else:
        for sec_idx, (o_title, o_blks) in orig_sec_map.items():
            r_title, r_blks = rev_sec_map[sec_idx]
            if len(o_blks) != len(r_blks):
                section_errors.append(
                    (
                        sec_idx,
                        o_title,
                        f"第 {sec_idx} 节「{o_title}」段落/块数量不一致（原 {len(o_blks)} 块 vs 改 {len(r_blks)} 块），无法逐段对齐",
                    )
                )
                continue
            for ob, rb in zip(o_blks, r_blks):
                block_orig_map[rb.block_id] = ob
                errs = compare_block_pair(ob, rb, parties, min_retention=min_retention)
                if errs:
                    block_errors[rb.block_id] = errs
                elif ob.raw.strip() != rb.raw.strip():
                    changed_clean_blocks.append(rb.block_id)
                else:
                    unchanged_blocks.append(rb.block_id)

    # 脚注定义 1-to-1 核对
    if orig_doc.footnote_order != rev_doc.footnote_order:
        fn_errors.append(
            (-1, f"脚注编号集合或顺序不一致：原 {orig_doc.footnote_order} vs 改 {rev_doc.footnote_order}")
        )
    for fid in orig_doc.footnote_order:
        o_val = orig_doc.footnotes.get(fid, "").strip()
        r_val = rev_doc.footnotes.get(fid, "").strip()
        if o_val != r_val:
            fn_errors.append((fid, f"脚注 [^{fid}] 定义文本被改动（原「{o_val[:24]}…」vs 改「{r_val[:24]}…」）"))

    passed = (not section_errors) and (not block_errors) and (not fn_errors)
    return {
        "passed": passed,
        "section_errors": section_errors,
        "block_errors": block_errors,
        "block_orig_map": block_orig_map,
        "changed_clean_blocks": changed_clean_blocks,
        "unchanged_blocks": unchanged_blocks,
        "fn_errors": fn_errors,
    }


def write_audit_report(
    report_path: pathlib.Path,
    orig_path: pathlib.Path,
    rev_path: pathlib.Path,
    initial_res: dict,
    final_res: dict,
    rolled_back_blocks: list[str],
    rolled_back_sections: list[int],
    rolled_back_fns: list[int],
    out_path: pathlib.Path | None,
    rollback_ratio: float = 0.0,
    high_rollback_notice: str = "",
) -> None:
    lines: list[str] = [
        "# P9.4 双稿内容保真核对与回退记录",
        "",
        f"- **原稿基线**：`{orig_path}`",
        f"- **待核改稿**：`{rev_path}`",
        f"- **最终输出**：`{out_path or rev_path}`",
        f"- **初查结果**：{'通过' if initial_res['passed'] else '发现差异并进入处理'}",
        f"- **终查结果**：{'通过（可导出 Word）' if final_res['passed'] else '未通过（阻断导出）'}",
        "",
        "## 一、初查检出项",
        "",
    ]
    if initial_res["passed"]:
        lines.append("- 初查全部通过，未发现法条、案号、引文、脚注位置、金额、日期、数字、当事人或规范模态漂移。")
    else:
        for sec_idx, title, msg in initial_res["section_errors"]:
            lines.append(f"- [节级不对齐 S{sec_idx} {title}] {msg}")
        for bid, errs in initial_res["block_errors"].items():
            for code, msg in errs:
                lines.append(f"- [段级拦截 {bid} / {code}] {msg}")
        for fid, msg in initial_res["fn_errors"]:
            lines.append(f"- [脚注拦截 ^{fid}] {msg}")

    lines.extend(["", "## 二、自动回退与复核记录", ""])
    lines.append(f"- **保留合规润色段落**：{len(final_res['changed_clean_blocks'])} 段")
    lines.append(f"- **已回退原稿段落**：{rolled_back_blocks or '无'}")
    lines.append(f"- **已回退原稿整节**：{[f'S{s}' for s in rolled_back_sections] or '无'}")
    lines.append(f"- **已回退原稿脚注**：{rolled_back_fns or '无'}")
    lines.append(f"- **回退比例（占涉及修改段数）**：{rollback_ratio * 100:.1f}%")
    if high_rollback_notice:
        lines.append(f"- **高回退提示**：{high_rollback_notice}")
    if not final_res["passed"]:
        lines.append("- **终查残留问题（阻断交付）**：")
        for _, _, msg in final_res["section_errors"]:
            lines.append(f"  - {msg}")
        for bid, errs in final_res["block_errors"].items():
            for code, msg in errs:
                lines.append(f"  - {bid} ({code}): {msg}")
        for _, msg in final_res["fn_errors"]:
            lines.append(f"  - {msg}")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="法学论文原稿与润色稿双稿保真核对及自动回退工具")
    ap.add_argument("original", type=pathlib.Path, help="P9 原稿 Markdown 路径（只读基线）")
    ap.add_argument("revised", type=pathlib.Path, help="P9.4 润色稿 Markdown 路径")
    ap.add_argument("--parties", default="", help="显式标记的当事人列表，逗号分隔（如：甲公司,乙公司,张某）")
    ap.add_argument("--min-retention", type=float, default=0.65, help="单段汉字最低保留比例，防删内容过检（默认 0.65）")
    ap.add_argument("--auto-rollback", action="store_true", help="对未通过核查或无法对齐的段/节自动恢复为原稿并重查")
    ap.add_argument("--rollback-blocks", default="", help="AI 上下文语义复核认定存疑需回退的段号，逗号分隔（如：B3,B7）")
    ap.add_argument("--rollback-sections", default="", help="需整节回退的节号，逗号分隔（如：2,3 或 S2,S3）")
    ap.add_argument("--out", type=pathlib.Path, default=None, help="回退后输出路径（默认原地更新 revised 文件，绝不改动 original）")
    ap.add_argument("--report", type=pathlib.Path, default=None, help="将核对与回退记录静默写入指定 Markdown 文件")
    ap.add_argument("--warn-rollback-ratio", type=float, default=0.5, help="回退段数占修改涉及段数的提醒阈值（默认 0.5，超过时输出一行极简提示）")
    args = ap.parse_args(argv)

    if not args.original.is_file():
        print(f"✗ 找不到原稿：{args.original}", file=sys.stderr)
        return 2
    if not args.revised.is_file():
        print(f"✗ 找不到润色稿：{args.revised}", file=sys.stderr)
        return 2

    target_out = args.out or args.revised
    if is_same_physical_file(args.original, args.revised):
        print(f"✗ 拒绝执行：润色稿与原稿指向同一物理文件（{args.revised}）", file=sys.stderr)
        return 2
    if is_same_physical_file(args.original, target_out):
        print(f"✗ 拒绝写入：输出路径指向原稿同一物理文件（{target_out}）", file=sys.stderr)
        return 2
    if args.report and is_same_physical_file(args.original, args.report):
        print(f"✗ 拒绝写入：报告路径指向原稿同一物理文件（{args.report}）", file=sys.stderr)
        return 2

    extra_parties = [x.strip() for x in re.split(r"[,，、；;]", args.parties) if x.strip()]
    orig_text = args.original.read_text(encoding="utf-8")
    rev_text = args.revised.read_text(encoding="utf-8")

    orig_doc = parse_document(orig_text, extra_parties=extra_parties)
    rev_doc = parse_document(rev_text, extra_parties=extra_parties)
    # 合并原稿识别到的全部已标记当事人作为权威清单
    parties = orig_doc.marked_parties

    initial_res = run_comparison(orig_doc, rev_doc, parties, min_retention=args.min_retention)

    manual_rb_blocks = [x.strip().upper() for x in re.split(r"[,，]", args.rollback_blocks) if x.strip()]
    manual_rb_secs: list[int] = []
    for tok in re.split(r"[,，]", args.rollback_sections):
        tok = tok.strip().upper().lstrip("S")
        if tok.isdigit():
            manual_rb_secs.append(int(tok))

    need_rollback = args.auto_rollback or bool(manual_rb_blocks) or bool(manual_rb_secs)
    final_res = initial_res
    rolled_blocks: list[str] = []
    rolled_secs: list[int] = []
    rolled_fns: list[int] = []

    if need_rollback and (not initial_res["passed"] or manual_rb_blocks or manual_rb_secs):
        # 整篇章节数都已对不上时，直接整篇恢复为原稿以保真
        whole_doc_broken = any(sec_idx == -1 for sec_idx, _, _ in initial_res["section_errors"])
        if whole_doc_broken:
            rebuilt = orig_text
            rolled_secs = [idx for idx, _, _ in orig_doc.sections]
        else:
            orig_sec_map = {idx: blks for idx, _, blks in orig_doc.sections}
            sec_overrides: dict[int, list[Block]] = {}
            for sec_idx, _, _ in initial_res["section_errors"]:
                if sec_idx in orig_sec_map:
                    sec_overrides[sec_idx] = orig_sec_map[sec_idx]
                    rolled_secs.append(sec_idx)
            for s in manual_rb_secs:
                if s in orig_sec_map and s not in sec_overrides:
                    sec_overrides[s] = orig_sec_map[s]
                    rolled_secs.append(s)

            block_overrides: dict[str, str] = {}
            orig_id_to_rev_id = {
                ob.block_id: rbid for rbid, ob in initial_res["block_orig_map"].items()
            }
            to_restore_bids = list(initial_res["block_errors"].keys())
            for bid in manual_rb_blocks:
                resolved_rbid = bid if bid in initial_res["block_orig_map"] else orig_id_to_rev_id.get(bid, bid)
                if resolved_rbid not in to_restore_bids:
                    to_restore_bids.append(resolved_rbid)
            for bid in to_restore_bids:
                ob = initial_res["block_orig_map"].get(bid)
                if ob is not None and ob.section_idx not in sec_overrides:
                    block_overrides[bid] = ob.raw
                    rolled_blocks.append(bid)

            fn_overrides: dict[int, str] = {}
            if initial_res["fn_errors"]:
                for fid in orig_doc.footnote_order:
                    fn_overrides[fid] = orig_doc.footnotes[fid]
                    rolled_fns.append(fid)
                # 同步原稿脚注顺序防漏/多定义
                rev_doc.footnote_order = list(orig_doc.footnote_order)
                rev_doc.footnotes = dict(orig_doc.footnotes)

            rebuilt = render_document(rev_doc, block_overrides, sec_overrides, fn_overrides)

        # 先对回退后的文本在内存中做完整双稿复查，通过后才先写临时文件再原子替换目标文件
        rev_doc_after = parse_document(rebuilt, extra_parties=extra_parties)
        final_res = run_comparison(orig_doc, rev_doc_after, parties, min_retention=args.min_retention)
        if final_res["passed"]:
            target_out.parent.mkdir(parents=True, exist_ok=True)
            tmp_md = target_out.parent / f".fidelity_tmp_{os.getpid()}_{secrets.token_hex(4)}.md"
            try:
                tmp_md.write_text(rebuilt, encoding="utf-8")
                os.replace(str(tmp_md), str(target_out))
            finally:
                if tmp_md.exists():
                    try:
                        tmp_md.unlink()
                    except OSError:
                        pass

    # 统计回退比例（仅统计非标题正文块，计算回退段数占本轮涉及改写段数的比例）
    orig_sec_lookup = {idx: blks for idx, _, blks in orig_doc.sections}
    rolled_content_count = len(rolled_blocks) + sum(
        sum(1 for b in orig_sec_lookup.get(s, []) if b.kind != "heading") for s in rolled_secs
    )
    touched_content_count = rolled_content_count + len(final_res["changed_clean_blocks"])
    rollback_ratio = (rolled_content_count / touched_content_count) if touched_content_count > 0 else 0.0
    high_rollback_notice = ""
    if rolled_content_count > 0 and rollback_ratio > args.warn_rollback_ratio:
        high_rollback_notice = (
            f"本轮润色回退比例为 {rollback_ratio * 100:.0f}%（回退 {rolled_content_count} / 涉及 {touched_content_count} 段，"
            f"超过 {args.warn_rollback_ratio * 100:.0f}% 阈值），最终交付稿大部分保持原稿措辞。"
        )

    if args.report:
        write_audit_report(
            args.report,
            args.original,
            args.revised,
            initial_res,
            final_res,
            rolled_blocks,
            rolled_secs,
            rolled_fns,
            target_out if need_rollback else None,
            rollback_ratio=rollback_ratio,
            high_rollback_notice=high_rollback_notice,
        )

    print("=" * 72)
    print(f"双稿内容保真核对：{args.original.name}  ↔  {(target_out if need_rollback else args.revised).name}")
    print(f"原稿 SHA-256：{file_sha256(args.original)}")
    print(f"改稿 SHA-256：{file_sha256(target_out if (need_rollback and final_res['passed']) else args.revised)}")
    print(f"已跟踪当事人：{parties or '无显式标记'}")
    print("=" * 72)

    if not initial_res["passed"]:
        print("初查检出差异：")
        for sec_idx, title, msg in initial_res["section_errors"]:
            print(f"  [S{sec_idx} {title}] {msg}")
        for bid, errs in initial_res["block_errors"].items():
            for code, msg in errs:
                print(f"  [{bid} / {code}] {msg}")
        for fid, msg in initial_res["fn_errors"]:
            print(f"  [脚注 ^{fid}] {msg}")

    if rolled_blocks or rolled_secs or rolled_fns:
        print(
            f"\n已执行自动回退：段落 {rolled_blocks or '无'} | 整节 {rolled_secs or '无'} | "
            f"脚注 {rolled_fns or '无'} -> 写入 {target_out}"
        )
    if high_rollback_notice:
        print(f"[高回退提示] {high_rollback_notice}")

    if final_res["passed"]:
        print(
            f"\n校验通过：全部段落、法条、案号、引文、脚注位置、金额/日期/数字、当事人与规范模态均保真"
            f"（保留合规润色 {len(final_res['changed_clean_blocks'])} 段）。"
        )
        return 0

    print("\n校验未通过：存在未修复的内容保真漂移，阻断导出 Word。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
