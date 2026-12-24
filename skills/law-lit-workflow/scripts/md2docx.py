# -*- coding: utf-8 -*-
"""把法学论文 Markdown 转成带**真脚注**（Word 原生页下注）的 .docx。

用法::

    python md2docx.py 输入.md 输出.docx

排版按中文法学论文惯例：
- A4 纸，上下边距 2.54cm，左右边距 3.18cm
- 文题黑体二号（18pt）居中；一级/二级/三级标题黑体（bold=False，避免黑体伪粗体发虚），纯黑色
- 摘要与关键词顶格，标签黑体，内容宋体小四（12pt）
- 正文宋体小四、1.5 倍行距、首行缩进 2 字符、两端对齐
- 法条/判词块引用（`> `）仿宋小四、左右缩进 2 字符
- Markdown 表格自动渲染为学术三线表
- 脚注原生注入 `word/footnotes.xml` 四要件，宋体小五（9pt）页下注
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import secrets
import shutil
import sys
import zipfile

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _md_utils import is_same_physical_file, split_body_and_footnotes, strip_html_comments

BODY_FONT = "宋体"
HEAD_FONT = "黑体"
QUOTE_FONT = "仿宋"
BODY_SIZE = Pt(12)       # 小四
FOOT_SIZE = Pt(9)        # 小五
LINE_SPACING = 1.5

MARK = re.compile(r"\[\^(\d+)\]")
LABEL_LINE = re.compile(r"^\*\*\s*(摘\s*要|关\s*键\s*词)\s*[：:]?\s*\*\*\s*[：:]?\s*(.*)$")
TABLE_SEP = re.compile(r"^\|?\s*:?-{2,}:?(?:\s*\|\s*:?-{2,}:?)+\s*\|?$")

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
# 行内标记：**粗体** / *斜体*（英文文章名、*See*、*v.*、法文书刊名）/ [^n] 脚注引用
TOKEN = re.compile(r"(\*\*.+?\*\*|\*[^*\n]+?\*|\[\^\d+\])")
ITALIC_TOKEN = re.compile(r"^\*[^*\n]+?\*$")
BOLD_TOKEN = re.compile(r"^\*\*.+?\*\*$")


def extract_body_and_defs(text: str) -> tuple[list[str], dict[int, str]]:
    """剥离正文行与脚注定义（支持多行续行及 `## 脚注`/`## 注释`/无标题定义）。"""
    body_lines, defs, _, _, _ = split_body_and_footnotes(text)
    return body_lines, defs


def set_font(run, name: str, size=None, bold: bool = False, color: RGBColor | None = None,
             italic: bool = False) -> None:
    run.font.name = name
    if size is not None:
        run.font.size = size
    run.font.bold = bold
    if italic:
        run.font.italic = True
    if color is not None:
        run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for slot in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(slot), name)


def style_font(style, name: str, size, bold: bool = False) -> None:
    style.font.name = name
    style.font.size = size
    style.font.bold = bold
    rPr = style.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for slot in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(slot), name)


def add_footnote_ref(paragraph, fid: int) -> None:
    run = paragraph.add_run()
    rPr = run._element.get_or_add_rPr()
    rStyle = OxmlElement("w:rStyle")
    rStyle.set(qn("w:val"), "FootnoteReference")
    rPr.append(rStyle)
    ref = OxmlElement("w:footnoteReference")
    ref.set(qn("w:id"), str(fid))
    run._element.append(ref)


def first_line_indent_chars(paragraph, chars: int = 2) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    ind = pPr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        pPr.append(ind)
    ind.set(qn("w:firstLineChars"), str(chars * 100))
    ind.set(qn("w:firstLine"), str(240 * chars))


def add_text_with_marks(paragraph, text: str, font_name: str = BODY_FONT, font_size=BODY_SIZE) -> None:
    for tok in TOKEN.split(text):
        if not tok:
            continue
        if BOLD_TOKEN.match(tok) and len(tok) > 4:
            set_font(paragraph.add_run(tok[2:-2]), font_name, font_size, bold=True)
        elif ITALIC_TOKEN.match(tok) and len(tok) > 2:
            set_font(paragraph.add_run(tok[1:-1]), font_name, font_size, italic=True)
        elif MARK.fullmatch(tok):
            add_footnote_ref(paragraph, int(MARK.fullmatch(tok).group(1)))
        else:
            set_font(paragraph.add_run(tok), font_name, font_size, bold=False)


def set_three_line_table_borders(table) -> None:
    """设置学术三线表边框：顶底粗线（12 = 1.5pt）、表头下细线（6 = 0.75pt），无竖线。"""
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge, val, sz in (
        ("top", "single", "12"),
        ("bottom", "single", "12"),
        ("left", "none", "0"),
        ("right", "none", "0"),
        ("insideH", "none", "0"),
        ("insideV", "none", "0"),
    ):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tblPr.append(borders)

    if len(table.rows) >= 1:
        for cell in table.rows[0].cells:
            tcPr = cell._tc.get_or_add_tcPr()
            tcBorders = OxmlElement("w:tcBorders")
            bot = OxmlElement("w:bottom")
            bot.set(qn("w:val"), "single")
            bot.set(qn("w:sz"), "6")
            bot.set(qn("w:space"), "0")
            bot.set(qn("w:color"), "000000")
            tcBorders.append(bot)
            tcPr.append(tcBorders)


def render_markdown_table(doc: Document, table_lines: list[str]) -> None:
    rows_data: list[list[str]] = []
    for ln in table_lines:
        if TABLE_SEP.match(ln.strip()):
            continue
        stripped = ln.strip().strip("|")
        cells = [c.strip() for c in stripped.split("|")]
        rows_data.append(cells)
    if not rows_data:
        return
    n_cols = max(len(r) for r in rows_data)
    tbl = doc.add_table(rows=len(rows_data), cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_idx, row in enumerate(rows_data):
        for c_idx in range(n_cols):
            val = row[c_idx] if c_idx < len(row) else ""
            cell = tbl.cell(r_idx, c_idx)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            font_to_use = HEAD_FONT if r_idx == 0 else BODY_FONT
            add_text_with_marks(p, val, font_name=font_to_use, font_size=Pt(10.5))
    set_three_line_table_borders(tbl)


def footnote_paragraph_xml(fid: int, text: str) -> str:
    runs: list[tuple[str, bool, bool]] = []  # (文本, 粗体, 斜体)
    for tok in TOKEN.split(text):
        if not tok:
            continue
        if BOLD_TOKEN.match(tok) and len(tok) > 4:
            runs.append((tok[2:-2], True, False))
        elif ITALIC_TOKEN.match(tok) and len(tok) > 2:
            runs.append((tok[1:-1], False, True))
        else:
            runs.append((tok, False, False))
    # 兜底：清除未成对的孤立星号，避免 Word 中残留 Markdown 字面符号
    runs = [(seg.replace("*", ""), b, i) if "*" in seg else (seg, b, i) for seg, b, i in runs]
    if not runs:
        runs = [(text.replace("*", ""), False, False)]

    body = []
    for seg, bold, italic in runs:
        if not seg:
            continue
        seg = seg.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        rpr = (
            f'<w:rPr><w:rFonts w:ascii="{BODY_FONT}" w:hAnsi="{BODY_FONT}" '
            f'w:eastAsia="{BODY_FONT}" w:cs="{BODY_FONT}"/>'
            f'<w:sz w:val="{FOOT_SIZE.pt * 2:.0f}"/><w:szCs w:val="{FOOT_SIZE.pt * 2:.0f}"/>'
        )
        if bold:
            rpr += "<w:b/>"
        if italic:
            rpr += "<w:i/><w:iCs/>"
        rpr += "</w:rPr>"
        body.append(f'<w:r>{rpr}<w:t xml:space="preserve">{seg}</w:t></w:r>')

    return (
        f'<w:footnote w:id="{fid}">'
        f'<w:p><w:pPr><w:pStyle w:val="FootnoteText"/></w:pPr>'
        f'<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteRef/></w:r>'
        f'<w:r><w:rPr><w:rFonts w:ascii="{BODY_FONT}" w:hAnsi="{BODY_FONT}" w:eastAsia="{BODY_FONT}"/>'
        f'<w:sz w:val="{FOOT_SIZE.pt * 2:.0f}"/></w:rPr><w:t xml:space="preserve"> </w:t></w:r>'
        + "".join(body)
        + "</w:p></w:footnote>"
    )


def build_footnotes_xml(defs: dict[int, str]) -> str:
    sep = (
        '<w:footnote w:type="separator" w:id="-1"><w:p><w:pPr>'
        '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        '<w:r><w:separator/></w:r></w:p></w:footnote>'
        '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:pPr>'
        '<w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
        '<w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
    )
    notes = "".join(footnote_paragraph_xml(i, defs[i]) for i in sorted(defs))
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<w:footnotes xmlns:w="{W_NS}">' + sep + notes + "</w:footnotes>"
    )


FOOTNOTE_STYLES = (
    '<w:style w:type="character" w:styleId="FootnoteReference">'
    '<w:name w:val="footnote reference"/><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="FootnoteText">'
    '<w:name w:val="footnote text"/>'
    '<w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>'
    f'<w:rPr><w:rFonts w:ascii="{BODY_FONT}" w:hAnsi="{BODY_FONT}" w:eastAsia="{BODY_FONT}"/>'
    f'<w:sz w:val="{FOOT_SIZE.pt * 2:.0f}"/><w:szCs w:val="{FOOT_SIZE.pt * 2:.0f}"/></w:rPr></w:style>'
)


def inject_parts(docx_path: pathlib.Path, defs: dict[int, str]) -> None:
    tmp = docx_path.with_suffix(".tmp.docx")
    with zipfile.ZipFile(docx_path) as zin:
        names = zin.namelist()
        data = {n: zin.read(n) for n in names}

    def dec(b: bytes) -> str:
        return b.decode("utf-8")

    ct = dec(data["[Content_Types].xml"])
    if "footnotes+xml" not in ct:
        ct = ct.replace(
            "</Types>",
            '<Override PartName="/word/footnotes.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.wordprocessingml.footnotes+xml"/></Types>',
        )
    data["[Content_Types].xml"] = ct.encode("utf-8")

    rels = dec(data["word/_rels/document.xml.rels"])
    if "footnotes.xml" not in rels:
        used = re.findall(r'Id="rId(\d+)"', rels)
        rid = f"rId{max((int(x) for x in used), default=0) + 1}"
        rels = rels.replace(
            "</Relationships>",
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            f'relationships/footnotes" Target="footnotes.xml"/></Relationships>',
        )
    data["word/_rels/document.xml.rels"] = rels.encode("utf-8")

    styles = dec(data["word/styles.xml"])
    if "FootnoteReference" not in styles:
        styles = styles.replace("</w:styles>", FOOTNOTE_STYLES + "</w:styles>")
    data["word/styles.xml"] = styles.encode("utf-8")

    footnotes_bytes = build_footnotes_xml(defs).encode("utf-8")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for n in names:
            if n == "word/footnotes.xml":
                continue
            zout.writestr(n, data[n])
        zout.writestr("word/footnotes.xml", footnotes_bytes)
    shutil.move(str(tmp), str(docx_path))


def main() -> int:
    ap = argparse.ArgumentParser(description="Markdown → 带真页下注的法学论文 .docx")
    ap.add_argument("src", help="输入 Markdown 路径")
    ap.add_argument("dst", help="输出 .docx 路径")
    ap.add_argument("--original", default=None, help="可选：P9 原稿路径（用于强拦截输出指向原稿）")
    ap.add_argument("--bold-headings", action="store_true", help="对黑体标题额外叠加 w:b 加粗属性（默认关闭以避免伪粗体）")
    a = ap.parse_args()

    src_path = pathlib.Path(a.src)
    dst_path = pathlib.Path(a.dst)
    if is_same_physical_file(src_path, dst_path):
        print(f"错误：输出路径不能指向输入源文件（{dst_path}）", file=sys.stderr)
        return 1
    if a.original and is_same_physical_file(pathlib.Path(a.original), dst_path):
        print(f"错误：输出路径指向原稿同一文件（{dst_path}），拒绝写入", file=sys.stderr)
        return 1

    text = src_path.read_text(encoding="utf-8")
    body_lines, defs = extract_body_and_defs(text)
    body = "\n".join(body_lines)

    ref_nums = [int(n) for n in MARK.findall(body)]
    missing_defs = sorted({n for n in ref_nums if n not in defs})
    dup_refs = sorted({n for n in ref_nums if ref_nums.count(n) > 1})
    if missing_defs:
        print(f"错误：正文引用了未定义的脚注编号 {missing_defs}，拒绝生成损坏的 .docx", file=sys.stderr)
        return 1
    if dup_refs:
        print(f"错误：正文重复使用了同一脚注编号 {dup_refs}（OOXML 要求每处引用唯一 ID），请先跑 papercheck 修正", file=sys.stderr)
        return 1

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = sec.bottom_margin = Cm(2.54)
    sec.left_margin = sec.right_margin = Cm(3.18)

    normal = doc.styles["Normal"]
    style_font(normal, BODY_FONT, BODY_SIZE, bold=False)
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    normal.paragraph_format.line_spacing = LINE_SPACING
    normal.paragraph_format.space_after = Pt(0)

    black = RGBColor(0, 0, 0)
    for name, pt in (("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 12)):
        try:
            st = doc.styles[name]
            style_font(st, HEAD_FONT, Pt(pt), bold=a.bold_headings)
            st.font.color.rgb = black
        except KeyError:
            pass

    idx = 0
    while idx < len(body_lines):
        line = strip_html_comments(body_lines[idx]).strip()
        if not line or line == "---":
            idx += 1
            continue

        # Markdown 表格块（连续以 | 开头的行）
        if line.startswith("|") and idx + 1 < len(body_lines) and strip_html_comments(body_lines[idx + 1]).strip().startswith("|"):
            tbl_buf: list[str] = []
            while idx < len(body_lines) and strip_html_comments(body_lines[idx]).strip().startswith("|"):
                tbl_buf.append(strip_html_comments(body_lines[idx]))
                idx += 1
            render_markdown_table(doc, tbl_buf)
            continue

        if line.startswith("# "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(18)
            set_font(p.add_run(line[2:].strip()), HEAD_FONT, Pt(18), bold=a.bold_headings, color=black)
        elif line.startswith("#### "):
            p = doc.add_paragraph(style="Heading 3")
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(4)
            set_font(p.add_run(line[5:].strip()), HEAD_FONT, Pt(12), bold=a.bold_headings, color=black)
        elif line.startswith("### "):
            p = doc.add_paragraph(style="Heading 2")
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(6)
            set_font(p.add_run(line[4:].strip()), HEAD_FONT, Pt(12), bold=a.bold_headings, color=black)
        elif line.startswith("## "):
            p = doc.add_paragraph(style="Heading 1")
            p.paragraph_format.space_before = Pt(14)
            p.paragraph_format.space_after = Pt(8)
            set_font(p.add_run(line[3:].strip()), HEAD_FONT, Pt(14), bold=a.bold_headings, color=black)
        elif line.startswith(">"):
            quote_text = re.sub(r"^>\s*", "", line)
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Cm(0.85)
            p.paragraph_format.right_indent = Cm(0.85)
            add_text_with_marks(p, quote_text, font_name=QUOTE_FONT, font_size=BODY_SIZE)
        else:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            m_lbl = LABEL_LINE.match(line)
            if m_lbl:
                kind = re.sub(r"\s+", "", m_lbl.group(1))
                rest = m_lbl.group(2)
                set_font(p.add_run(f"{kind}："), HEAD_FONT, BODY_SIZE, bold=False, color=black)
                add_text_with_marks(p, rest, font_name=BODY_FONT, font_size=BODY_SIZE)
            else:
                first_line_indent_chars(p, 2)
                add_text_with_marks(p, line, font_name=BODY_FONT, font_size=BODY_SIZE)

        idx += 1

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    # 先写同目录临时文件并完成脚注注入，全部成功后再原子替换目标路径，失败绝不破坏已有合格 Word
    tmp_path = dst_path.parent / f".md2docx_tmp_{os.getpid()}_{secrets.token_hex(4)}.docx"
    try:
        doc.save(str(tmp_path))
        if defs:
            inject_parts(tmp_path, defs)
        os.replace(str(tmp_path), str(dst_path))
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    used = set(ref_nums)
    orphan = sorted(set(defs) - used)
    print(f"正文段落已写入 {dst_path}")
    print(f"脚注定义 {len(defs)} 条，正文实际引用 {len(used)} 条")
    if orphan:
        print(f"警告：以下脚注有定义但正文未引用：{orphan}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
