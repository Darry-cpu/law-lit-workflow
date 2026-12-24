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

# 乱码探测：PDF 字体缺少 ToUnicode 映射时（日本期刊 CID 字体、部分繁体扫描件常见），
# 抽取结果会落到亚美尼亚文、希伯来文、泰文、卡纳达文、IPA 扩展等生僻区段。
# 实测：pypdf 抽取的乱码日文稿生僻区段占比 73.4%，正常中日文稿 0.0%，阈值取 5% 足够区分。
ODD_BLOCK_RE = re.compile(
    r"[\u0250-\u02af\u0300-\u036f\u0370-\u03ff\u0400-\u04ff\u0530-\u058f\u0590-\u05ff"
    r"\u0600-\u06ff\u0700-\u074f\u0780-\u07bf\u0900-\u097f\u0b00-\u0b7f\u0c00-\u0c7f"
    r"\u0ce0-\u0cff\u0d00-\u0d7f\u0e00-\u0e7f\u10a0-\u10ff\u1d00-\u1dbf\u2200-\u22ff"
    r"\ufb00-\ufb06]"
)
CJK_KANA_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")


def garble_ratio(text: str) -> float:
    """生僻区段字符占比（仅计非空白字符）；用于判定 PDF 文本抽取是否不可用。"""
    chars = [c for c in (text or "") if not c.isspace()]
    if not chars:
        return 0.0
    return sum(1 for c in chars if ODD_BLOCK_RE.match(c)) / len(chars)


def cjk_ratio(text: str) -> float:
    """汉字与假名占比，用于辅助判断中日文文档是否抽取正常。"""
    chars = [c for c in (text or "") if not c.isspace()]
    if not chars:
        return 0.0
    return sum(1 for c in chars if CJK_KANA_RE.match(c)) / len(chars)


def garble_warning(text: str, threshold: float = 0.05) -> str:
    """文本乱码预警；未超阈值返回空串。调用方应把该文件转 OCR 或换可复制版本，不得当引注底本。"""
    ratio = garble_ratio(text)
    if ratio < threshold:
        return ""
    return (
        f"乱码预警：生僻区段字符占比 {ratio:.1%}（阈值 {threshold:.0%}），"
        "PDF 字体疑似缺少 Unicode 映射。该文件不得作为阅读与引注底本，"
        "请转 OCR 或改用原刊可复制版本重取，OCR 后须核对页图。"
    )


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

