# -*- coding: utf-8 -*-
"""按 PDF 物理页切分文本、标注印刷页码，并修复抽取造成的断行，供精读取页码锚点。

用法::

    python pdfpages.py 输出.md 输入.pdf --start 171 --expect 11
    python pdfpages.py 输出.md 输入.pdf --start 16 --expect 15 --allow-mismatch
    python pdfpages.py 输出.md 输入.pdf --start 16 --expect 15 --no-fix
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

from pypdf import PdfReader

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _md_utils import (  # noqa: E402
    PDF_HEADING_RE as HEADING,
    PDF_TERMINAL as TERMINAL,
    garble_warning,
    join_pdf_line as _join,
)

PAGENUM = re.compile(r"^[—\-–\s]*\d{1,4}[—\-–\s]*$")


def _pdfminer_page_texts(pdf_path: str, n_pages: int) -> list[str] | None:
    """用 pdfminer 逐页抽取（对缺少 ToUnicode 的 CID 字体比 pypdf 稳健）。失败返回 None。"""
    try:
        from pdfminer.high_level import extract_text as _extract

        texts = []
        for i in range(n_pages):
            try:
                texts.append((_extract(pdf_path, page_numbers=[i]) or "").strip())
            except Exception:  # noqa: BLE001
                texts.append("")
        return texts
    except Exception:  # noqa: BLE001
        return None


def fix_lines(text: str) -> str:
    """仅在页面首尾剥离独立页码行（保留页中表格/统计数字行），并将碎行拼回段落。"""
    non_empty = [raw.strip() for raw in text.splitlines() if raw.strip()]
    if non_empty and PAGENUM.fullmatch(non_empty[0]):
        non_empty = non_empty[1:]
    if non_empty and PAGENUM.fullmatch(non_empty[-1]):
        non_empty = non_empty[:-1]

    out: list[str] = []
    for line in non_empty:
        # 独立阿拉伯数字行（如表格单元格）不并入上一段文字，也绝不盲删；仅单字/标点碎行并回
        is_pure_num = line.isdigit()
        if (
            out
            and not is_pure_num
            and ((len(line) <= 2) or not out[-1].endswith(tuple(TERMINAL)))
            and not HEADING.match(line)
            and not HEADING.match(out[-1])
        ):
            out[-1] = _join(out[-1], line)
        else:
            out.append(line)
    return "\n\n".join(out)


def _extract_edge_page_nums(page_text: str) -> list[tuple[int, bool]]:
    """从单页首尾提取可能的印刷页码（兼容法学期刊全角数字与 PDF 底层倒序数字如 ５８->85、·861·->168）。"""
    trans = str.maketrans("０１２３４５６７８９", "0123456789")
    norm = (page_text or "").translate(trans)
    lines = [ln.strip() for ln in norm.splitlines() if ln.strip()]
    edge_lines = lines[:5] + lines[-5:]
    cands: list[tuple[int, bool]] = []
    seen: set[tuple[int, bool]] = set()
    for ln in edge_lines:
        for m in re.finditer(r"(?:^|[·•—\-–\s])(\d{1,4})(?:$|[·•—\-–\s])", ln):
            raw_d = m.group(1)
            val = int(raw_d)
            if 1 <= val <= 2000 and (val, False) not in seen:
                seen.add((val, False))
                cands.append((val, False))
            rev_d = raw_d[::-1]
            rev_val = int(rev_d)
            if len(raw_d) >= 2 and 1 <= rev_val <= 2000 and (rev_val, True) not in seen:
                seen.add((rev_val, True))
                cands.append((rev_val, True))
    return cands


def auto_detect_start_page(pages) -> tuple[int | None, str]:
    """多点采样页眉页脚页码后交叉投票，求解起始印刷页。

    先按「首末页满足 end - start + 1 == n」精确求解；若不成立（如整期 PDF 首页无页码、
    台湾期刊页码印在页眉行首），改为在多页采样并统计 offset = 页码 - 物理页序 的一致性，
    只接受**至少两页相互印证**的结论，避免把年份、卷期号误当页码。
    """
    n = len(pages)
    if n < 2:
        return None, "单页 PDF 无法交叉求解"

    p1_cands = _extract_edge_page_nums(pages[0].extract_text() or "")
    pl_cands = _extract_edge_page_nums(pages[-1].extract_text() or "")
    matches: list[tuple[int, bool, bool]] = []
    for s, s_rev in p1_cands:
        for e, e_rev in pl_cands:
            if e - s + 1 == n:
                matches.append((s, s_rev, e_rev))
    if matches:
        matches.sort(key=lambda x: (x[1] != x[2], x[1], x[0]))
        s, s_rev, e_rev = matches[0]
        mode = "倒序页码自动校正" if (s_rev or e_rev) else "正序页码"
        return s, f"自动探测起始页={s}（{mode}）"

    # 多点投票：首页无页码时（整期 PDF、台湾期刊页眉页码）用多页相互印证
    from collections import Counter

    sample_idx = sorted({i for i in (0, 1, 2, 3, n - 4, n - 3, n - 2, n - 1) if 0 <= i < n})
    votes: Counter[tuple[int, bool]] = Counter()
    for i in sample_idx:
        for val, is_rev in _extract_edge_page_nums(pages[i].extract_text() or ""):
            start = val - i
            if start >= 1:
                votes[(start, is_rev)] += 1
    if votes:
        (best_start, best_rev), cnt = votes.most_common(1)[0]
        if cnt >= 2:
            mode = "倒序页码自动校正" if best_rev else "正序页码"
            return best_start, f"自动探测起始页={best_start}（{mode}；{cnt} 页相互印证）"

    return None, "未能从首末页或多个采样页匹配到一致的印刷页码，请人工核对首页刊眉后传 --start"


def main() -> int:
    ap = argparse.ArgumentParser(description="PDF 物理页→印刷页锚点映射")
    ap.add_argument("output", help="输出的带页码锚点 Markdown 路径")
    ap.add_argument("pdf", help="输入 PDF 文件路径")
    ap.add_argument("--start", type=int, default=None, help="第 1 个物理页对应的印刷页码（省略按 1 计）")
    ap.add_argument("--auto-start", action="store_true", help="自动从首末页（兼容倒序数字）交叉求解起始印刷页码")
    ap.add_argument("--expect", type=int, default=None, help="预期物理页数，不一致时默认返回非零退出码")
    ap.add_argument("--allow-mismatch", action="store_true", help="物理页数与 --expect 不符时仍写文件并返回 0")
    ap.add_argument("--no-fix", action="store_true", help="关闭断行修复，保留原始抽取结果")
    ap.add_argument(
        "--locator-mode",
        default="print",
        choices=["print", "rn", "para", "manuscript"],
        help="定位方式：print 印刷页（默认）／rn 边码／para 段号／manuscript 稿本（禁止冒充终刊页）",
    )
    a = ap.parse_args()

    reader = PdfReader(a.pdf)
    pages = reader.pages
    n = len(pages)
    name = pathlib.Path(a.pdf).name

    first = a.start
    if first is None and a.auto_start:
        detected, note = auto_detect_start_page(pages)
        print(f"页码探测 {name}: {note}")
        first = detected
    if first is None:
        first = 1
    last = first + n - 1
    ok = a.expect is None or n == a.expect
    if not ok:
        print(
            f"警告 {name}: 实际 {n} 页 != 预期 {a.expect} 页，"
            f"物理页与印刷页可能不是一一对应（常见于附带整期英文目录页），请核查首页与末页！",
            file=sys.stderr,
            flush=True,
        )
    print(f"{'OK ' if ok else '?? '}{name}: {n} 页 -> 印刷页 {first}-{last}")

    parts: list[str] = []
    mode = getattr(a, "locator_mode", "print")
    header = ""
    if mode != "print":
        hint = {
            "rn": "本文件按边码（Rn.）定位，引用时请写边码而非印刷页。",
            "para": "本文件按段号（para）定位，引用时请写段号而非印刷页。",
            "manuscript": "本文件为稿本：仅可精读并标注稿本自身定位，严禁冒充终刊印刷页。",
        }[mode]
        header = f"<!-- LOCATOR: {mode.upper()} -->\n<!-- {hint} -->\n"
        if mode == "manuscript":
            header += "<!-- LOCATOR: MANUSCRIPT_ONLY_DO_NOT_CITE_AS_VOR_PAGE -->\n"
        print(f"定位方式 {name}: {mode}（已写入文件头标记）")

    pypdf_texts: list[str] = []
    for page in pages:
        t = (page.extract_text() or "").strip()
        pypdf_texts.append(fix_lines(t) if not a.no_fix else t)

    page_texts = pypdf_texts
    flat = "".join(pypdf_texts)
    warn = garble_warning(flat)
    if warn:
        # pypdf 抽取不可用（字体缺 Unicode 映射，常见于日本期刊 CID 字体）：改用 pdfminer 逐页抽取
        fallback = _pdfminer_page_texts(a.pdf, n)
        fb_flat = "".join(fallback) if fallback else ""
        if fallback and len(fallback) == n and not garble_warning(fb_flat):
            page_texts = [fix_lines(t) if not a.no_fix else t for t in fallback]
            print(f"提示 {name}: pypdf 抽取疑似乱码，已自动改用 pdfminer 逐页抽取（页数一致）")
        else:
            print(
                f"警告 {name}: {warn} 自动回退未成功，本文件需转 OCR 后重跑，"
                "当前输出仅供定位占位、不得作为引注底本。",
                file=sys.stderr,
                flush=True,
            )

    for i, text in enumerate(page_texts):
        label = first + i
        parts.append(f"\n\n<!-- ===== 印刷页 {label} ===== -->\n\n{text}")

    out_path = pathlib.Path(a.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(header + "".join(parts).lstrip("\n") + "\n", encoding="utf-8", newline="\n")

    if not ok and not a.allow_mismatch:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
