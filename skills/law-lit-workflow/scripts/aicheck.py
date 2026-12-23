# -*- coding: utf-8 -*-
"""法学论文 AI 腔与知网 AIGC 滑窗高危信号机械诊断脚本（P9.4 / P9.5 辅助工具）。

特点：
1. 自动跳过法学四大绝对只读区：
   - 法条/文献块引用（Markdown `> ` 段落）；
   - 正文中文双引号内的直接引文（`“...”`）；
   - 脚注定义区（`[^n]: ...` 与 `## 脚注/注释` 之后全部内容）；
   - 代码块、HTML 注释与纯数值/统计回归表格。
2. 精准检出 4 类核心信号（参考 legal-paper-framework-humanizer-zh 与 mengxizhuo/fuckAIGC）：
   - [A] 工程黑话与法学硬禁用词（含“界分”“生成链条”等）；
   - [B] 现代 LLM 优雅润色陷阱词（知网高 AI 概率书面语）；
   - [C] 空泛二元对照套话、英文直译双破折号（——…——）与英文被动腔（需要被/应当被）；
   - [D] 知网 250–350 字滑窗连坐高危区（≥150 字文字论述总结大表、连续 ≥4 个四字格顿号串、短冒号总分引语）。
3. 默认只输出结构化诊断报告（退出码 0，避免误杀作者有意保留的合法用语）；
   加 `--strict` 参数时按阈值执行硬拦截（适合知网过检档终验）。

用法::

    python scripts/aicheck.py output/论文_去AI味版.md
    python scripts/aicheck.py output/论文_降AIGC版.md --strict
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

FOOTNOTE_HEADING = re.compile(r"^#{1,3}\s*(?:脚注|注释)\s*$")
DEF_HEAD = re.compile(r"^\[\^(\d+)\]:\s*(.*)$")
HAN_RE = re.compile(r"[\u3007\u4e00-\u9fff]")
NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")

# A. 工程黑话与法学硬禁用词
HARD_FORBIDDEN_TERMS = ("界分", "生成链条")
ENGINEERING_JARGON = (
    "抓手", "闭环", "赋能", "接口", "落地", "回填", "底盘", "工具箱",
    "场景化", "颗粒度", "画像", "模块群", "矩阵", "作用边界", "聚合效应",
    "内容供给", "聚焦于", "夯实", "助推", "掣肘", "共建共管",
    "深度与广度", "纵向延伸", "横向扩展",
)

# B. 现代 LLM 优雅润色陷阱词（知网高 AI 概率词）
LLM_POLISH_TRAPS = (
    "仍显不足", "尚不充分", "零星片段", "未能全面获取", "精细程度",
    "存在一定差异", "存在一定限度", "侧重于", "所蕴含的", "尚难以充分",
    "实用价值", "灵活安排", "贴合实际需求", "难以得到保障",
    "在较大程度上", "有效扩大", "提升空间", "予以落实", "奠定基础",
    "针对上述问题", "有待加强", "得以摆脱", "极大程度上",
)

# C. 空泛二元对照套话、英文直译双破折号与英文被动腔
RHETORICAL_BINARY_PATTERNS = [
    ("空泛对照「本质上是…远超…」", re.compile(r"本质上是.{1,40}远超")),
    ("空泛对照「不单在于…更体现在…」", re.compile(r"不单在于.{1,40}更体现在")),
    ("空泛对照「既显/既有…又不失/不缺…」", re.compile(r"既(?:显|有).{1,30}又不(?:失|缺)")),
    ("空泛转折「虽然…但在…提升空间」", re.compile(r"虽然.{1,50}但在.{1,40}提升空间")),
]
DOUBLE_DASH_RE = re.compile(r"——[^。\n]{2,40}——")
ENGLISH_PASSIVE_RE = re.compile(r"(?:需要被|应当被|必须被|值得被)[\u4e00-\u9fff]{2,8}")

# D. 知网滑窗连坐特征（严格匹配连续 >=4 个四字格顿号项，防把长词截断误报如“量刑或自”）
FOUR_CHAR_CHAIN_RE = re.compile(
    r"(?:(?<![\u4e00-\u9fff])|(?<=[在的对为呈含有]))(?:[\u4e00-\u9fff]{4}、){3,}[\u4e00-\u9fff]{4}(?![\u4e00-\u9fff])"
)
COLON_LEAD_RE = re.compile(
    r"(?:表现在|体现在|包括|遵循|主要有|分为|涵盖)(?:以下)?[一二三四五六七八九十\d两几多]*(?:个)?(?:方面|点|原则|维度|层面|特征|路径)[：:]\s*$"
)
QUOTE_RE = re.compile(r"“[^”\n]*”")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->")
CODE_INLINE_RE = re.compile(r"`[^`]*`")
FN_MARK_RE = re.compile(r"\[\^\d+\]")


def strip_protected_inline(line: str) -> str:
    """剔除正文行中的中文双引号直接引文、行内代码、HTML 注释与脚注标号，保护原引文不被误报。"""
    s = HTML_COMMENT_RE.sub("", line)
    s = CODE_INLINE_RE.sub("", s)
    s = QUOTE_RE.sub("“”", s)
    s = FN_MARK_RE.sub("", s)
    return s


def extract_body_lines_with_lineno(text: str) -> list[tuple[int, str]]:
    """剥离脚注区、代码块与法条块引用，返回 [(1-based 行号, 原始行)]。"""
    raw_lines = text.splitlines()
    kept: list[tuple[int, str]] = []
    in_fn_section = False
    in_fn_def = False
    in_fence = False

    for idx, line in enumerate(raw_lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if FOOTNOTE_HEADING.match(stripped):
            in_fn_section = True
            in_fn_def = False
            continue
        if DEF_HEAD.match(line):
            in_fn_def = True
            continue
        if in_fn_def:
            if line.startswith(("  ", "\t")):
                continue
            if not stripped:
                in_fn_def = False
                continue
            in_fn_def = False
        if in_fn_section:
            continue
        # 跳过法条/文献块引用
        if stripped.startswith(">"):
            continue
        kept.append((idx, line))
    return kept


def parse_markdown_tables(body_lines: list[tuple[int, str]]) -> list[dict]:
    """提取正文 Markdown 表格，区分纯数值/参数表与文字论述型总结大表。"""
    tables: list[dict] = []
    i = 0
    n = len(body_lines)
    while i < n:
        ln_no, line = body_lines[i]
        if "|" in line and line.strip().startswith("|") and line.strip().endswith("|"):
            start_ln = ln_no
            rows: list[tuple[int, list[str]]] = []
            while i < n:
                r_no, r_line = body_lines[i]
                st = r_line.strip()
                if not (st.startswith("|") and st.endswith("|")):
                    break
                # 跳过分隔线行 |---|---|
                cells = [c.strip() for c in st.strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                    rows.append((r_no, cells))
                i += 1
            if len(rows) >= 2:
                # 忽略表头，统计数据单元格的汉字与数字占比
                data_cells = [c for _, cs in rows[1:] for c in cs]
                all_cells = [c for _, cs in rows for c in cs]
                all_text = " ".join(all_cells)
                data_text = " ".join(data_cells)
                han_count = len(HAN_RE.findall(all_text))
                data_han = len(HAN_RE.findall(data_text))
                data_num_tokens = len(NUM_RE.findall(data_text))
                # 若数据单元格中 55% 以上以纯数值/符号为主，或总汉字很少，判定为数值/参数表
                non_empty_data = [c for c in data_cells if c]
                numeric_cells = sum(
                    1
                    for c in non_empty_data
                    if len(HAN_RE.findall(c)) <= 2 and bool(NUM_RE.search(c))
                )
                is_numeric = (
                    (bool(non_empty_data) and (numeric_cells / len(non_empty_data) >= 0.45))
                    or (data_han < 60 and data_num_tokens >= 6)
                )
                long_cells = [
                    (r_no, c[:30] + ("…" if len(c) > 30 else ""))
                    for r_no, cs in rows[1:]
                    for c in cs
                    if len(HAN_RE.findall(strip_protected_inline(c))) >= 25
                ]
                dense_dunhao_cells = sum(
                    1
                    for c in data_cells
                    if strip_protected_inline(c).count("、") >= 3
                )
                cleaned_data = strip_protected_inline(data_text)
                has_table_ai_risk = (
                    bool(FOUR_CHAR_CHAIN_RE.search(cleaned_data))
                    or any(t in cleaned_data for t in (*HARD_FORBIDDEN_TERMS, *ENGINEERING_JARGON, *LLM_POLISH_TRAPS))
                    or dense_dunhao_cells >= 2
                )
                tables.append({
                    "start_line": start_ln,
                    "row_count": len(rows),
                    "han_count": han_count,
                    "is_numeric": is_numeric,
                    "long_cells": long_cells,
                    "has_ai_risk": has_table_ai_risk,
                })
        else:
            i += 1
    return tables


def analyze_markdown(text: str) -> dict:
    body_lines = extract_body_lines_with_lineno(text)

    hard_hits: list[tuple[int, str]] = []
    jargon_hits: list[tuple[int, str]] = []
    polish_hits: list[tuple[int, str]] = []
    syntax_hits: list[tuple[int, str, str]] = []
    four_char_hits: list[tuple[int, str]] = []
    colon_lead_hits: list[tuple[int, str]] = []

    for ln_no, raw in body_lines:
        stripped = raw.strip()
        if not stripped or stripped == "---":
            continue
        cleaned = strip_protected_inline(raw)

        for term in HARD_FORBIDDEN_TERMS:
            if term in cleaned:
                hard_hits.append((ln_no, term))
        for term in ENGINEERING_JARGON:
            if term in cleaned:
                jargon_hits.append((ln_no, term))
        for term in LLM_POLISH_TRAPS:
            if term in cleaned:
                polish_hits.append((ln_no, term))

        for label, pat in RHETORICAL_BINARY_PATTERNS:
            m = pat.search(cleaned)
            if m:
                syntax_hits.append((ln_no, label, m.group(0)))
        for m in DOUBLE_DASH_RE.finditer(cleaned):
            syntax_hits.append((ln_no, "英文直译双破折号", m.group(0)))
        for m in ENGLISH_PASSIVE_RE.finditer(cleaned):
            syntax_hits.append((ln_no, "英文被动腔", m.group(0)))

        for m in FOUR_CHAR_CHAIN_RE.finditer(cleaned):
            four_char_hits.append((ln_no, m.group(0)))

        # 20–65 字短冒号总分过渡句（非标题、非表格）
        if (
            not stripped.startswith("#")
            and not stripped.startswith("|")
            and 8 <= len(HAN_RE.findall(cleaned)) <= 65
            and COLON_LEAD_RE.search(cleaned.strip())
        ):
            colon_lead_hits.append((ln_no, stripped[:50]))

    tables = parse_markdown_tables(body_lines)
    prose_tables = [t for t in tables if (not t["is_numeric"]) and t["han_count"] >= 150]
    numeric_tables = [t for t in tables if t["is_numeric"]]

    return {
        "hard_hits": hard_hits,
        "jargon_hits": jargon_hits,
        "polish_hits": polish_hits,
        "syntax_hits": syntax_hits,
        "four_char_hits": four_char_hits,
        "colon_lead_hits": colon_lead_hits,
        "prose_tables": prose_tables,
        "numeric_tables": numeric_tables,
        "all_tables": tables,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="法学论文 AI 腔与知网 AIGC 滑窗高危信号诊断工具")
    ap.add_argument("md", help="待诊断的论文 Markdown 文件路径")
    ap.add_argument(
        "--strict",
        action="store_true",
        help="严格卡控模式：存在硬禁用词、工程黑话/优雅陷阱词、英文被动双破折号或 ≥150 字文字总结大表时返回非零退出码",
    )
    ap.add_argument(
        "--max-polish",
        type=int,
        default=0,
        help="配合 --strict：允许的现代优雅润色陷阱词最大命中数（默认 0）",
    )
    ap.add_argument(
        "--max-jargon",
        type=int,
        default=0,
        help="配合 --strict：允许的工程黑话最大命中数（默认 0）",
    )
    args = ap.parse_args(argv)

    path = pathlib.Path(args.md)
    if not path.is_file():
        print(f"✗ 找不到文件：{path}", file=sys.stderr)
        return 2

    text = path.read_text(encoding="utf-8")
    res = analyze_markdown(text)

    print("=" * 72)
    print(f"法学 AI 腔与知网 AIGC 滑窗诊断报告：{path.name}")
    print("（已自动跳过法条块引用 >、直引引号 “...” 、脚注区与纯数值表）")
    print("=" * 72)

    print(f"[A1] 法学硬禁用词（界分 / 生成链条）：{len(res['hard_hits'])} 处")
    for ln, w in res["hard_hits"][:15]:
        print(f"     L{ln}: {w}")

    print(f"[A2] 工程黑话与空泛套词：{len(res['jargon_hits'])} 处")
    for ln, w in res["jargon_hits"][:20]:
        print(f"     L{ln}: {w}")

    print(f"[B ] 现代 LLM 优雅润色陷阱词（知网高 AI 风险）：{len(res['polish_hits'])} 处")
    for ln, w in res["polish_hits"][:20]:
        print(f"     L{ln}: {w}")

    print(f"[C ] 空泛二元对照 / 英文直译双破折号 / 英文被动腔：{len(res['syntax_hits'])} 处")
    for ln, label, frag in res["syntax_hits"][:15]:
        print(f"     L{ln} [{label}]: {frag}")

    print(f"[D1] 连续 ≥4 个四字格顿号串（滑窗高危）：{len(res['four_char_hits'])} 处")
    for ln, frag in res["four_char_hits"][:10]:
        print(f"     L{ln}: {frag}")

    print(f"[D2] 短冒号总分过渡引语（防滑窗连坐，精修勿跳过）：{len(res['colon_lead_hits'])} 处")
    for ln, frag in res["colon_lead_hits"][:10]:
        print(f"     L{ln}: {frag}")

    print(
        f"[D3] 表格分级识别：共 {len(res['all_tables'])} 张"
        f"（数值/参数表 {len(res['numeric_tables'])} 张［锁死不动］；"
        f"≥150 字文字论述总结大表 {len(res['prose_tables'])} 张［知网防爆红重点］）"
    )
    for t in res["prose_tables"]:
        risk_tag = "高危：含四字格/顿号密集或AI套词" if t["has_ai_risk"] else "已人工平实化（建议顺手核对表前过渡段）"
        print(
            f"     L{t['start_line']}: 文字总结大表（{t['row_count']} 行，约 {t['han_count']} 汉字，"
            f"≥25 字长单元格 {len(t['long_cells'])} 个；{risk_tag}）"
        )

    strict_failures: list[str] = []
    if res["hard_hits"]:
        strict_failures.append(f"法学硬禁用词命中 {len(res['hard_hits'])} 处")
    if len(res["jargon_hits"]) > args.max_jargon:
        strict_failures.append(f"工程黑话命中 {len(res['jargon_hits'])} 处（上限 {args.max_jargon}）")
    if len(res["polish_hits"]) > args.max_polish:
        strict_failures.append(f"现代优雅润色陷阱词命中 {len(res['polish_hits'])} 处（上限 {args.max_polish}）")
    if res["syntax_hits"]:
        strict_failures.append(f"空泛对照/双破折号/英文被动腔命中 {len(res['syntax_hits'])} 处")
    if res["four_char_hits"]:
        strict_failures.append(f"四字格顿号串命中 {len(res['four_char_hits'])} 处")
    risky_tables = [t for t in res["prose_tables"] if t["has_ai_risk"]]
    if risky_tables:
        strict_failures.append(f"存在 {len(risky_tables)} 张含四字格/AI套词的高危文字总结大表（知网滑窗爆红项）")

    print("-" * 72)
    if not strict_failures:
        print("结论：未检出上述高危 AI 腔与知网滑窗连坐风险项。")
        return 0

    if args.strict:
        print("结论（严格模式拦截）：检出以下待清理项：")
        for f in strict_failures:
            print("  - " + f)
        return 1

    print("结论（诊断提示模式，退出码 0）：发现以上可优化项，请按 references/de-ai-and-aigc-guide.md 结合双档位规程按需处理；")
    print("如需过知网 AIGC 检测硬卡控，请加 --strict 重新校验。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
