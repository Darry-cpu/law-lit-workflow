# -*- coding: utf-8 -*-
"""核对论文 Markdown 的硬性指标：正文字数、摘要区间与禁语、关键词个数与溯源、脚注闭环、结论规范。

用法::

    python papercheck.py 论文.md
    python papercheck.py 学位论文.md --thesis
    python papercheck.py 论文.md --min-chars 10000 --max-chars 18000
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

MARK = re.compile(r"\[\^(\d+)\]")
DEF_HEAD = re.compile(r"^\[\^(\d+)\]:\s*(.*)$")
FOOTNOTE_HEADING = re.compile(r"^#{1,3}\s*(?:脚注|注释)\s*$")
HAN = re.compile(r"[\u3007\u4e00-\u9fff]")

ABSTRACT_LINE = re.compile(r"^\*\*\s*摘\s*要\s*[：:]?\s*\*\*\s*[：:]?\s*(.*)$")
KEYWORDS_LINE = re.compile(r"^\*\*\s*关\s*键\s*词\s*[：:]?\s*\*\*\s*[：:]?\s*(.*)$")

LIST_ITEM = re.compile(
    r"^\s*(?:[-*+]\s|\d+[.、）)]\s*\S|[（(]\d+[）)]\s*\S|[一二三四五六七八九十]+[、．.]\s*\S)"
)
# 观点宣告式第一人称（正文 ≤3 处可容忍）
FIRST_PERSON = (
    "本文认为", "笔者认为", "笔者以为", "本文以为", "本文与之相比",
    "本文相比", "如本文所述", "正如本文所述", "本文所言", "本文所主张",
)
# 摘要禁语（零自我指称铁律）
ABSTRACT_FORBIDDEN = (
    "本文", "作者", "笔者", "文章", "本研究", "本论文", "文中", "研究表明",
)
# 纯客套语（零容忍）
BOILERPLATE = ("批评指正", "如有不妥", "不揣浅陋", "乞正于方家", "祈请斧正")


def to_zh(s: str) -> str:
    """去掉脚注标记与非汉字数字字符，只留可比对的正文内容。"""
    s = re.sub(r"\[\^\d+\]", "", s)
    return re.sub(r"[^0-9\u3007\u4e00-\u9fff]", "", s)


def split_body_and_footnotes(text: str) -> tuple[list[str], dict[int, str], list[int]]:
    """剥离正文行与脚注定义（兼容有无 '## 脚注/注释' 标题及多行缩进续行）。"""
    lines = text.splitlines()
    body_lines: list[str] = []
    defs: dict[int, str] = {}
    dup_defs: list[int] = []

    in_fn_section = False
    cur_id: int | None = None
    cur_buf: list[str] = []

    def flush() -> None:
        nonlocal cur_id, cur_buf
        if cur_id is not None:
            if cur_id in defs:
                dup_defs.append(cur_id)
            defs[cur_id] = " ".join(x.strip() for x in cur_buf if x.strip()).strip()
            cur_id = None
            cur_buf = []

    for line in lines:
        if FOOTNOTE_HEADING.match(line.strip()):
            flush()
            in_fn_section = True
            continue
        m = DEF_HEAD.match(line)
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
    return body_lines, defs, dup_defs


def find_conclusion(lines: list[str]) -> tuple[int | None, int | None]:
    """返回结论章（标题含 结论/结语/总结，且非「脚注/注释」）的行区间 [start, end)。"""
    start, level = None, None
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s*(.+)$", line)
        if start is None:
            if (
                m
                and not re.search(r"脚注|注释", m.group(2))
                and re.search(r"结论|结语|总结", m.group(2))
            ):
                start, level = i, len(m.group(1))
        elif m and level is not None and len(m.group(1)) <= level:
            return start, i
    if start is not None:
        return start, len(lines)
    return None, None


def common_spans(x: str, y: str, w: int) -> list[str]:
    """在 x 中找同时是 y 连续子串的极大相同片段（长度 ≥ w）。"""
    if len(x) < w or len(y) < w:
        return []
    yset = {y[i:i + w] for i in range(len(y) - w + 1)}
    spans: list[str] = []
    i = 0
    while i <= len(x) - w:
        if x[i:i + w] in yset:
            j = i + w + 1
            while j <= len(x) and x[i:j] in y:
                j += 1
            span = x[i:j - 1]
            if len(span) >= w:
                spans.append(span)
            i = j - 1
        else:
            i += 1
    return spans


def main() -> int:
    ap = argparse.ArgumentParser(description="核对法学论文 Markdown 硬性指标")
    ap.add_argument("md", help="待校验的 Markdown 文件路径")
    ap.add_argument("--thesis", action="store_true", help="学位论文模式（摘要上限放宽至 500 字）")
    ap.add_argument("--min-abstract", type=int, default=300, help="摘要最小字符数（默认 300）")
    ap.add_argument("--max-abstract", type=int, default=None, help="摘要最大字符数（默认期刊 400 / 学位 500）")
    ap.add_argument("--min-chars", type=int, default=0, help="正文最少汉字数（0 表示不限）")
    ap.add_argument("--max-chars", type=int, default=0, help="正文最多汉字数（0 表示不限）")
    ap.add_argument("--no-keyword-trace", action="store_true", help="不强制要求每个关键词原样出现在摘要中")
    ap.add_argument("--allow-overlap", action="store_true", help="将结论与摘要/正文连续雷同降级为提示而非报错")
    a = ap.parse_args()

    max_abs = a.max_abstract if a.max_abstract is not None else (500 if a.thesis else 400)
    min_abs = a.min_abstract

    text = pathlib.Path(a.md).read_text(encoding="utf-8")
    lines, defs, dup_defs = split_body_and_footnotes(text)
    body = "\n".join(lines)

    abstract = ""
    keywords_raw = ""
    keep: list[str] = []
    for line in lines:
        s = line.strip()
        if not s or s == "---" or s.startswith("# ") or (s.startswith("<!--") and s.endswith("-->")):
            continue
        m_abs = ABSTRACT_LINE.match(s)
        if m_abs:
            abstract = m_abs.group(1).strip()
            continue
        m_kw = KEYWORDS_LINE.match(s)
        if m_kw:
            keywords_raw = m_kw.group(1).strip()
            continue
        keep.append(line)

    body_text = "\n".join(keep)
    han = len(HAN.findall(body_text))
    markers = MARK.findall(body)
    nums = [int(n) for n in markers]

    problems: list[str] = []

    # 1) 结论章检查
    c_start, c_end = find_conclusion(lines)
    if c_start is None:
        print("结论章：未找到标题含「结论/结语/总结」的章节，跳过结论检查（请人工确认章节命名）")
    else:
        c_lines = lines[c_start + 1:c_end]
        c_zh = to_zh("\n".join(c_lines))
        n_list = sum(1 for ln in c_lines if LIST_ITEM.match(ln))
        print(f"结论章：{lines[c_start].strip()}  行数 {len(c_lines)}  列表项 {n_list}")
        if n_list:
            problems.append(
                f"结论章出现分点罗列（{n_list} 行列表项）——法学论文结论须用连贯段落"
                f"收拢为一两个核心命题，禁止分点罗列"
            )
        other_lines = [
            ln for idx, ln in enumerate(lines)
            if not (c_start <= idx < (c_end or len(lines)))
            and not ABSTRACT_LINE.match(ln.strip())
            and not KEYWORDS_LINE.match(ln.strip())
        ]
        other_zh = to_zh("\n".join(other_lines))
        abs_hits = common_spans(c_zh, to_zh(abstract), 14)
        if abs_hits:
            msg = (
                f"结论与摘要存在 ≥14 字连续雷同（{len(abs_hits)} 处），如：「{abs_hits[0]}」"
                f"——摘要与结论分工不同，须改写消除实质重复"
            )
            if a.allow_overlap:
                print(f"提示：{msg}")
            else:
                problems.append(msg)
        body_hits = common_spans(c_zh, other_zh, 20)
        if body_hits:
            msg = (
                f"结论与正文其他部分存在 ≥20 字连续雷同（{len(body_hits)} 处），如：「{body_hits[0]}」"
                f"——结论只做收拢提升不复述正文，须改写消除实质重复"
            )
            if a.allow_overlap:
                print(f"提示：{msg}")
            else:
                problems.append(msg)

    # 2) 人称与客套语计数
    n_fp = sum(body_text.count(p) for p in FIRST_PERSON)
    bp_hits = {p: body_text.count(p) for p in BOILERPLATE if body_text.count(p)}
    print(f"观点宣告式第一人称（正文）：{n_fp} 处  要求 ≤3  {'OK' if n_fp <= 3 else '超限'}")
    print(f"纯客套语（正文）：{sum(bp_hits.values())} 处  要求 0  {'OK' if not bp_hits else bp_hits}")
    if n_fp > 3:
        problems.append(
            f"观点宣告式第一人称出现 {n_fp} 处（>3）——「本文认为／笔者认为／本文与之相比」"
            f"应改为无人称表述（由此可见／上述分析表明）"
        )
    if bp_hits:
        problems.append(f"出现纯客套语 {bp_hits}——「批评指正／如有不妥」类一律删除")

    # 3) 正文字数
    char_status = "OK"
    if a.min_chars and han < a.min_chars:
        char_status = f"不足（要求 ≥{a.min_chars}）"
        problems.append(f"正文汉字数 {han} 低于下限 {a.min_chars}")
    elif a.max_chars and han > a.max_chars:
        char_status = f"超限（要求 ≤{a.max_chars}）"
        problems.append(f"正文汉字数 {han} 超过上限 {a.max_chars}")
    print(f"正文汉字数（不含标题/摘要/关键词/脚注）：{han}  {char_status}")

    # 4) 摘要长度与禁语
    abs_len = len(abstract)
    abs_ok = (min_abs <= abs_len <= max_abs) if abstract else False
    abs_label = "OK" if abs_ok else ("缺失" if not abstract else ("过短" if abs_len < min_abs else "超限"))
    print(f"摘要长度（含标点，按字符计）：{abs_len}  要求 {min_abs}～{max_abs}  {abs_label}")
    if not abstract:
        problems.append("未检测到「**摘要**：」段落")
    elif not abs_ok:
        problems.append(f"摘要长度为 {abs_len} 字符，不在要求区间 {min_abs}～{max_abs} 内")

    if abstract:
        abs_self = {w: abstract.count(w) for w in ABSTRACT_FORBIDDEN if abstract.count(w)}
        if abs_self:
            problems.append(f"摘要违反零自我指称禁语铁律，出现禁用词：{abs_self}")
        if MARK.search(abstract):
            problems.append("摘要中不得包含脚注引用标记")

    # 5) 关键词数量、分隔符与摘要溯源
    kw_items = [k.strip() for k in re.split(r"[；;]", keywords_raw.rstrip("。；; ")) if k.strip()]
    if len(kw_items) <= 1 and re.search(r"[、，,]", keywords_raw):
        problems.append(f"关键词须使用中文分号「；」分隔，当前为：「{keywords_raw}」")
        kw_items = [k.strip() for k in re.split(r"[；;、，,]", keywords_raw.rstrip("。；; ")) if k.strip()]
    kw_ok = 3 <= len(kw_items) <= 5
    print(f"关键词：{keywords_raw or '（空）'}  （{len(kw_items)} 个，要求 3～5 个）  {'OK' if kw_ok else '不合规'}")
    if not kw_items:
        problems.append("未检测到「**关键词**：」或关键词为空")
    elif not kw_ok:
        problems.append(f"关键词个数为 {len(kw_items)} 个，须在 3～5 个之间")
    if kw_items and abstract and not a.no_keyword_trace:
        untraced = [k for k in kw_items if k not in abstract]
        if untraced:
            problems.append(f"以下关键词未在摘要中出现（须可溯源）：{untraced}")

    # 6) 脚注闭环
    print(f"脚注标记数（正文中）：{len(nums)}")
    print(f"脚注定义数：{len(defs)}")
    if dup_defs:
        problems.append(f"脚注定义区存在重复编号：{sorted(set(dup_defs))}")
    if len(set(nums)) != len(nums):
        dup = sorted({n for n in nums if nums.count(n) > 1})
        problems.append(f"正文中重复引用的脚注编号：{dup}")
    if nums != sorted(nums):
        problems.append("正文中脚注编号未按升序出现")
    missing_def = [n for n in nums if n not in defs]
    if missing_def:
        problems.append(f"正文有标记但无脚注定义：{missing_def}")
    orphan = [k for k in sorted(defs) if k not in nums]
    if orphan:
        problems.append(f"有脚注定义但正文无标记：{orphan}")
    expected = list(range(1, len(nums) + 1))
    if sorted(nums) != expected:
        gaps = [i for i in expected if i not in nums]
        problems.append(f"脚注编号不连续，缺号：{gaps}")

    if problems:
        print("\n发现问题：")
        for p in problems:
            print("  - " + p)
        return 1

    print("\n校验通过：摘要、关键词、结论规范与脚注编号闭环全部合规。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
