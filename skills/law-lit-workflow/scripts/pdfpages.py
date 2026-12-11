# -*- coding: utf-8 -*-
"""按 PDF 物理页切分文本、标注印刷页码，并修复抽取造成的断行，供精读取页码锚点。

用法::

    python pdfpages.py 输出.md 输入.pdf --start 171 --expect 11
    python pdfpages.py 输出.md 输入.pdf --start 16 --expect 15 --allow-mismatch
    python pdfpages.py 输出.md 输入.pdf --start 16 --expect 15 --no-fix
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

from pypdf import PdfReader

PAGENUM = re.compile(r"^[—\-–\s]*\d{1,4}[—\-–\s]*$")
HEADING = re.compile(
    r"^(?:第[一二三四五六七八九十百千]+[章节条编]"
    r"|[一二三四五六七八九十]+[、.]"
    r"|\(?\d+(?:\.\d+)*[、.）)]"
    r"|[（(][一二三四五六七八九十\d]+[）)])"
)
TERMINAL = "。！？；：”’》」』）】…!?;:"


def _join(left: str, right: str) -> str:
    if (
        left
        and right
        and left[-1].isascii()
        and left[-1].isalnum()
        and right[0].isascii()
        and right[0].isalnum()
    ):
        return left + " " + right
    return left + right


def fix_lines(text: str) -> str:
    """仅在页面首尾剥离独立页码行（保留页中表格/统计数字行），并将碎行拼回段落。"""
    non_empty = [raw.strip() for raw in text.splitlines() if raw.strip()]
    if non_empty and PAGENUM.fullmatch(non_empty[0]):
        non_empty = non_empty[1:]
    if non_empty and PAGENUM.fullmatch(non_empty[-1]):
        non_empty = non_empty[:-1]

    out: list[str] = []
    for line in non_empty:
        # 独立阿拉伯数字行（如表格单元格）不并入上一段文字，也绝不盲删；仅单字/标点碎行并回
        is_pure_num = line.isdigit()
        if (
            out
            and not is_pure_num
            and ((len(line) <= 2) or not out[-1].endswith(tuple(TERMINAL)))
            and not HEADING.match(line)
            and not HEADING.match(out[-1])
        ):
            out[-1] = _join(out[-1], line)
        else:
            out.append(line)
    return "\n\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="PDF 物理页→印刷页锚点映射")
    ap.add_argument("output", help="输出的带页码锚点 Markdown 路径")
    ap.add_argument("pdf", help="输入 PDF 文件路径")
    ap.add_argument("--start", type=int, default=None, help="第 1 个物理页对应的印刷页码（省略按 1 计）")
    ap.add_argument("--expect", type=int, default=None, help="预期物理页数，不一致时默认返回非零退出码")
    ap.add_argument("--allow-mismatch", action="store_true", help="物理页数与 --expect 不符时仍写文件并返回 0")
    ap.add_argument("--no-fix", action="store_true", help="关闭断行修复，保留原始抽取结果")
    a = ap.parse_args()

    reader = PdfReader(a.pdf)
    pages = reader.pages
    n = len(pages)
    name = pathlib.Path(a.pdf).name

    first = a.start if a.start is not None else 1
    last = first + n - 1
    ok = a.expect is None or n == a.expect
    if not ok:
        print(
            f"警告 {name}: 实际 {n} 页 != 预期 {a.expect} 页，"
            f"物理页与印刷页可能不是一一对应（常见于附带整期英文目录页），请核查首页与末页！",
            file=sys.stderr,
            flush=True,
        )
    print(f"{'OK ' if ok else '?? '}{name}: {n} 页 -> 印刷页 {first}-{last}")

    parts: list[str] = []
    for i, page in enumerate(pages):
        label = first + i
        text = (page.extract_text() or "").strip()
        if not a.no_fix:
            text = fix_lines(text)
        parts.append(f"\n\n<!-- ===== 印刷页 {label} ===== -->\n\n{text}")

    out_path = pathlib.Path(a.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(parts).lstrip("\n") + "\n", encoding="utf-8", newline="\n")

    if not ok and not a.allow_mismatch:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
