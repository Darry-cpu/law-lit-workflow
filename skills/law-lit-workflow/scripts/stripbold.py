# -*- coding: utf-8 -*-
"""去掉论文正文里的行内加粗标记，只保留并规范化「**摘要**：」「**关键词**：」两个标签。

用法::

    python stripbold.py 文件.md [--check]
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

LABEL = re.compile(r"^(\*\*\s*(摘\s*要|关\s*键\s*词)\s*[：:]?\s*\*\*\s*[：:]?\s*)(.*)$", re.S)
FENCE = re.compile(r"^\s*(?:```|~~~)")


def strip_inline_bold(s: str) -> tuple[str, int]:
    """仅跳过行内反引号代码段，清除其余 ** 加粗标记。"""
    parts = re.split(r"(`[^`]+`)", s)
    removed = 0
    out: list[str] = []
    for idx, seg in enumerate(parts):
        if idx % 2 == 1:
            out.append(seg)
        else:
            c = seg.count("**")
            removed += c
            out.append(seg.replace("**", ""))
    return "".join(out), removed


def main() -> int:
    ap = argparse.ArgumentParser(description="清除论文正文 ** 加粗标记（保留摘要/关键词标签）")
    ap.add_argument("md", help="Markdown 文件路径")
    ap.add_argument("--check", action="store_true", help="只报告不修改（若存在违规加粗则返回 1）")
    a = ap.parse_args()

    path = pathlib.Path(a.md)
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)

    out: list[str] = []
    stripped = 0
    lines_touched = 0
    kept_labels: list[str] = []
    in_fence = False

    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence or line.lstrip().startswith("<!--"):
            out.append(line)
            continue

        m = LABEL.match(line)
        if m:
            raw_kind = re.sub(r"\s+", "", m.group(2))
            canonical_head = f"**{raw_kind}**："
            kept_labels.append(canonical_head)
            cleaned_rest, n = strip_inline_bold(m.group(3))
            if n or m.group(1) != canonical_head:
                stripped += n
                if n:
                    lines_touched += 1
            out.append(canonical_head + cleaned_rest)
            continue

        cleaned, n = strip_inline_bold(line)
        if n:
            stripped += n
            lines_touched += 1
        out.append(cleaned)

    print(f"移除加粗标记 {stripped} 个，涉及 {lines_touched} 行")
    print(f"保留的标签：{kept_labels}")

    if a.check:
        return 0 if stripped == 0 else 1

    path.write_text("".join(out), encoding="utf-8", newline="")
    print(f"已写入 {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
