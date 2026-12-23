# -*- coding: utf-8 -*-
"""law-lit-workflow 内部共享 Markdown / PDF 文本工具（纯标准库，供各核心脚本复用）。"""
from __future__ import annotations

import re

FOOTNOTE_HEADING_RE = re.compile(r"^#{1,3}\s*(?:脚注|注释)\s*$")
FOOTNOTE_DEF_RE = re.compile(r"^\[\^(\d+)\]:\s*(.*)$")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)

PDF_HEADING_RE = re.compile(
    r"^(?:第[一二三四五六七八九十百千]+[章节条编]"
    r"|[一二三四五六七八九十]+[、.]"
    r"|\(?\d+(?:\.\d+)*[、.）)]"
    r"|[（(][一二三四五六七八九十\d]+[）)])"
)
PDF_TERMINAL = "。！？；：”’》」』）】…!?;:"


def strip_html_comments(text: str) -> str:
    """剥离行内及跨行 HTML 注释（如 <!-- parties: ... -->）。"""
    return HTML_COMMENT_RE.sub("", text)


def join_pdf_line(left: str, right: str) -> str:
    """将 PDF 断行拼回自然段，仅在相邻 ASCII 字母数字之间补单个空格。"""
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


def split_body_and_footnotes(
    text: str,
    *,
    preserve_multiline_defs: bool = False,
) -> tuple[list[str], dict[int, str], list[int], list[int], str | None]:
    """统一分离论文正文行与脚注定义（兼容 `## 脚注`/`## 注释`/无标题定义及多行续行）。

    Returns:
        (body_lines, defs, dup_defs, footnote_order, footnotes_header)
    """
    lines = text.splitlines()
    body_lines: list[str] = []
    defs: dict[int, str] = {}
    dup_defs: list[int] = []
    fn_order: list[int] = []
    fn_header: str | None = None

    in_fn_section = False
    cur_id: int | None = None
    cur_buf: list[str] = []

    def flush() -> None:
        nonlocal cur_id, cur_buf
        if cur_id is not None:
            if cur_id in defs:
                dup_defs.append(cur_id)
            else:
                fn_order.append(cur_id)
            if preserve_multiline_defs:
                defs[cur_id] = "\n".join(cur_buf).rstrip()
            else:
                defs[cur_id] = " ".join(x.strip() for x in cur_buf if x.strip()).strip()
            cur_id = None
            cur_buf = []

    for line in lines:
        if FOOTNOTE_HEADING_RE.match(line.strip()):
            flush()
            in_fn_section = True
            fn_header = line
            continue
        m = FOOTNOTE_DEF_RE.match(line)
        if m:
            flush()
            cur_id = int(m.group(1))
            cur_buf = [m.group(2)]
            continue
        if cur_id is not None:
            if line.startswith(("  ", "\t")):
                cur_buf.append(line)
                continue
            if not line.strip():
                flush()
                if not in_fn_section:
                    body_lines.append(line)
                continue
            flush()
        if not in_fn_section:
            body_lines.append(line)

    flush()
    return body_lines, defs, dup_defs, fn_order, fn_header
