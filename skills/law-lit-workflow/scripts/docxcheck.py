# -*- coding: utf-8 -*-
"""核验 .docx 的 Word 原生页下注四要件、正文加粗、标题颜色、符号残留，以及（--source-md）与源 Markdown 的逐段/表格/脚注/引用位置一致性。

用法::

    python docxcheck.py 文档.docx
    python docxcheck.py 文档.docx --source-md 复核稿.md
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import zipfile

import docx
from docx.shared import RGBColor
from lxml import etree

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _md_utils import split_body_and_footnotes, strip_html_comments

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"

ALLOWED_BOLD_LABELS = ("摘要：", "关键词：")
MD_LEAK_RE = re.compile(r"(\*\*|####\s|\[\^\d+\]|\[[^\]]+\]\(https?://[^)]+\)|<!--)")
LABEL_LINE = re.compile(r"^\*\*\s*(摘\s*要|关\s*键\s*词)\s*[：:]?\s*\*\*\s*[：:]?\s*(.*)$")
TABLE_SEP = re.compile(r"^\|?\s*:?-{2,}:?(?:\s*\|\s*:?-{2,}:?)+\s*\|?$")
TOKEN_RE = re.compile(r"(\*\*.+?\*\*|\*[^*\n]+?\*|\[\^\d+\])")
MARK_RE = re.compile(r"\[\^(\d+)\]")


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def _strip_inline_marks(text: str) -> str:
    """剥离行内 Markdown 标记（**粗体**、*斜体*、孤立星号），与导出端行内解析保持一致。"""
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", text or "", flags=re.S)
    t = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"\1", t)
    return t.replace("*", "")


def _parse_inline_md(text: str) -> tuple[str, list[tuple[int, int]]]:
    """按 md2docx.py 的同源规则解析行内文本与脚注引用偏移，返回 (纯文本, [(字符偏移, 脚注ID)])。"""
    plain_parts: list[str] = []
    refs: list[tuple[int, int]] = []
    offset = 0
    for tok in TOKEN_RE.split(text):
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            seg = tok[2:-2]
            plain_parts.append(seg)
            offset += len(seg)
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            seg = tok[1:-1]
            plain_parts.append(seg)
            offset += len(seg)
        elif MARK_RE.fullmatch(tok):
            fid = int(MARK_RE.fullmatch(tok).group(1))
            refs.append((offset, fid))
        else:
            plain_parts.append(tok)
            offset += len(tok)
    return "".join(plain_parts), refs


def _expected_from_markdown(md_path: pathlib.Path) -> tuple[list[tuple[str, list[tuple[int, int]]]], list[list[list[tuple[str, list[tuple[int, int]]]]]], dict[int, str]]:
    """按 md2docx.py 渲染规则从源 Markdown 抽取预期段落、表格与脚注定义。"""
    text = md_path.read_text(encoding="utf-8")
    body_lines, defs, _, _, _ = split_body_and_footnotes(text)

    expected_paras: list[tuple[str, list[tuple[int, int]]]] = []
    expected_tables: list[list[list[tuple[str, list[tuple[int, int]]]]]] = []

    idx = 0
    while idx < len(body_lines):
        line = strip_html_comments(body_lines[idx]).strip()
        if not line or line == "---":
            idx += 1
            continue

        if line.startswith("|") and idx + 1 < len(body_lines) and strip_html_comments(body_lines[idx + 1]).strip().startswith("|"):
            tbl_buf: list[str] = []
            while idx < len(body_lines) and strip_html_comments(body_lines[idx]).strip().startswith("|"):
                tbl_buf.append(strip_html_comments(body_lines[idx]))
                idx += 1
            rows_raw: list[list[str]] = []
            for ln in tbl_buf:
                if TABLE_SEP.match(ln.strip()):
                    continue
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                rows_raw.append(cells)
            if rows_raw:
                n_cols = max(len(r) for r in rows_raw)
                parsed_tbl: list[list[tuple[str, list[tuple[int, int]]]]] = []
                for row in rows_raw:
                    parsed_row: list[tuple[str, list[tuple[int, int]]]] = []
                    for c_idx in range(n_cols):
                        val = row[c_idx] if c_idx < len(row) else ""
                        parsed_row.append(_parse_inline_md(val))
                    parsed_tbl.append(parsed_row)
                expected_tables.append(parsed_tbl)
            continue

        if line.startswith("# "):
            expected_paras.append((line[2:].strip(), []))
        elif line.startswith("#### "):
            expected_paras.append((line[5:].strip(), []))
        elif line.startswith("### "):
            expected_paras.append((line[4:].strip(), []))
        elif line.startswith("## "):
            expected_paras.append((line[3:].strip(), []))
        elif line.startswith(">"):
            expected_paras.append(_parse_inline_md(re.sub(r"^>\s*", "", line)))
        else:
            m_lbl = LABEL_LINE.match(line)
            if m_lbl:
                kind = re.sub(r"\s+", "", m_lbl.group(1))
                prefix = f"{kind}："
                rest_txt, rest_refs = _parse_inline_md(m_lbl.group(2))
                shifted_refs = [(pos + len(prefix), fid) for pos, fid in rest_refs]
                expected_paras.append((prefix + rest_txt, shifted_refs))
            else:
                expected_paras.append(_parse_inline_md(line))
        idx += 1

    expected_fns: dict[int, str] = {}
    for fid, raw in defs.items():
        # md2docx 脚注同样剥离 **...** 加粗标记
        expected_fns[fid] = re.sub(r"\*\*(.+?)\*\*", r"\1", raw).strip()

    return expected_paras, expected_tables, expected_fns


def _extract_p_text_and_refs(p_el: etree._Element) -> tuple[str, list[tuple[int, int]]]:
    """从 OOXML <w:p> 元素按文档顺序抽取纯文本与全部 <w:footnoteReference> 精确字符偏移。"""
    parts: list[str] = []
    refs: list[tuple[int, int]] = []
    offset = 0
    for child in p_el:
        if child.tag != f"{W}r":
            # 兼容超链接等容器内 run
            for sub in child.iter():
                if sub.tag == f"{W}t" and sub.text:
                    parts.append(sub.text)
                    offset += len(sub.text)
                elif sub.tag == f"{W}footnoteReference":
                    fid_s = sub.get(f"{W}id")
                    if fid_s and fid_s.isdigit():
                        refs.append((offset, int(fid_s)))
            continue
        for sub in child:
            if sub.tag == f"{W}t" and sub.text:
                parts.append(sub.text)
                offset += len(sub.text)
            elif sub.tag == f"{W}tab":
                parts.append("\t")
                offset += 1
            elif sub.tag == f"{W}footnoteReference":
                fid_s = sub.get(f"{W}id")
                if fid_s and fid_s.isdigit():
                    refs.append((offset, int(fid_s)))
    return "".join(parts), refs


def _actual_from_docx_xml(doc_xml: bytes, footnotes_xml: bytes | None) -> tuple[list[tuple[str, list[tuple[int, int]]]], list[list[list[tuple[str, list[tuple[int, int]]]]]], dict[int, str]]:
    """直接从 word/document.xml 与 word/footnotes.xml 抽取实际正文段落、表格与脚注文本。"""
    root = etree.fromstring(doc_xml)
    body = root.find(f"{W}body")
    actual_paras: list[tuple[str, list[tuple[int, int]]]] = []
    actual_tables: list[list[list[tuple[str, list[tuple[int, int]]]]]] = []

    if body is not None:
        for el in body:
            if el.tag == f"{W}p":
                txt, refs = _extract_p_text_and_refs(el)
                if txt.strip() or refs:
                    actual_paras.append((txt, refs))
            elif el.tag == f"{W}tbl":
                tbl_rows: list[list[tuple[str, list[tuple[int, int]]]]] = []
                for tr in el.findall(f"{W}tr"):
                    row_cells: list[tuple[str, list[tuple[int, int]]]] = []
                    for tc in tr.findall(f"{W}tc"):
                        cell_parts: list[str] = []
                        cell_refs: list[tuple[int, int]] = []
                        cell_offset = 0
                        for p_idx, p_el in enumerate(tc.findall(f"{W}p")):
                            if p_idx > 0:
                                cell_parts.append("\n")
                                cell_offset += 1
                            ptxt, prefs = _extract_p_text_and_refs(p_el)
                            cell_parts.append(ptxt)
                            cell_refs.extend((pos + cell_offset, fid) for pos, fid in prefs)
                            cell_offset += len(ptxt)
                        row_cells.append(("".join(cell_parts), cell_refs))
                    tbl_rows.append(row_cells)
                actual_tables.append(tbl_rows)

    actual_fns: dict[int, str] = {}
    if footnotes_xml is not None:
        ft_root = etree.fromstring(footnotes_xml)
        for fn in ft_root.findall(f"{W}footnote"):
            fid_s = fn.get(f"{W}id")
            if not fid_s or not fid_s.isdigit() or int(fid_s) <= 0:
                continue
            p_texts: list[str] = []
            for p_el in fn.findall(f"{W}p"):
                txt, _ = _extract_p_text_and_refs(p_el)
                p_texts.append(txt)
            # md2docx 在 <w:footnoteRef/> 后插了一个空格分隔符，统一 strip 后逐字比对
            actual_fns[int(fid_s)] = " ".join(x.strip() for x in p_texts if x.strip()).strip()

    return actual_paras, actual_tables, actual_fns


def verify_docx_against_markdown(
    md_path: pathlib.Path,
    doc_xml: bytes,
    footnotes_xml: bytes | None,
) -> list[str]:
    """逐项核对导出 Word 与源 Markdown 的正文、表格、脚注内容及脚注引用精确位置。"""
    exp_paras, exp_tables, exp_fns = _expected_from_markdown(md_path)
    act_paras, act_tables, act_fns = _actual_from_docx_xml(doc_xml, footnotes_xml)
    errors: list[str] = []

    # 1) 正文段落与引用位置核对
    if len(exp_paras) != len(act_paras):
        errors.append(
            f"DOCX_BODY_MISMATCH: 正文段落数不一致（源 Markdown {len(exp_paras)} 段 vs 导出 Word {len(act_paras)} 段，疑似复用旧 Word）"
        )
    else:
        for i, ((et, erefs), (at, arefs)) in enumerate(zip(exp_paras, act_paras), 1):
            if _norm_ws(et) != _norm_ws(at):
                errors.append(
                    f"DOCX_BODY_MISMATCH: 第 {i} 段正文不一致（源「{et[:28]}…」vs Word「{at[:28]}…」）"
                )
                if len(errors) >= 6:
                    break
            elif erefs != arefs:
                errors.append(
                    f"DOCX_FOOTNOTE_POS_MISMATCH: 第 {i} 段脚注引用位置不一致（源 {erefs} vs Word {arefs}）"
                )

    # 2) 表格与单元格引用位置核对
    if len(exp_tables) != len(act_tables):
        errors.append(
            f"DOCX_TABLE_MISMATCH: 表格数不一致（源 Markdown {len(exp_tables)} 张 vs 导出 Word {len(act_tables)} 张）"
        )
    else:
        for t_idx, (etbl, atbl) in enumerate(zip(exp_tables, act_tables), 1):
            if len(etbl) != len(atbl):
                errors.append(f"DOCX_TABLE_MISMATCH: 第 {t_idx} 张表行数不一致（源 {len(etbl)} vs Word {len(atbl)}）")
                continue
            for r_idx, (erow, arow) in enumerate(zip(etbl, atbl), 1):
                if len(erow) != len(arow):
                    errors.append(f"DOCX_TABLE_MISMATCH: 表{t_idx}第{r_idx}行列数不一致（源 {len(erow)} vs Word {len(arow)}）")
                    continue
                for c_idx, ((ec, ecrefs), (ac, acrefs)) in enumerate(zip(erow, arow), 1):
                    if _norm_ws(ec) != _norm_ws(ac):
                        errors.append(
                            f"DOCX_TABLE_MISMATCH: 表{t_idx}({r_idx},{c_idx}) 内容不一致（源「{ec[:20]}」vs Word「{ac[:20]}」）"
                        )
                    elif ecrefs != acrefs:
                        errors.append(
                            f"DOCX_FOOTNOTE_POS_MISMATCH: 表{t_idx}({r_idx},{c_idx}) 脚注位置不一致（源 {ecrefs} vs Word {acrefs}）"
                        )

    # 3) 脚注条目内容逐条核对
    if sorted(exp_fns) != sorted(act_fns):
        errors.append(
            f"DOCX_FOOTNOTE_MISMATCH: 脚注编号集合不一致（源 {sorted(exp_fns)} vs Word {sorted(act_fns)}）"
        )
    else:
        for fid in sorted(exp_fns):
            exp_plain = _strip_inline_marks(exp_fns[fid])
            if _norm_ws(exp_plain) != _norm_ws(act_fns[fid]):
                errors.append(
                    f"DOCX_FOOTNOTE_MISMATCH: 脚注 [^{fid}] 文本不一致（源「{exp_plain[:24]}…」vs Word「{act_fns[fid][:24]}…」）"
                )

    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="核验法学论文 .docx 真页下注四要件、版式规范及与源 Markdown 的一致性")
    ap.add_argument("docx", help="待校验的 .docx 文件路径")
    ap.add_argument("--source-md", type=pathlib.Path, default=None, help="源 Markdown 路径（提供时逐段核对正文、表格、脚注与引用位置）")
    ap.add_argument("--allow-no-footnotes", action="store_true", help="允许无脚注文档通过")
    a = ap.parse_args()
    path = pathlib.Path(a.docx)

    if not path.is_file():
        print(f"✗ 找不到 Word 文件：{path}", file=sys.stderr)
        return 1
    if a.source_md is not None and not a.source_md.is_file():
        print(f"✗ 找不到源 Markdown 文件：{a.source_md}", file=sys.stderr)
        return 1

    print(f"文件：{path.name}  ({path.stat().st_size / 1024:.1f} KB)")

    ok = True
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        doc_xml_bytes = z.read("word/document.xml")
        doc_xml = doc_xml_bytes.decode("utf-8")
        refs = [int(x) for x in re.findall(r'<w:footnoteReference w:id="(\d+)"', doc_xml)]
        ft_xml_bytes: bytes | None = None

        if "word/footnotes.xml" not in names:
            if refs or not a.allow_no_footnotes:
                print("✗ 缺少 word/footnotes.xml —— 脚注不是真页下注")
                return 1
            notes: list[int] = []
            seps: list[str] = []
            ct_ok = True
            rels_ok = True
        else:
            ft_xml_bytes = z.read("word/footnotes.xml")
            ft = ft_xml_bytes.decode("utf-8")
            notes = [int(x) for x in re.findall(r'<w:footnote w:id="([1-9]\d*)"', ft)]
            seps = re.findall(r'<w:footnote w:type="(\w+)"', ft)
            ct = z.read("[Content_Types].xml").decode("utf-8")
            rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
            ct_ok = "footnotes+xml" in ct
            rels_ok = "footnotes.xml" in rels

            print(f"分离符脚注（分隔线）：{seps}")
            print(f"脚注条目数：{len(notes)}")
            print(f"正文中的脚注引用数：{len(refs)}")
            print(f"Content_Types 声明 footnotes+xml：{ct_ok}")
            print(f"document.xml.rels 含 footnotes 关系：{rels_ok}")

            if not ct_ok:
                print("✗ 内容类型未声明 footnotes+xml")
                ok = False
            if not rels_ok:
                print("✗ document.xml.rels 关系项缺失")
                ok = False
            if len(refs) != len(set(refs)):
                print(f"✗ 正文存在重复的 footnoteReference ID：{refs}")
                ok = False
            if len(notes) == 0 and len(refs) == 0:
                if a.allow_no_footnotes:
                    print("ℹ 本文档无脚注（脚注条目 0 条，正文引用 0 处），已通过 --allow-no-footnotes 显式放行。")
                else:
                    print("✗ 本文档无脚注（脚注条目 0 条，正文引用 0 处）——不允许 0 对 0 假通过，法学论文页下注门控不通过（若确属无脚注纯文本稿请显式传 --allow-no-footnotes）")
                    ok = False
            elif set(notes) != set(refs):
                print(f"✗ 脚注定义 ID 集合与正文引用 ID 集合不一致（定义={sorted(notes)} vs 引用={sorted(refs)}）")
                ok = False

            ft_text = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", ft))
            ft_leaks = MD_LEAK_RE.findall(ft_text)
            if ft_leaks:
                print(f"✗ 脚注中存在未解析的 Markdown 符号残留：{sorted(set(ft_leaks))}")
                ok = False

            # 脚注真斜体核对：*斜体* 必须落成 <w:i/>，且不得残留半角星号
            star_left = ft_text.count("*")
            ital_runs = len(re.findall(r"<w:i\s*/>", ft))
            ital_expected = 0
            if a.source_md is not None and a.source_md.is_file():
                try:
                    _, _, md_defs = _expected_from_markdown(a.source_md)
                    ital_expected = sum(
                        len(re.findall(r"(?<!\*)\*[^*\n]+?\*(?!\*)", t)) for t in md_defs.values()
                    )
                except Exception:  # noqa: BLE001
                    ital_expected = 0
            if star_left:
                print(f"✗ 脚注中残留半角星号 {star_left} 个（Markdown 斜体未解析）")
                ok = False
            elif ital_expected and ital_runs < ital_expected:
                print(f"✗ 脚注真斜体不足：源稿需 {ital_expected} 段斜体，Word 中仅 {ital_runs} 段 <w:i/>")
                ok = False
            else:
                print(f"脚注真斜体核对：Word 中 <w:i/> {ital_runs} 段，源稿预期 {ital_expected} 段，无星号残留  OK")

        if a.source_md is not None:
            sync_errs = verify_docx_against_markdown(a.source_md, doc_xml_bytes, ft_xml_bytes)
            if sync_errs:
                print(f"\n✗ 导出 Word 与源 Markdown（{a.source_md.name}）内容或引用位置不一致：")
                for e in sync_errs[:10]:
                    print("  - " + e)
                ok = False
            else:
                print(f"源 Markdown 一致性核对（{a.source_md.name}）：正文、表格、脚注与引用位置全部匹配")

    d = docx.Document(str(path))
    paras = [p for p in d.paragraphs if p.text.strip()]
    print(f"\n可正常打开：是；非空段落数：{len(paras)}")
    if paras:
        print(f"首段：{paras[0].text[:50]}")
        print(f"末段：{paras[-1].text[:60]}")

    heads: list[str] = []
    blue_headings: list[str] = []
    illegal_bold: list[str] = []
    md_leaks: list[str] = []
    black = RGBColor(0, 0, 0)

    for idx, p in enumerate(d.paragraphs):
        txt = p.text.strip()
        if not txt:
            continue
        for m in MD_LEAK_RE.findall(txt):
            md_leaks.append(f"P{idx}({m}): {txt[:40]}")

        is_title = (idx == 0 and p.alignment is not None and int(p.alignment) == 1)
        is_heading = p.style is not None and p.style.name.startswith("Heading")
        if is_heading:
            heads.append(txt)
            st_color = p.style.font.color.rgb if p.style.font and p.style.font.color else None
            if st_color is not None and st_color != black:
                blue_headings.append(f"{p.style.name} 样式颜色={st_color}: {txt[:30]}")
            for r in p.runs:
                rc = r.font.color.rgb if r.font and r.font.color else None
                if rc is not None and rc != black:
                    blue_headings.append(f"标题 run 颜色={rc}: {txt[:30]}")
            continue

        if is_title:
            continue

        for r_idx, r in enumerate(p.runs):
            r_txt = r.text.strip()
            if not r_txt:
                continue
            if r.bold:
                if r_idx == 0 and any(txt.startswith(lbl) and r_txt.rstrip("：:") in ("摘要", "关键词") for lbl in ALLOWED_BOLD_LABELS):
                    continue
                illegal_bold.append(f"P{idx}: 「{r_txt[:30]}」")

    print(f"标题层级（{len(heads)} 个）：{[h[:30] for h in heads]}")
    print(f"正文违规加粗 run 数：{len(illegal_bold)}  {'OK' if not illegal_bold else '✗ 违规'}")
    print(f"非黑色标题数：{len(blue_headings)}  {'OK' if not blue_headings else '✗ 违规'}")
    print(f"Markdown 字面符号残留数：{len(md_leaks)}  {'OK' if not md_leaks else '✗ 违规'}")

    if illegal_bold:
        print(f"✗ 发现正文违规加粗（最多列 5 处）：{illegal_bold[:5]}")
        ok = False
    if blue_headings:
        print(f"✗ 发现非黑色标题：{blue_headings[:5]}")
        ok = False
    if md_leaks:
        print(f"✗ 发现未解析 Markdown 符号残留：{md_leaks[:5]}")
        ok = False

    if ok:
        if len(notes) == 0 and len(refs) == 0 and a.allow_no_footnotes:
            print("\n✓ 版式校验通过（本文档无脚注，已由 --allow-no-footnotes 显式放行；无正文违规加粗、无标蓝标题、无符号残留）。")
        else:
            print("\n✓ 校验通过：Word 原生页下注四要件齐备，无正文违规加粗、无标蓝标题、无符号残留。")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
