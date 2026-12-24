# -*- coding: utf-8 -*-
"""plan/sources.md 台账的程序化维护与硬校验（避免手工编辑 Markdown 表格出错）。

为什么需要本脚本（来自真实事故）：
  1. `plan/sources.md` 由不同工具写入，行尾可能是 CRLF 或 LF；用字符串精确替换编辑表格时
     肉眼看起来一致却必然失败（`String to replace not found`）。本脚本按行解析、按 ID 定位，
     不依赖整行字面匹配，并统一行尾。
  2. 台账列数会随阶段演进（8 列 / 17 列都出现过），脚本追加行时列数不符会让表格错位。
     本脚本按**表头自适应**对齐列数。
  3. 曾出现「仅得元数据、未读全文」的域外专著进入拟入选清单，等同于用未读之书承担论证。
     本脚本把「学术文献是否已取全文」与「阅读覆盖度」变成可机检项。

用法::

    python ledger.py check plan/sources.md            # 硬校验（有硬错误返回 1）
    python ledger.py stats plan/sources.md            # 五态统计＋可引/不可引
    python ledger.py normalize plan/sources.md        # 统一行尾为 LF、规范表格空格
    python ledger.py upsert plan/sources.md --id JP-D03 --set "法域=JP" --set "获取状态=原刊/仓储 PDF 已取"
    python ledger.py remove plan/sources.md --id DE-D01
"""
from __future__ import annotations

import argparse
import collections
import re
import sys
import pathlib

# 五态（获取状态）
STATUS_FULLTEXT = "原刊/仓储PDF已取"
STATUS_HTML = "仅开放HTML"
STATUS_MANUAL = "待人工下载/核验"
STATUS_NOT_FOUND = "未找到免费全文"
STATUS_UNAVAILABLE = "额度/来源暂不可用"
STATUS_NA = "非适用"
CANON_STATUS = [
    STATUS_FULLTEXT, STATUS_HTML, STATUS_MANUAL, STATUS_NOT_FOUND, STATUS_UNAVAILABLE, STATUS_NA,
]

# 常见变体 → 规范值（键统一不含空白，与 canon_status 去空白逻辑一致）
STATUS_ALIASES = {
    "原刊/仓储pdf已取": STATUS_FULLTEXT,
    "全文已取并已核": STATUS_FULLTEXT,
    "官方页面可核": STATUS_HTML,
    "官方页面可核（现行文本）": STATUS_HTML,
    "仅开放html": STATUS_HTML,
    "待人工下载/核验": STATUS_MANUAL,
    "仅元数据可核": STATUS_MANUAL,
    "仅元数据": STATUS_MANUAL,
    "未找到免费全文": STATUS_NOT_FOUND,
    "额度/来源暂不可用": STATUS_UNAVAILABLE,
    "非适用": STATUS_NA,
}

LOCATOR_ENUM = {"print_page", "rn", "para", "star_page", "clause", "unverified", "n/a", "非适用"}
LOCATOR_TOKEN_RE = re.compile(r"\b(print_page|star_page|clause|unverified|para|rn)\b", re.I)
# 法源类（L 法令 / J 裁判或解释 / G 指导性案例 / R 入库参考案例 / F 法源条文）：
# 官方 HTML 带条款段码即可引
LEGAL_SOURCE_LETTERS = {"L", "J", "G", "R", "F"}
# 学术文献：D
ACADEMIC_LETTERS = {"D"}

ID_RE = re.compile(r"^((?:TW|JP|DE|US|OA)-)?([DJLGRF])(\d{2,})$")


def read_text(path: pathlib.Path) -> str:
    raw = path.read_bytes()
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = raw.decode("utf-8", errors="replace")
    return txt


def line_report(txt: str) -> tuple[int, int]:
    crlf = txt.count("\r\n")
    lf = txt.count("\n") - crlf
    return crlf, lf


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_sep(line: str) -> bool:
    return bool(re.fullmatch(r"\|?[\s:|-]+\|?", line.strip())) and "-" in line


def parse_tables(lines: list[str]) -> list[dict]:
    """解析所有 Markdown 表格：返回 [{header, col_index, rows:[(line_no, cells)]}]。"""
    tables: list[dict] = []
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and i + 1 < len(lines) and is_sep(lines[i + 1]):
            header = split_row(lines[i])
            idx = {h.lower(): n for n, h in enumerate(header)}
            rows: list[tuple[int, list[str]]] = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append((j, split_row(lines[j])))
                j += 1
            tables.append({"header": header, "col_index": idx, "rows": rows, "start": i})
            i = j
        else:
            i += 1
    return tables


def col_of(table: dict, *keywords: str) -> int | None:
    """按关键词优先级查找列索引（先完整匹配优先关键词，再回退次级关键词）。"""
    for kw in keywords:
        kl = kw.lower()
        for n, h in enumerate(table["header"]):
            if kl in h.lower():
                return n
    return None


def canon_status(raw: str) -> str:
    s = re.sub(r"[*`\s]", "", raw or "")
    if not s:
        return ""
    low = s.lower()
    if low in STATUS_ALIASES:
        return STATUS_ALIASES[low]
    for k, v in STATUS_ALIASES.items():
        if low.startswith(k):
            return v
    return ""


def classify_id(idv: str) -> tuple[str, str]:
    """返回 (区域前缀, 字母类别)；不合法返回 ('', '')。"""
    m = ID_RE.match(idv.strip().replace("*", ""))
    if not m:
        return "", ""
    return (m.group(1) or "").rstrip("-"), m.group(2)


def citable(region: str, letter: str, status: str, coverage: str) -> tuple[bool, str]:
    """判定条目能否作为「有据」材料引用。"""
    if status == STATUS_NA:
        return True, "非适用（法源元数据）"
    if letter in ACADEMIC_LETTERS:
        if status != STATUS_FULLTEXT:
            return False, f"学术文献未取得全文（状态={status}）"
        if coverage and ("仅元数据" in coverage):
            return False, "阅读覆盖度为「仅元数据」，不得承担论证"
        return True, "全文已取"
    if letter in LEGAL_SOURCE_LETTERS:
        if status in (STATUS_FULLTEXT, STATUS_HTML):
            return True, "法源可用（条款/边码/段码定位）"
        return False, f"法源正文未取得（状态={status}）"
    return status == STATUS_FULLTEXT, f"未分类（状态={status}）"


def cmd_check(path: pathlib.Path) -> int:
    txt = read_text(path)
    lines = txt.replace("\r\n", "\n").split("\n")
    crlf, lf = line_report(txt)
    tables = parse_tables(lines)

    hard: list[str] = []
    warn: list[str] = []
    if crlf and lf:
        warn.append(f"行尾混用：CRLF {crlf} 行 / LF {lf} 行（建议运行 `normalize` 统一为 LF，否则手工编辑易失败）")

    seen: dict[str, str] = {}
    no_status: list[str] = []
    bad_status: list[str] = []
    bad_locator: list[str] = []
    not_citable: list[str] = []
    per_table: list[str] = []

    for t_no, t in enumerate(tables, 1):
        i_id = col_of(t, "id")
        if i_id is None:
            continue
        i_status = col_of(t, "获取状态", "状态")
        i_loc = col_of(t, "locator")
        i_cov = col_of(t, "read_coverage", "阅读覆盖")
        per_table.append(
            f"表{t_no}（{len(t['header'])} 列、{len(t['rows'])} 行）："
            f"ID列={i_id} 状态列={i_status} locator列={i_loc} 覆盖度列={i_cov}"
        )
        for ln, cells in t["rows"]:
            idv = (cells[i_id] if i_id < len(cells) else "").replace("*", "").strip()
            if not idv:
                continue
            if idv in seen:
                hard.append(f"ID 重复：{idv}（另见 {seen[idv]}，本行第 {ln+1} 行）")
            else:
                seen[idv] = f"第{ln+1}行"
            region, letter = classify_id(idv)
            if len(cells) != len(t["header"]):
                hard.append(
                    f"第{ln+1}行（{idv}）列数 {len(cells)} ≠ 表头 {len(t['header'])} 列——表格已错位"
                )
            if not region and not letter:
                hard.append(f"第{ln+1}行 ID 不合规：{idv}（应为 D01 / JP-D01 / DE-R01 这类形式）")
                continue
            status_raw = cells[i_status] if (i_status is not None and i_status < len(cells)) else ""
            status = canon_status(status_raw)
            if i_status is not None:
                if not status_raw.strip():
                    no_status.append(f"{idv}（第{ln+1}行）")
                elif not status:
                    bad_status.append(f"{idv}：无法识别「{status_raw[:40]}」")
            loc_raw = cells[i_loc] if (i_loc is not None and i_loc < len(cells)) else ""
            if i_loc is not None and loc_raw.strip():
                if "待确认" in loc_raw:
                    bad_locator.append(f"{idv}：locator_type 写「{loc_raw[:30]}」——未核实应记 unverified")
                else:
                    m_loc = LOCATOR_TOKEN_RE.search(loc_raw)
                    plain = loc_raw.replace("*", "").replace("`", "").strip()
                    if m_loc:
                        pass
                    elif plain in ("非适用", "n/a", "-", ""):
                        pass
                    else:
                        bad_locator.append(f"{idv}：locator_type 非法「{loc_raw[:30]}」")
            # 无状态列的表（如大陆表以「起止印刷页/文件名」记实）不判定可引性，避免误报
            cov = cells[i_cov] if (i_cov is not None and i_cov < len(cells)) else ""
            if i_status is None:
                continue
            okc, why = citable(region, letter, status or status_raw, cov)
            if not okc:
                not_citable.append(f"{idv}：{why}")

    print("=" * 66)
    print(f"台账校验：{path}")
    print("=" * 66)
    for s in per_table:
        print("  " + s)
    print(f"  条目总数：{len(seen)}")
    print()
    if hard:
        print(f"✗ 硬错误 {len(hard)} 项：")
        for x in hard:
            print("   - " + x)
    if bad_status or bad_locator or no_status:
        print(f"✗ 字段错误：")
        for x in bad_status:
            print("   - 获取状态不可识别：" + x)
        for x in bad_locator:
            print("   - locator_type 不合规：" + x)
        for x in no_status:
            print("   - 获取状态为空：" + x)
    if not_citable:
        print(f"⚠ 不可作为「有据」材料的条目 {len(not_citable)} 项（不阻断，但不得进入拟入选清单或承担论证）：")
        for x in not_citable:
            print("   - " + x)
    for w in warn:
        print("⚠ " + w)
    ok = not hard and not bad_status and not bad_locator and not no_status
    print()
    print("✓ 台账校验通过" if ok else "✗ 台账校验未通过（请修正上面标 ✗ 的项）")
    return 0 if ok else 1


def cmd_stats(path: pathlib.Path) -> int:
    txt = read_text(path)
    lines = txt.replace("\r\n", "\n").split("\n")
    tables = parse_tables(lines)
    counter: collections.Counter[str] = collections.Counter()
    citable_n = 0
    not_citable_n = 0
    for t in tables:
        i_id = col_of(t, "id")
        i_status = col_of(t, "获取状态", "状态")
        i_cov = col_of(t, "read_coverage", "阅读覆盖")
        if i_id is None or i_status is None:
            continue
        for _ln, cells in t["rows"]:
            idv = (cells[i_id] if i_id < len(cells) else "").replace("*", "").strip()
            if not idv:
                continue
            status = canon_status(cells[i_status] if i_status < len(cells) else "")
            region, letter = classify_id(idv)
            cov = cells[i_cov] if (i_cov is not None and i_cov < len(cells)) else ""
            counter[status or "（未识别）"] += 1
            okc, _ = citable(region, letter, status, cov)
            citable_n += 1 if okc else 0
            not_citable_n += 0 if okc else 1

    print("=" * 66)
    print(f"五态统计：{path}")
    print("=" * 66)
    for k in CANON_STATUS:
        if counter.get(k):
            print(f"  {k:<22} {counter[k]:>3}")
    for k, v in counter.items():
        if k not in CANON_STATUS and k != "（未识别）":
            print(f"  {k:<22} {v:>3}  （规范外写法，建议统一）")
    if counter.get("（未识别）"):
        print(f"  （未识别）              {counter['（未识别）']:>3}")
    print()
    print(f"  可作为「有据」材料：{citable_n} 项")
    print(f"  不可作为「有据」材料：{not_citable_n} 项")
    return 0


def cmd_normalize(path: pathlib.Path) -> int:
    txt = read_text(path)
    crlf, lf = line_report(txt)
    lines = [ln.rstrip() for ln in txt.replace("\r\n", "\n").split("\n")]
    out = "\n".join(lines)
    if not out.endswith("\n"):
        out += "\n"
    path.write_bytes(out.encode("utf-8"))
    print(f"已归一化行尾为 LF：原 CRLF {crlf} 行 / LF {lf} 行 → 全部 LF；已去除行尾空白")
    return 0


def cmd_upsert(path: pathlib.Path, idv: str, settings: list[str], append_missing: bool) -> int:
    txt = read_text(path)
    lines = txt.replace("\r\n", "\n").split("\n")
    tables = parse_tables(lines)

    target = None
    row_ln = None
    row_cells: list[str] = []
    for t in tables:
        i_id = col_of(t, "id")
        if i_id is None:
            continue
        for ln, cells in t["rows"]:
            if (cells[i_id] if i_id < len(cells) else "").replace("*", "").strip() == idv:
                target, row_ln, row_cells = t, ln, cells
                break
        if target is not None:
            break

    kv: dict[str, str] = {}
    for s in settings:
        if "=" not in s:
            print(f"参数格式错误（应为 列名=值）：{s}", file=sys.stderr)
            return 2
        k, v = s.split("=", 1)
        kv[k.strip()] = v.strip()

    if target is None:
        # 新建：挂到列数最多的那张表（通常是主表）
        cands = [t for t in tables if col_of(t, "id") is not None]
        if not cands:
            print("未找到含 ID 列的表格，无法新建行", file=sys.stderr)
            return 2
        target = max(cands, key=lambda t: len(t["header"]))
        cells = [""] * len(target["header"])
        id_col = col_of(target, "id")
        if id_col is None:
            id_col = 0
        cells[id_col] = idv
        for k, v in kv.items():
            idx = col_of(target, k)
            if idx is None:
                print(f"提示：该表无列「{k}」，已忽略", file=sys.stderr)
                continue
            cells[idx] = v
        insert_at = target["rows"][-1][0] + 1 if target["rows"] else target["start"] + 2
        lines.insert(insert_at, "| " + " | ".join(cells) + " |")
        path.write_bytes(("\n".join(lines).rstrip("\n") + "\n").encode("utf-8"))
        print(f"已新增行 {idv}（{len(cells)} 列，插在第 {insert_at+1} 行）")
        return 0

    # 更新：只改指定列，保持列数
    for k, v in kv.items():
        idx = col_of(target, k)
        if idx is None:
            print(f"提示：该表无列「{k}」，已忽略", file=sys.stderr)
            continue
        while len(row_cells) <= idx:
            row_cells.append("")
        row_cells[idx] = v
    if len(row_cells) != len(target["header"]):
        print(
            f"✗ 该行列数 {len(row_cells)} 与表头 {len(target['header'])} 不一致，已拒绝写入（请先用 normalize 或手工修表格）",
            file=sys.stderr,
        )
        return 1
    lines[row_ln] = "| " + " | ".join(row_cells) + " |"
    path.write_bytes(("\n".join(lines).rstrip("\n") + "\n").encode("utf-8"))
    print(f"已更新 {idv}（第 {row_ln+1} 行）：{', '.join(kv.keys())}")
    return 0


def cmd_remove(path: pathlib.Path, idv: str) -> int:
    txt = read_text(path)
    lines = txt.replace("\r\n", "\n").split("\n")
    tables = parse_tables(lines)
    for t in tables:
        i_id = col_of(t, "id")
        if i_id is None:
            continue
        for ln, cells in t["rows"]:
            if (cells[i_id] if i_id < len(cells) else "").replace("*", "").strip() == idv:
                del lines[ln]
                path.write_bytes(("\n".join(lines).rstrip("\n") + "\n").encode("utf-8"))
                print(f"已删除 {idv}（原第 {ln+1} 行）")
                return 0
    print(f"未找到 {idv}", file=sys.stderr)
    return 2


def main() -> int:
    ap = argparse.ArgumentParser(description="plan/sources.md 台账程序化维护与硬校验")
    ap.add_argument("cmd", choices=["check", "stats", "normalize", "upsert", "remove"])
    ap.add_argument("ledger", type=pathlib.Path)
    ap.add_argument("--id", default="", help="upsert/remove 的目标 ID（如 JP-D03）")
    ap.add_argument("--set", action="append", default=[], metavar="列=值", help="upsert：要设置的列与值，可重复")
    ap.add_argument("--append-missing", action="store_true", help="（保留参数）新增行时是否允许追加到主表")
    a = ap.parse_args()

    if not a.ledger.is_file():
        print(f"找不到台账文件：{a.ledger}", file=sys.stderr)
        return 2

    if a.cmd == "check":
        return cmd_check(a.ledger)
    if a.cmd == "stats":
        return cmd_stats(a.ledger)
    if a.cmd == "normalize":
        return cmd_normalize(a.ledger)
    if a.cmd == "upsert":
        if not a.id or not a.set:
            print("upsert 需同时提供 --id 与至少一个 --set", file=sys.stderr)
            return 2
        return cmd_upsert(a.ledger, a.id, a.set, a.append_missing)
    if a.cmd == "remove":
        if not a.id:
            print("remove 需提供 --id", file=sys.stderr)
            return 2
        return cmd_remove(a.ledger, a.id)
    return 2


if __name__ == "__main__":
    sys.exit(main())
