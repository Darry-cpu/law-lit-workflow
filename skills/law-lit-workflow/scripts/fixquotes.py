# -*- coding: utf-8 -*-
"""把 Markdown 正文中的半角双引号成对替换为中文全角引号（“ ”），自动跳过代码块、行内代码与 HTML 注释/标签。

用法::

    python fixquotes.py 文件.md [--check]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

FENCE = re.compile(r"^\s*(?:```|~~~)")
PROTECTED_SPAN = re.compile(r"(`[^`]+`|<!--.*?-->|<[^>]+>|\[[^\]]*\]\([^)]+\))")


def replace_line_quotes(line: str) -> tuple[str, int, bool]:
    """对单行非保护区段内的半角双引号成对替换。返回 (新行, 替换个数, 是否为奇数异常)。"""
    segments = PROTECTED_SPAN.split(line)
    quote_count = sum(seg.count('"') for idx, seg in enumerate(segments) if idx % 2 == 0)
    if quote_count == 0:
        return line, 0, False
    if quote_count % 2 != 0:
        return line, 0, True

    open_next = True
    replaced = 0
    out: list[str] = []
    for idx, seg in enumerate(segments):
        if idx % 2 == 1:
            out.append(seg)
            continue
        buf: list[str] = []
        for ch in seg:
            if ch == '"':
                buf.append("\u201c" if open_next else "\u201d")
                open_next = not open_next
                replaced += 1
            else:
                buf.append(ch)
        out.append("".join(buf))
    return "".join(out), replaced, False


def main() -> int:
    ap = argparse.ArgumentParser(description="半角双引号成对转中文弯引号")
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
        new_line, n_rep, is_odd = replace_line_quotes(line)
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
