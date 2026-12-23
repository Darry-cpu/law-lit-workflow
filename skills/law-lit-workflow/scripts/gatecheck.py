# -*- coding: utf-8 -*-
"""P9.5 交付前一键机械总检入口（串联 6 道硬门控，避免漏项或漏传参数）。

串联执行：
1. papercheck.py     — 正文字数、摘要区间与禁语、关键词溯源、结论规范、人称/客套、脚注闭环与语言校对提示
2. citecheck.py      — 引注体例 A–H 硬拦截（I 项人工确认）
3. fidelitycheck.py  — 原稿↔成稿双稿内容保真核对（传入 --original 时必跑）
4. stripbold.py      — 正文 0 违规加粗核查（--check）
5. fixquotes.py      — 0 残留半角直引号与奇数引号核查（--check）
6. docxcheck.py      — Word 真页下注四要件、0 脚注防假通过、纯黑标题与符号残留核查

用法::

    python scripts/gatecheck.py output/论文_润色版.md output/论文_润色版.docx --original output/论文.md --min-chars 2000
    python scripts/gatecheck.py output/学位论文_润色版.md output/学位论文_润色版.docx --original output/学位论文.md --thesis --min-chars 20000
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent


def run_step(name: str, cmd: list[str]) -> tuple[str, int, str]:
    r = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
    return name, r.returncode, out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P9.5 交付前一键机械总检（串联 papercheck/citecheck/fidelitycheck/stripbold/fixquotes/docxcheck）")
    ap.add_argument("md", type=pathlib.Path, help="最终复核版 Markdown 路径")
    ap.add_argument("docx", type=pathlib.Path, help="由最终复核版导出的 Word (.docx) 路径")
    ap.add_argument("--original", type=pathlib.Path, default=None, help="P9 原稿 Markdown 路径（提供时自动串跑双稿保真核对）")
    ap.add_argument("--min-chars", type=int, default=2000, help="正文最少汉字数（默认 2000，0 表示不限）")
    ap.add_argument("--max-chars", type=int, default=0, help="正文最多汉字数（默认 0 不限）")
    ap.add_argument("--thesis", action="store_true", help="学位论文模式（摘要上限放宽至 500 字）")
    ap.add_argument("--style", default=None, help="可选：目标期刊引注体例文件")
    ap.add_argument("--max-repeat", type=int, default=3, help="同一文献最大重复引用次数（默认 3）")
    ap.add_argument("--allow-abbrev", action="store_true", help="允许略写脚注")
    ap.add_argument("--parties", default="", help="显式标记当事人（逗号分隔，透传给 fidelitycheck）")
    ap.add_argument("--report", type=pathlib.Path, default=None, help="双稿核对记录输出路径（透传给 fidelitycheck）")
    ap.add_argument("--allow-no-footnotes", action="store_true", help="允许无脚注纯文本稿通过 docxcheck")
    ap.add_argument("--verbose", action="store_true", help="即使全部通过也打印各子脚本完整输出")
    a = ap.parse_args(argv)

    py = sys.executable
    steps: list[tuple[str, list[str]]] = []

    # 1. papercheck
    cmd_paper = [py, str(SCRIPTS_DIR / "papercheck.py"), str(a.md), "--min-chars", str(a.min_chars)]
    if a.max_chars:
        cmd_paper += ["--max-chars", str(a.max_chars)]
    if a.thesis:
        cmd_paper.append("--thesis")
    steps.append(("1. 成稿硬指标 (papercheck)", cmd_paper))

    # 2. citecheck
    cmd_cite = [py, str(SCRIPTS_DIR / "citecheck.py"), str(a.md), "--max-repeat", str(a.max_repeat)]
    if a.style:
        cmd_cite += ["--style", a.style]
    if a.allow_abbrev:
        cmd_cite.append("--allow-abbrev")
    steps.append(("2. 引注体例 (citecheck)", cmd_cite))

    # 3. fidelitycheck（若提供了原稿）
    if a.original is not None:
        cmd_fid = [py, str(SCRIPTS_DIR / "fidelitycheck.py"), str(a.original), str(a.md)]
        if a.parties:
            cmd_fid += ["--parties", a.parties]
        if a.report:
            cmd_fid += ["--report", str(a.report)]
        steps.append(("3. 双稿内容保真 (fidelitycheck)", cmd_fid))

    # 4. stripbold --check
    steps.append(("4. 正文零加粗 (stripbold)", [py, str(SCRIPTS_DIR / "stripbold.py"), str(a.md), "--check"]))

    # 5. fixquotes --check
    steps.append(("5. 中文引号核查 (fixquotes)", [py, str(SCRIPTS_DIR / "fixquotes.py"), str(a.md), "--check"]))

    # 6. docxcheck
    cmd_docx = [py, str(SCRIPTS_DIR / "docxcheck.py"), str(a.docx)]
    if a.allow_no_footnotes:
        cmd_docx.append("--allow-no-footnotes")
    steps.append(("6. Word 四要件与版式 (docxcheck)", cmd_docx))

    print("=" * 72)
    print(f"P9.5 交付前一键机械总检：{a.md.name} / {a.docx.name}")
    print("=" * 72)

    failed: list[tuple[str, int, str]] = []
    high_rb_lines: list[str] = []
    for name, cmd in steps:
        _, rc, out = run_step(name, cmd)
        status = "PASS" if rc == 0 else "FAIL"
        print(f"  [{status}] {name}")
        for ln in out.splitlines():
            if "[高回退提示]" in ln:
                high_rb_lines.append(ln.strip())
        if rc != 0:
            failed.append((name, rc, out))
        elif a.verbose and out:
            print(out)

    for h in high_rb_lines:
        print(f"\n{h}")

    if failed:
        print("\n" + "-" * 72)
        print(f"总检未通过（{len(failed)} / {len(steps)} 项失败），阻断交付：")
        for name, rc, out in failed:
            print(f"\n>>> {name} (exit={rc}):")
            tail = "\n".join(out.splitlines()[-12:])
            print(tail)
        return 1

    print("\n" + "=" * 72)
    print(f"✓ 全部 {len(steps)} 项机械门控通过！完成 PDF 渲染看图与结构质检后即可交付最终 Word。")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
