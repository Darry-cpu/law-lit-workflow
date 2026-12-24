# -*- coding: utf-8 -*-
"""把 Markdown 正文中的半角双引号成对替换为中文全角引号（“ ”）。

保护规则（防止误改外文材料）：
  * 跳过代码块、行内代码、HTML 注释/标签、Markdown 链接与裸 URL；
  * 脚注定义按分号拆分，**仅转换含中文的片段**，纯外文片段（英/德/法/日）整段不动；
  * 即使在同一中文片段内，若引号内**不含汉字而含拉丁字母**（如英文题名 "The Right to Privacy"），
    也判为外文引语而保持原样；
  * 西文撇号（Harper's、L'État）、西文引号、« »、日文「」『』一律不触碰（本工具只处理半角双引号 `"`）。

用法::

    python fixquotes.py 文件.md [--check]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

FENCE = re.compile(r"^\s*(?:```|~~~)")
PROTECTED_SPAN = re.compile(r"(`[^`]+`|<!--.*?-->|<[^>]+>|\[[^\]]*\]\([^)]+\)|https?://[^\s)）】」』\"'“”]+)")
FOOTNOTE_DEF = re.compile(r"^\[\^\d+\]:")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_RE = re.compile(r"[A-Za-z]")
QUOTE_PAIR = re.compile(r'"([^"]*)"')


def _convert_quotes(text: str) -> tuple[str, int]:
    """在给定文本内成对转换半角双引号；外文引语保持原样。"""
    n = text.count('"')
    if n == 0:
        return text, 0
    if n % 2 != 0:
        return text, -1  # 奇数，异常

    replaced = 0

    def _repl(m: re.Match) -> str:
        nonlocal replaced
        inner = m.group(1)
        if not CJK_RE.search(inner) and LATIN_RE.search(inner):
            return m.group(0)  # 外文引语，保持半角原样
        replaced += 2
        return "\u201c" + inner + "\u201d"

    new_text = QUOTE_PAIR.sub(_repl, text)
    return new_text, replaced


def _split_on_semicolon(text: str) -> list[str]:
    """按分号拆分但保留分隔符，便于逐段判断语种。"""
    parts = re.split(r"([；;])", text)
    out: list[str] = []
    for p in parts:
        if p:
            out.append(p)
    return out


def process_line(line: str) -> tuple[str, int, bool]:
    """处理单行。返回 (新行, 替换个数, 是否引号数异常)。"""
    segments = PROTECTED_SPAN.split(line)
    is_footnote = bool(FOOTNOTE_DEF.match(line.strip()))

    replaced_total = 0
    odd = False
    out: list[str] = []
    for idx, seg in enumerate(segments):
        if idx % 2 == 1:  # 受保护片段原样保留
            out.append(seg)
            continue

        if is_footnote:
            chunks = []
            for chunk in _split_on_semicolon(seg):
                if chunk in ("；", ";"):
                    chunks.append(chunk)
                    continue
                if CJK_RE.search(chunk):
                    new_chunk, n_rep = _convert_quotes(chunk)
                    if n_rep == -1:
                        odd = True
                        chunks.append(chunk)
                        continue
                    replaced_total += n_rep
                    chunks.append(new_chunk)
                else:
                    chunks.append(chunk)  # 纯外文片段整段不动
            out.append("".join(chunks))
        else:
            new_seg, n_rep = _convert_quotes(seg)
            if n_rep == -1:
                odd = True
                out.append(seg)
                continue
            replaced_total += n_rep
            out.append(new_seg)

    return "".join(out), replaced_total, odd


def main() -> int:
    ap = argparse.ArgumentParser(description="半角双引号成对转中文弯引号（保护外文标点）")
    ap.add_argument("md", help="Markdown 文件路径")
    ap.add_argument("--check", action="store_true", help="只检查不修改（有未配对或残留半角引号返回 1，无残留返回 0）")
    a = ap.parse_args()

    path = pathlib.Path(a.md)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)

    out: list[str] = []
    fixed_lines = 0
    odd_lines: list[tuple[int, str]] = []
    total = 0
    in_fence = False

    for i, line in enumerate(lines, 1):
        if FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue
        new_line, n_rep, is_odd = process_line(line)
        if is_odd:
            odd_lines.append((i, line.strip()[:70]))
            out.append(line)
        elif n_rep > 0:
            out.append(new_line)
            total += n_rep
            fixed_lines += 1
        else:
            out.append(line)

    print(f"替换引号 {total} 个，涉及 {fixed_lines} 行")
    if odd_lines:
        print(f"\n引号数异常（奇数，未处理）的行 {len(odd_lines)} 处，需人工确认：")
        for i, snippet in odd_lines:
            print(f"  第{i}行: {snippet}")

    if a.check:
        if total > 0:
            print(f"✗ 检测到 {total} 个未转换的半角双引号（涉及 {fixed_lines} 行），请运行 fixquotes.py 修复。")
        return 0 if (not odd_lines and total == 0) else 1

    if odd_lines:
        print("\n存在异常行，未写入文件。修正后重跑。")
        return 1

    path.write_text("".join(out), encoding="utf-8", newline="")
    print(f"已写入 {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
