# -*- coding: utf-8 -*-
"""P9.5 正式交付放行门控：强制原稿＋语义复核绑定＋从复核稿全新原子导出 Word＋四方 SHA-256 绑定清单。

放行铁律（任一不满足即拒绝放行，且绝不改动原稿与上次已合格的 Word）：
1. 正式交付必须提供可读的原稿（--original）与独立语义复核记录（--review），脚本通过不能代替语义复核；
2. 语义复核记录中的 original_sha256 与 revised_sha256 必须与当前原稿、最终 Markdown 实时 SHA-256 完全一致，
   且覆盖义务强度/适用条件/例外/否定范围/主体五大检查维度、verdict == "PASS"、无未处置问题；
3. 拒绝任何输出路径（最终 Markdown、Word、清单、报告）指向原稿同一物理文件（含相对路径、大小写、硬链接、符号链接与目录联接）；
4. 串行通过 5 道 Markdown 机械门控（papercheck / citecheck / fidelitycheck / stripbold --check / fixquotes --check）；
5. 默认从通过复核的 Markdown 全新导出 Word 到同目录临时文件，通过 docxcheck --source-md（逐段核对正文、表格、脚注与引用位置）
   并再次核验原稿与 Markdown 哈希未变后，才原子替换正式交付 Word，并写入四方 SHA-256 绑定清单（*.manifest.json）；
6. 支持 --verify-existing-docx（检验旧 Word 是否与当前 Markdown 一致，不覆盖文件）与 --verify-delivery <manifest.json>
   （交付前核验四方文件实时 SHA-256，防验完后替换 Word 或再改正文）。

用法::

    # 1) P9.5 正式交付（自动从复核稿全新导出到临时文件 → 全量核验 → 原子交付并写四方绑定清单）
    python scripts/gatecheck.py output/论文_润色版.md output/论文_润色版.docx --original output/论文.md --review output/论文_语义复核.json --min-chars 2000

    # 2) 仅核验已有 Word 是否匹配复核稿（不重新导出，用于防复用旧 Word 审计）
    python scripts/gatecheck.py output/论文_润色版.md output/论文_润色版.docx --original output/论文.md --review output/论文_语义复核.json --verify-existing-docx

    # 3) 最终交稿前核验四方绑定清单（防验完后替换 Word 或修改 Markdown）
    python scripts/gatecheck.py --verify-delivery output/论文_润色版.docx.manifest.json
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _md_utils import (
    REQUIRED_REVIEW_SCOPE,
    file_sha256,
    is_same_physical_file,
)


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


def validate_semantic_review(
    review_path: pathlib.Path,
    orig_sha: str,
    rev_sha: str,
) -> tuple[bool, list[str], str]:
    """严格校验独立语义复核记录（JSON 格式、四要素完整性与实时 SHA-256 绑定）。"""
    errs: list[str] = []
    if not review_path.is_file():
        return False, [f"缺少语义复核记录文件：{review_path}（脚本通过不能代替独立语义复核）"], ""
    try:
        review_sha = file_sha256(review_path)
        data = json.loads(review_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return False, [f"语义复核记录无法读取或非有效 JSON：{review_path}（{exc}）"], ""

    if not isinstance(data, dict):
        return False, ["语义复核记录顶层必须为 JSON 对象"], review_sha

    if data.get("original_sha256") != orig_sha:
        errs.append(
            f"语义复核记录绑定的原稿校验值不匹配（记录={str(data.get('original_sha256'))[:12]} vs 当前={orig_sha[:12]}）"
        )
    if data.get("revised_sha256") != rev_sha:
        errs.append(
            f"语义复核记录已过期或不对应当前最终 Markdown（记录={str(data.get('revised_sha256'))[:12]} vs 当前={rev_sha[:12]}；正文再改后须重新复核）"
        )

    scope = data.get("scope_checked")
    if not isinstance(scope, list):
        errs.append(f"语义复核记录缺少 scope_checked 列表（须覆盖 {list(REQUIRED_REVIEW_SCOPE)}）")
    else:
        missing_scope = [s for s in REQUIRED_REVIEW_SCOPE if s not in scope]
        if missing_scope:
            errs.append(f"语义复核维度不全，缺失：{missing_scope}")

    verdict = str(data.get("verdict") or "").strip().upper()
    if verdict != "PASS":
        errs.append(f"语义复核结论非 PASS（当前 verdict={verdict!r}）")

    issues = data.get("issues")
    if isinstance(issues, list) and len(issues) > 0:
        unresolved = [
            it for it in issues
            if not (isinstance(it, dict) and str(it.get("status") or "").lower() in ("resolved", "rolled_back"))
        ]
        if unresolved:
            errs.append(f"语义复核存在 {len(unresolved)} 项未处置问题，须修复或回退后重新复核")

    if not str(data.get("reviewer") or "").strip():
        errs.append("语义复核记录缺少 reviewer 标识")

    return (len(errs) == 0), errs, review_sha


def verify_delivery_manifest(manifest_path: pathlib.Path) -> int:
    """校验四方 SHA-256 绑定清单：防验完后替换 Word、改动 Markdown、改动复核记录或改动原稿。"""
    if not manifest_path.is_file():
        print(f"✗ 找不到交付绑定清单：{manifest_path}", file=sys.stderr)
        return 1
    try:
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"✗ 交付绑定清单损坏：{exc}", file=sys.stderr)
        return 1

    if not isinstance(m, dict) or m.get("status") != "PASSED":
        print("✗ 交付绑定清单状态非 PASSED，禁止交付。", file=sys.stderr)
        return 1

    required_pairs = [
        ("原稿", "original_path", "original_sha256"),
        ("最终 Markdown", "revised_md_path", "revised_md_sha256"),
        ("语义复核记录", "semantic_review_path", "semantic_review_sha256"),
        ("交付 Word", "docx_path", "docx_sha256"),
    ]
    errs: list[str] = []
    paths: dict[str, pathlib.Path] = {}
    live_hashes: dict[str, str] = {}

    for label, pkey, hkey in required_pairs:
        p_raw = m.get(pkey)
        expected_sha = m.get(hkey)
        if not p_raw or not expected_sha:
            errs.append(f"清单缺少 {label} 字段（{pkey}/{hkey}）")
            continue
        p = pathlib.Path(p_raw)
        paths[pkey] = p
        if not p.is_file():
            errs.append(f"{label}文件不存在或无法读取：{p}")
            continue
        cur_sha = file_sha256(p)
        live_hashes[hkey] = cur_sha
        if cur_sha != expected_sha:
            code = "DOCX_TAMPERED_OR_REPLACED" if pkey == "docx_path" else "FILE_MODIFIED_AFTER_VERIFY"
            errs.append(
                f"{code}: {label}校验值与验收记录不符（期望={expected_sha[:12]} vs 当前={cur_sha[:12]}）"
            )

    if "original_path" in paths and "docx_path" in paths:
        if is_same_physical_file(paths["original_path"], paths["docx_path"]):
            errs.append("交付 Word 指向原稿同一物理文件")
    if "original_path" in paths and "revised_md_path" in paths:
        if is_same_physical_file(paths["original_path"], paths["revised_md_path"]):
            errs.append("最终 Markdown 指向原稿同一物理文件")

    if not errs:
        rev_ok, rev_errs, _ = validate_semantic_review(
            paths["semantic_review_path"],
            live_hashes["original_sha256"],
            live_hashes["revised_md_sha256"],
        )
        if not rev_ok:
            errs.extend(rev_errs)

    if errs:
        print("✗ 交付前四方绑定校验未通过（禁止交付）：", file=sys.stderr)
        for e in errs:
            print("  - " + e, file=sys.stderr)
        return 1

    print(f"✓ 四方 SHA-256 绑定校验通过，可交付最终 Word：{paths['docx_path']}")
    return 0


def atomic_write_json(target: pathlib.Path, payload: dict) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".manifest_tmp_{os.getpid()}_{secrets.token_hex(4)}.json"
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(target))
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def check_evidence_locators(md_path: pathlib.Path, evidence_map: pathlib.Path | None = None) -> list[str]:
    """证据定位硬拦：稿本（AM/WP/unknown）或 locator_type=unverified 的条目不得使用终刊印刷页格式。

    规则：
      1) 正文/脚注若残留稿本警示标记（MANUSCRIPT_ONLY_DO_NOT_CITE_AS_VOR_PAGE），直接阻断；
      2) 若提供（或自动发现）plan/evidence-map.md，逐行读取 Source ID 的 version_type 与
         locator_type；脚注中引用了「非 VoR」或「unverified」条目的 Source ID 却写成「第N页」
         （终刊印刷页格式）时阻断。
    """
    errs: list[str] = []
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"无法读取待交付 Markdown：{exc}"]

    if "MANUSCRIPT_ONLY_DO_NOT_CITE_AS_VOR_PAGE" in text:
        errs.append("正文残留稿本警示标记 MANUSCRIPT_ONLY_DO_NOT_CITE_AS_VOR_PAGE（稿本不得作为终刊稿交付）")

    em = evidence_map
    if em is None:
        for cand in (md_path.parent / "plan" / "evidence-map.md", md_path.parent.parent / "plan" / "evidence-map.md"):
            if cand.is_file():
                em = cand
                break
    if em is None or not em.is_file():
        return errs

    try:
        rows = em.read_text(encoding="utf-8").splitlines()
    except OSError:
        return errs

    SID = re.compile(r"\b((?:TW|JP|DE|US)-[DJLGRF]\d+|[DJLGRF]\d{2})\b")
    risky: dict[str, str] = {}
    i_vt: int | None = None
    i_loc: int | None = None
    for line in rows:
        if not line.strip().startswith("|"):
            i_vt, i_loc = None, None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        # 识别表头列索引，按精确列解析 version_type 与 locator_type（避免德语介词 "am" 等整行误匹配）
        lower_cells = [c.lower() for c in cells]
        if any(k in c for c in lower_cells for k in ("version_type", "版本类型", "locator_type", "定位类型")):
            i_vt = next((idx for idx, c in enumerate(lower_cells) if "version_type" in c or "版本类型" in c), None)
            i_loc = next((idx for idx, c in enumerate(lower_cells) if "locator_type" in c or "定位类型" in c), None)
            continue
        if all(re.fullmatch(r"[:\-\s]*", c) for c in cells):
            continue
        sid_match = SID.search(" ".join(cells[:3]))
        if not sid_match:
            continue
        sid = sid_match.group(1)
        if i_vt is not None or i_loc is not None:
            vt_raw = (cells[i_vt] if (i_vt is not None and i_vt < len(cells)) else "").strip()
            loc_raw = (cells[i_loc] if (i_loc is not None and i_loc < len(cells)) else "").strip()
        else:
            # 兼容简化表头：仅接受整格精确匹配（不扫描句子内的德语介词 am）
            vt_raw = next((c for c in cells if c.lower() in ("vor", "am", "wp", "unknown")), "")
            loc_raw = next((c for c in cells if c.lower() == "unverified"), "")
            if not vt_raw and not loc_raw:
                continue
        vt_low = vt_raw.lower()
        loc_low = loc_raw.lower()
        # 法条/裁判等无版本概念者标「非适用/n/a/-」时不视为稿本风险
        vt_na = vt_low in ("", "非适用", "n/a", "-", "—")
        vt_ok = vt_na or bool(re.fullmatch(r"vor", vt_low))
        loc_unverified = "unverified" in loc_low
        if (not vt_ok) or loc_unverified:
            risky[sid] = f"version_type={vt_raw or 'unknown'}, locator_type={loc_raw or '未标注'}"

    if not risky:
        return errs

    # 逐条脚注：同时含 Source ID 与印刷页格式（第N页 / p. N / S. N / N頁）即阻断
    PAGE_CITE_RE = re.compile(r"第\s*[\d、\-]+\s*页|(?<![A-Za-z])(?:p\.|S\.)\s*\d+|\d+\s*頁")
    for m in re.finditer(r"(?m)^\[\^(\d+)\]:\s*(.+)$", text):
        fid, body = m.group(1), m.group(2)
        hits = [s for s in SID.findall(body) if s in risky]
        if hits and PAGE_CITE_RE.search(body):
            errs.append(
                f"脚注 [{fid}] 以终刊印刷页格式引用非终刊/未核证据：{'、'.join(sorted(set(hits)))}"
                f"（{'; '.join(risky[s] for s in sorted(set(hits)))}）"
            )
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P9.5 正式交付放行门控（强制原稿＋语义复核＋全新原子导出＋四方 SHA-256 绑定）")
    ap.add_argument("md", nargs="?", type=pathlib.Path, help="最终复核版 Markdown 路径")
    ap.add_argument("docx", nargs="?", type=pathlib.Path, help="正式交付目标 Word (.docx) 路径")
    ap.add_argument("--original", type=pathlib.Path, default=None, help="P9 原稿 Markdown 路径（正式交付必填）")
    ap.add_argument("--review", type=pathlib.Path, default=None, help="独立语义复核记录 JSON 路径（正式交付必填）")
    ap.add_argument("--manifest", type=pathlib.Path, default=None, help="四方 SHA-256 绑定清单输出路径（默认 <docx>.manifest.json）")
    ap.add_argument("--verify-existing-docx", action="store_true", help="仅核验目标路径已存在的 Word 是否匹配源 Markdown（不重新导出）")
    ap.add_argument("--verify-delivery", type=pathlib.Path, default=None, help="校验已有四方绑定清单，防验完后替换 Word 或再改正文")
    ap.add_argument("--min-chars", type=int, default=2000, help="正文最少汉字数（默认 2000，0 表示不限）")
    ap.add_argument("--max-chars", type=int, default=0, help="正文最多汉字数（默认 0 不限）")
    ap.add_argument("--thesis", action="store_true", help="学位论文模式（摘要上限放宽至 500 字）")
    ap.add_argument("--style", default=None, help="可选：目标期刊引注体例文件")
    ap.add_argument("--max-repeat", type=int, default=3, help="同一文献最大重复引用次数（默认 3）")
    ap.add_argument("--allow-abbrev", action="store_true", help="允许略写脚注")
    ap.add_argument("--parties", default="", help="显式标记当事人（逗号分隔，透传给 fidelitycheck）")
    ap.add_argument("--report", type=pathlib.Path, default=None, help="双稿核对记录输出路径（透传给 fidelitycheck）")
    ap.add_argument("--allow-no-footnotes", action="store_true", help="允许无脚注纯文本稿通过 docxcheck")
    ap.add_argument("--evidence-map", type=pathlib.Path, default=None, help="可选：plan/evidence-map.md 路径（默认自动在 Markdown 相邻目录查找）")
    ap.add_argument("--verbose", action="store_true", help="即使全部通过也打印各子脚本完整输出")
    a = ap.parse_args(argv)

    if a.verify_delivery is not None:
        return verify_delivery_manifest(a.verify_delivery)

    if a.md is None or a.docx is None:
        print("✗ 缺少必要参数：请提供 <最终复核稿.md> 与 <目标.docx>（或使用 --verify-delivery <manifest.json>）。", file=sys.stderr)
        return 2

    # 1) 强制检查原稿与最终 Markdown 存在且可读
    if a.original is None:
        print("✗ 拒绝放行：正式交付必须传入 --original <原稿.md>（缺原稿不得放行）。", file=sys.stderr)
        return 1
    if not a.original.is_file():
        print(f"✗ 拒绝放行：原稿不存在或无法读取：{a.original}", file=sys.stderr)
        return 1
    if not a.md.is_file():
        print(f"✗ 拒绝放行：最终 Markdown 不存在或无法读取：{a.md}", file=sys.stderr)
        return 1

    # 2) 路径同源硬防线（任何输出路径均不得指向原稿同一物理文件，含相对路径/大小写/符号链接/硬链接/目录联接）
    manifest_path = a.manifest or pathlib.Path(str(a.docx) + ".manifest.json")
    path_violations: list[str] = []
    if is_same_physical_file(a.original, a.md):
        path_violations.append(f"最终 Markdown 指向原稿同一物理文件（{a.md}）")
    if is_same_physical_file(a.original, a.docx):
        path_violations.append(f"交付 Word 输出路径指向原稿同一物理文件（{a.docx}）")
    if is_same_physical_file(a.md, a.docx):
        path_violations.append(f"交付 Word 输出路径指向最终 Markdown 同一物理文件（{a.docx}）")
    if is_same_physical_file(a.original, manifest_path):
        path_violations.append(f"绑定清单路径指向原稿同一物理文件（{manifest_path}）")
    if a.report is not None and is_same_physical_file(a.original, a.report):
        path_violations.append(f"校对记录路径指向原稿同一物理文件（{a.report}）")
    if a.review is not None and is_same_physical_file(a.original, a.review):
        path_violations.append(f"语义复核路径指向原稿同一物理文件（{a.review}）")

    if path_violations:
        print("✗ 路径安全拦截（拒绝写入或放行，原稿与历史合格 Word 未改动）：", file=sys.stderr)
        for v in path_violations:
            print("  - " + v, file=sys.stderr)
        return 1

    # 2b) 证据定位门控：稿本/未经核验的定位不得冒充终刊印刷页
    ev_errs = check_evidence_locators(a.md, a.evidence_map)
    if ev_errs:
        print("✗ 证据定位拦截（拒绝放行，原稿与历史合格 Word 未改动）：", file=sys.stderr)
        for e in ev_errs:
            print("  - " + e, file=sys.stderr)
        return 1
    print("证据定位核对：无稿本冒充终刊页、无非核验定位充当印刷页  OK")

    # 3) 计算原稿与最终 Markdown 实时 SHA-256 并强制校验独立语义复核记录
    try:
        orig_sha = file_sha256(a.original)
        rev_sha = file_sha256(a.md)
    except OSError as exc:
        print(f"✗ 拒绝放行：无法读取原稿或最终 Markdown 校验值：{exc}", file=sys.stderr)
        return 1

    if a.review is None:
        print("✗ 拒绝放行：正式交付必须传入 --review <语义复核.json>（脚本通过不能代替独立语义复核）。", file=sys.stderr)
        return 1

    review_ok, review_errs, review_sha = validate_semantic_review(a.review, orig_sha, rev_sha)

    py = sys.executable
    md_steps: list[tuple[str, list[str]]] = []

    cmd_paper = [py, str(SCRIPTS_DIR / "papercheck.py"), str(a.md), "--min-chars", str(a.min_chars)]
    if a.max_chars:
        cmd_paper += ["--max-chars", str(a.max_chars)]
    if a.thesis:
        cmd_paper.append("--thesis")
    md_steps.append(("1. 成稿硬指标 (papercheck)", cmd_paper))

    cmd_cite = [py, str(SCRIPTS_DIR / "citecheck.py"), str(a.md), "--max-repeat", str(a.max_repeat)]
    if a.style:
        cmd_cite += ["--style", a.style]
    if a.allow_abbrev:
        cmd_cite.append("--allow-abbrev")
    md_steps.append(("2. 引注体例 (citecheck)", cmd_cite))

    cmd_fid = [py, str(SCRIPTS_DIR / "fidelitycheck.py"), str(a.original), str(a.md)]
    if a.parties:
        cmd_fid += ["--parties", a.parties]
    if a.report:
        cmd_fid += ["--report", str(a.report)]
    md_steps.append(("3. 双稿内容保真 (fidelitycheck)", cmd_fid))

    md_steps.append(("4. 正文零加粗 (stripbold)", [py, str(SCRIPTS_DIR / "stripbold.py"), str(a.md), "--check"]))
    md_steps.append(("5. 中文引号核查 (fixquotes)", [py, str(SCRIPTS_DIR / "fixquotes.py"), str(a.md), "--check"]))

    print("=" * 72)
    print(f"P9.5 正式交付总检：{a.md.name} -> {a.docx.name}")
    print(f"原稿 SHA-256：{orig_sha[:16]}... | 复核稿 SHA-256：{rev_sha[:16]}...")
    print("=" * 72)

    failed: list[tuple[str, int, str]] = []
    high_rb_lines: list[str] = []

    if review_ok:
        print("  [PASS] 0. 独立语义复核绑定 (semantic_review)")
    else:
        print("  [FAIL] 0. 独立语义复核绑定 (semantic_review)")
        failed.append(("0. 独立语义复核绑定 (semantic_review)", 1, "\n".join(review_errs)))

    for name, cmd in md_steps:
        _, rc, out = run_step(name, cmd)
        print(f"  [{'PASS' if rc == 0 else 'FAIL'}] {name}")
        for ln in out.splitlines():
            if "[高回退提示]" in ln:
                high_rb_lines.append(ln.strip())
        if rc != 0:
            failed.append((name, rc, out))
        elif a.verbose and out:
            print(out)

    # 若前置语义复核或任一 Markdown 门控未过：立即阻断，绝不动原稿与上次合格 Word！
    if failed:
        print("\n" + "-" * 72)
        print(f"总检未通过（{len(failed)} 项失败），已阻断导出与交付（原稿与上次合格 Word 均未改动）：")
        for name, rc, out in failed:
            print(f"\n>>> {name} (exit={rc}):")
            print("\n".join(out.splitlines()[-12:]))
        return 1

    # 4) Word 导出与严格内容一致性核验（默认先写同目录临时文件，通过后才原子交付）
    if a.verify_existing_docx:
        if not a.docx.is_file():
            print(f"  [FAIL] 6. 已有 Word 一致性验收：文件不存在 ({a.docx})", file=sys.stderr)
            return 1
        cmd_docx = [py, str(SCRIPTS_DIR / "docxcheck.py"), str(a.docx), "--source-md", str(a.md)]
        if a.allow_no_footnotes:
            cmd_docx.append("--allow-no-footnotes")
        _, rc_d, out_d = run_step("6. Word 四要件与源文一致 (docxcheck)", cmd_docx)
        print(f"  [{'PASS' if rc_d == 0 else 'FAIL'}] 6. Word 四要件与源文一致 (docxcheck)")
        if rc_d != 0:
            print("\n>>> 6. Word 四要件与源文一致 (docxcheck):")
            print("\n".join(out_d.splitlines()[-12:]))
            return 1
        final_docx_sha = file_sha256(a.docx)
    else:
        a.docx.parent.mkdir(parents=True, exist_ok=True)
        tmp_docx = a.docx.parent / f".gatecheck_tmp_{os.getpid()}_{secrets.token_hex(4)}.docx"
        try:
            cmd_export = [py, str(SCRIPTS_DIR / "md2docx.py"), str(a.md), str(tmp_docx), "--original", str(a.original)]
            _, rc_exp, out_exp = run_step("6a. 全新导出临时 Word (md2docx)", cmd_export)
            print(f"  [{'PASS' if rc_exp == 0 else 'FAIL'}] 6a. 全新导出临时 Word (md2docx)")
            if rc_exp != 0:
                print("\n>>> 6a. 全新导出临时 Word (md2docx):")
                print("\n".join(out_exp.splitlines()[-12:]))
                return 1

            cmd_docx = [py, str(SCRIPTS_DIR / "docxcheck.py"), str(tmp_docx), "--source-md", str(a.md)]
            if a.allow_no_footnotes:
                cmd_docx.append("--allow-no-footnotes")
            _, rc_d, out_d = run_step("6b. 临时 Word 四要件与源文一致 (docxcheck)", cmd_docx)
            print(f"  [{'PASS' if rc_d == 0 else 'FAIL'}] 6b. 临时 Word 四要件与源文一致 (docxcheck)")
            if rc_d != 0:
                print("\n>>> 6b. 临时 Word 四要件与源文一致 (docxcheck):")
                print("\n".join(out_d.splitlines()[-12:]))
                return 1

            # 交付前二次复核原稿与复核稿未被中途改动
            if file_sha256(a.original) != orig_sha or file_sha256(a.md) != rev_sha:
                print("✗ 导出期间原稿或最终 Markdown 发生变动，取消原子交付。", file=sys.stderr)
                return 1

            tmp_docx_sha = file_sha256(tmp_docx)
            os.replace(str(tmp_docx), str(a.docx))
            final_docx_sha = file_sha256(a.docx)
            if final_docx_sha != tmp_docx_sha:
                print("✗ 交付 Word 替换后校验值异常，阻断放行。", file=sys.stderr)
                return 1
        finally:
            if tmp_docx.exists():
                try:
                    tmp_docx.unlink()
                except OSError:
                    pass

    # 5) 写入四方 SHA-256 绑定清单（原稿 + 最终 Markdown + 语义复核记录 + 实际交付 Word）
    manifest_payload = {
        "schema_version": 1,
        "delivered_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "PASSED",
        "original_path": str(a.original.resolve()),
        "original_sha256": orig_sha,
        "revised_md_path": str(a.md.resolve()),
        "revised_md_sha256": rev_sha,
        "semantic_review_path": str(a.review.resolve()),
        "semantic_review_sha256": review_sha,
        "docx_path": str(a.docx.resolve()),
        "docx_sha256": final_docx_sha,
    }
    atomic_write_json(manifest_path, manifest_payload)

    for h in high_rb_lines:
        print(f"\n{h}")

    print("\n" + "=" * 72)
    print(f"✓ 正式交付放行通过！最终 Word：{a.docx}")
    print(f"  四方绑定清单：{manifest_path}（Word SHA-256: {final_docx_sha[:16]}...）")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
