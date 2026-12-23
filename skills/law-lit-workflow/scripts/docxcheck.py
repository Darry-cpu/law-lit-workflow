# -*- coding: utf-8 -*-
"""核验 .docx 里的脚注是否为 Word 原生页下注，并校验正文违规加粗、标题颜色与 Markdown 符号残留。

用法::

    python docxcheck.py 文档.docx
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
import zipfile

import docx
from docx.shared import RGBColor

ALLOWED_BOLD_LABELS = ("摘要：", "关键词：")
MD_LEAK_RE = re.compile(r"(\*\*|####\s|\[\^\d+\]|\[[^\]]+\]\(https?://[^)]+\)|<!--)")


def main() -> int:
    ap = argparse.ArgumentParser(description="核验法学论文 .docx 真页下注四要件、加粗规范与标题颜色")
    ap.add_argument("docx", help="待校验的 .docx 文件路径")
    ap.add_argument("--allow-no-footnotes", action="store_true", help="允许无脚注文档通过")
    a = ap.parse_args()
    path = pathlib.Path(a.docx)

    print(f"文件：{path.name}  ({path.stat().st_size / 1024:.1f} KB)")

    ok = True
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        doc_xml = z.read("word/document.xml").decode("utf-8")
        refs = [int(x) for x in re.findall(r'<w:footnoteReference w:id="(\d+)"', doc_xml)]

        if "word/footnotes.xml" not in names:
            if refs or not a.allow_no_footnotes:
                print("✗ 缺少 word/footnotes.xml —— 脚注不是真页下注")
                return 1
            notes: list[int] = []
            seps: list[str] = []
            ct_ok = True
            rels_ok = True
        else:
            ft = z.read("word/footnotes.xml").decode("utf-8")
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

    d = docx.Document(str(path))
    paras = [p for p in d.paragraphs if p.text.strip()]
    print(f"\n可正常打开：是；非空段落数：{len(paras)}")
    if paras:
        print(f"首段：{paras[0].text[:50]}")
        print(f"末段：{paras[-1].text[:60]}")

    # 核查标题层级、标题颜色（严禁主题蓝）与正文违规加粗/Markdown 残留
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
