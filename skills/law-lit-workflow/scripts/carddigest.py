# -*- coding: utf-8 -*-
"""把一批精读卡按指定章节抽成浓缩档，供字段齐备性自查与分组压缩使用。

用法::

    python carddigest.py 卡片目录 -o 输出.md --sections 0,3,5,6
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

# 仅匹配二级大节（## 0. / ## 9.），避免 ### 9.1 / ### 9.2 覆盖大节内容
SECTION = re.compile(r"^##\s+(\d+)[.、．\s]")


def split_sections(text: str) -> dict[str, str]:
    """按 '## N.' 或 '## N、' 标题切分为 {编号: 正文}。"""
    parts: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            if current is not None:
                parts[current] = "\n".join(buf).strip()
            current = m.group(1)
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        parts[current] = "\n".join(buf).strip()
    return parts


def main() -> int:
    ap = argparse.ArgumentParser(description="精读卡指定章节批量抽取")
    ap.add_argument("cards", help="精读卡所在目录")
    ap.add_argument("-o", "--output", required=True, help="输出浓缩 Markdown 文件路径")
    ap.add_argument("--sections", default="0,3,5,6", help="要抽取的章节编号，逗号分隔")
    ap.add_argument("--pattern", default="*.md", help="卡片文件匹配模式")
    a = ap.parse_args()

    want = [s.strip() for s in a.sections.split(",") if s.strip()]
    cards_dir = pathlib.Path(a.cards)
    if not cards_dir.is_dir():
        print(f"错误：卡片目录不存在：{cards_dir}", file=sys.stderr)
        return 1

    cards = sorted(p for p in cards_dir.glob(a.pattern) if not p.name.startswith("_"))
    if not cards:
        print(f"警告：目录 {cards_dir} 下未找到匹配的精读卡（{a.pattern}）", file=sys.stderr)
        return 1

    out: list[str] = []
    for card in cards:
        sections = split_sections(card.read_text(encoding="utf-8"))
        body = [f"\n# ===== {card.stem} ====="]
        for key in want:
            if key in sections:
                body.append(f"\n## {key}\n{sections[key]}")
        if len(body) > 1:
            out.append("\n".join(body))
        print(f"{card.name}: " + (", ".join(k for k in want if k in sections) or "（无匹配章节）"))

    out_path = pathlib.Path(a.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"\n共 {len(out)} 张卡 -> {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
