# -*- coding: utf-8 -*-
"""law-lit-workflow 内部共享 Markdown / PDF / 校验与路径安全工具（纯标准库，供各核心脚本复用）。"""
from __future__ import annotations

import hashlib
import os
import pathlib
import re

REQUIRED_REVIEW_SCOPE = (
    "obligation_intensity",
    "applicability_conditions",
    "exceptions",
    "negation_scope",
    "subjects_and_parties",
)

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


def file_sha256(path: pathlib.Path) -> str:
    """计算文件原始字节的 SHA-256 十六进制校验值。"""
    h = hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_canonical_path(path: pathlib.Path) -> pathlib.Path:
    """解析相对路径、符号链接与目录联接（即使目标文件尚未创建也能解析已存在的父目录链）。"""
    p = pathlib.Path(path)
    if p.exists() or p.is_symlink():
        return p.resolve(strict=False)
    tail: list[str] = []
    cur = p
    while not cur.exists() and not cur.is_symlink():
        parent = cur.parent
        if parent == cur:
            break
        tail.append(cur.name)
        cur = parent
    base = cur.resolve(strict=False)
    for seg in reversed(tail):
        base = base / seg
    return base


def is_same_physical_file(a: pathlib.Path, b: pathlib.Path) -> bool:
    """判断两个路径是否指向同一底层文件（兼容相对路径、大小写、硬链接、符号链接与目录联接）。"""
    pa, pb = pathlib.Path(a), pathlib.Path(b)
    if pa.exists() and pb.exists():
        try:
            if os.path.samefile(pa, pb):
                return True
        except OSError:
            pass
    ca = os.path.normcase(os.path.normpath(str(resolve_canonical_path(pa))))
    cb = os.path.normcase(os.path.normpath(str(resolve_canonical_path(pb))))
    return ca == cb

