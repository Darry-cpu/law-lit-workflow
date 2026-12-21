# -*- coding: utf-8 -*-
"""P0 法学选题红队纠错批判程序：生成记录表骨架并执行防空壳硬门控校验。

用法::

    # 1) 生成本次任务的红队记录表
    python topic_redteam.py --init plan/topic-redteam.md --title "论文题目" --type 规范论文

    # 2) 硬门控校验（进入 P1 前必跑；未处置致命项、空洞占位或无研究者终裁将返回退出码 1）
    python topic_redteam.py --check plan/topic-redteam.md
"""
from __future__ import annotations

import argparse
import datetime
import pathlib
import re
import sys

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_ROOT / "assets" / "topic-redteam-template.md"

PLACEHOLDERS = ("待填", "待补充", "待研究者", "TODO", "TBD", "FIXME")
VALID_RESOLVED_FATAL = ("已修改选题", "已实质反驳", "已降级范围")
VALID_DECISIONS = ("同意进入P1", "同意进入 P1", "修改后重审", "放弃选题")


def init_redteam_file(out_path: pathlib.Path, title: str, paper_type: str) -> int:
    if not TEMPLATE_PATH.is_file():
        print(f"错误：未找到红队模板 {TEMPLATE_PATH}", file=sys.stderr)
        return 1
    content = TEMPLATE_PATH.read_text(encoding="utf-8")
    today = datetime.date.today().isoformat()
    content = (
        content.replace("{{TITLE}}", title or "（请填写拟定题目）")
        .replace("{{TYPE}}", paper_type or "规范论文")
        .replace("{{DATE}}", today)
    )
    if "实证" in (paper_type or "") and "R6" not in content.split("## 一、红队攻击清单", 1)[-1]:
        extra = "| RT-4 | R6 数据可得性与实证选择偏差 | 致命 | 待填：核查裁判文书上网率偏差、缺失值编码与信度校验可行性 | 待填：写明数据边界与稳健性方案 | 待处置 |\n"
        content = content.replace("\n## 二、研究者终裁", extra + "\n## 二、研究者终裁", 1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8", newline="\n")
    print(f"已生成法学红队批判记录表：{out_path}")
    print("下一步：对照 references/topic-redteam-guide.md 填写具体法学攻击与应对方案，并交由研究者本人填写终裁后运行 --check。")
    return 0


def parse_attack_rows(text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 6:
            continue
        if cells[0] in ("编号", "---") or set(cells[0]) <= {"-", ":"}:
            continue
        rows.append(
            {
                "id": cells[0],
                "dim": cells[1],
                "severity": cells[2],
                "attack": cells[3],
                "response": cells[4],
                "status": cells[5],
            }
        )
    return rows


def check_redteam_file(md_path: pathlib.Path) -> int:
    if not md_path.is_file():
        print(f"错误：未找到红队记录表 {md_path}（请先运行 --init 生成并完成批判）", file=sys.stderr)
        return 1

    text = md_path.read_text(encoding="utf-8")
    problems: list[str] = []

    # 1) 提取论文类型
    m_type = re.search(r"\*\*论文类型\*\*[：:]\s*(.+)", text)
    paper_type = m_type.group(1).strip() if m_type else ""
    is_empirical = "实证" in paper_type

    # 2) 解析攻击行并反空壳检查
    rows = parse_attack_rows(text)
    print(f"红队攻击条目数：{len(rows)} 条（要求 ≥3 条）")
    if len(rows) < 3:
        problems.append(f"红队攻击条目不足 3 条（当前仅 {len(rows)} 条），须至少覆盖 3 个法学专属维度")

    has_r6 = False
    fatal_total = 0
    fatal_unresolved: list[str] = []

    for r in rows:
        rid = r["id"]
        if "R6" in r["dim"] or "数据" in r["dim"] or "实证" in r["dim"] or "偏差" in r["dim"]:
            has_r6 = True
        for field_name, val in (("红队质疑", r["attack"]), ("应对方案", r["response"]), ("处置状态", r["status"])):
            if not val or any(ph in val for ph in PLACEHOLDERS):
                problems.append(f"{rid} 的「{field_name}」仍为空或含占位词，禁止空壳打卡")
        if len(re.sub(r"\s+", "", r["attack"])) < 15:
            problems.append(f"{rid} 的「红队质疑」过于简略（<15字），须写明具体法条、学说、判例或样本依据")
        if len(re.sub(r"\s+", "", r["response"])) < 10:
            problems.append(f"{rid} 的「应对方案」过于简略（<10字），须给出具体修正或反驳思路")
        if "致命" in r["severity"]:
            fatal_total += 1
            if not any(ok_tag in r["status"] for ok_tag in VALID_RESOLVED_FATAL):
                fatal_unresolved.append(f"{rid}({r['status']})")

    if is_empirical and not has_r6:
        problems.append("论文类型为实证论文，红队清单必须包含至少 1 条 R6（数据可得性与实证选择偏差）攻击核查")

    if fatal_unresolved:
        problems.append(
            f"存在未实质处置的「致命」级红队漏洞：{fatal_unresolved} —— 须修改选题/降级范围/实质反驳后方可进入 P1"
        )

    # 3) 校验「研究者终裁」必须由研究者本人填写（AI 不得代拍板）
    m_dec = re.search(r"\*\*研究者终裁结论\*\*[：:]\s*(.+)", text)
    m_sig = re.search(r"\*\*确认签名\s*/\s*日期\*\*[：:]\s*(.+)", text)
    decision_val = m_dec.group(1).strip() if m_dec else ""
    sig_val = m_sig.group(1).strip() if m_sig else ""

    print(f"致命项统计：共 {fatal_total} 项，未处置 {len(fatal_unresolved)} 项")
    print(f"研究者终裁：{decision_val or '（未填写）'}")

    if not decision_val or any(ph in decision_val for ph in PLACEHOLDERS):
        problems.append("「研究者终裁结论」尚未由研究者本人填写（红队/AI 严禁代拍板）")
    elif re.search(r"AI|红队代|自动通过", decision_val, re.I):
        problems.append("「研究者终裁结论」不得由 AI 或红队代签，须研究者本人明确确认")
    elif "同意进入" not in decision_val:
        problems.append(f"研究者终裁为「{decision_val}」，尚未批准进入 P1 检索")

    if not sig_val or any(ph in sig_val for ph in PLACEHOLDERS):
        problems.append("「确认签名 / 日期」尚未填写，请研究者确认后落款")

    if problems:
        print("\n红队门控校验未通过：")
        for p in problems:
            print(f"  - {p}")
        return 1

    print("\n✓ 法学选题红队纠错批判门控通过：全部致命项已处置且获研究者本人终裁批准，可进入 P1。")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="P0 法学选题红队纠错批判工具")
    ap.add_argument("--init", metavar="MD_PATH", help="生成红队批判记录表至指定路径")
    ap.add_argument("--title", default="", help="配合 --init 使用：拟定论文题目")
    ap.add_argument("--type", dest="paper_type", default="规范论文", help="配合 --init 使用：规范论文/实证论文/文献综述")
    ap.add_argument("--check", metavar="MD_PATH", help="硬门控校验已填写的红队记录表")
    a = ap.parse_args()

    if a.init:
        return init_redteam_file(pathlib.Path(a.init), a.title, a.paper_type)
    if a.check:
        return check_redteam_file(pathlib.Path(a.check))

    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
