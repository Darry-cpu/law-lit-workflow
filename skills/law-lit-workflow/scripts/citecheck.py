# -*- coding: utf-8 -*-
"""按《法学引注手册（第二版）》及期刊中文引注体例核对论文脚注，输出逐项问题清单。

用法::

    python citecheck.py 论文.md
    python citecheck.py 论文.md --style plan/引注体例_期刊要求.md
    python citecheck.py 论文.md --max-repeat 5 --allow-abbrev
    python citecheck.py 论文.md --warn-only

检查项：
  A 略写：稿件不得使用「前注X／同前注／同上注」式略写（投稿体例一·6·3）
  B 重复引用超过上限（默认 3 次，按「作者＋篇名/书名」归一化统计）
  C 概括引用未标「参见」（排除直引、块引用、法律法规、司法判例案号与官方统计公报）
  D 句中直引字词的注号位置：应紧接后引号、置于句读标点之前
  E 连续页码应用短横线「-」而非一字线/破折号「—」
  F 阿拉伯数字与汉字之间不应有多余空格
  G 外籍作者姓名前应加方括号/六角括号注明国籍（如 [德] 卡尔·拉伦茨）
  H 集刊（连续出版物）应标主编与出版社及年份（硬拦截）
  I 完全重复的脚注【人工确认项，不计入硬拦截退出码；相邻重复时高亮提示核对】
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
from collections import Counter, defaultdict

MARK = re.compile(r"\[\^(\d+)\]")
DEF_HEAD = re.compile(r"^\[\^(\d+)\]:\s*(.*)$")
FOOTNOTE_HEADING = re.compile(r"^#{1,3}\s*(?:脚注|注释)\s*$")
CJK = r"\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
SPACE_AROUND_NUM = re.compile(rf"([{CJK}]) +(\d)|(\d) +([{CJK}])")
ABBREV = re.compile(r"前注\s*\d*|同前注|同上注|同注\s*\d+|ibid|op\.\s*cit", re.I)

FOREIGN_GIVEN = re.compile(
    r"(?:^|[、，,\s])(?:伦纳德|凯文|约翰|迈克尔|玛丽|威廉|罗伯特|查尔斯|托马斯|"
    r"卡尔|汉斯|罗纳德|哈特|尤尔根|克劳斯|君特|弗里德里希|理查德|大卫|保罗|彼得|马克斯)"
)
NATION_PREFIX = re.compile(r"^(?:\[[^\]]+\]|【[^】]+】|〔[^〕]+〕|（[^）]{1,4}）|\([^)]{1,4}\))")
PRIMARY_SOURCE = re.compile(
    r"^(?:《[^》]+(?:法|条例|规定|办法|解释|决定|意见|通知|纲要|公报|报告|宪法|章程)》"
    r"|[（(]\d{4}[）)][\u4e00-\u9fff]+\d+[\u4e00-\u9fff]+\d+号"
    r"|最高人民法院|最高人民检察院|国务院|全国人民代表大会)"
)


def extract_body_and_defs(text: str) -> tuple[str, dict[int, str]]:
    """安全分离正文与脚注定义，不因缺失 '## 脚注' 标题而崩溃。"""
    lines = text.splitlines()
    body_lines: list[str] = []
    defs: dict[int, str] = {}
    in_fn = False
    cur_id: int | None = None
    cur_buf: list[str] = []

    def flush() -> None:
        nonlocal cur_id, cur_buf
        if cur_id is not None:
            defs[cur_id] = " ".join(x.strip() for x in cur_buf if x.strip()).strip()
            cur_id = None
            cur_buf = []

    for line in lines:
        if FOOTNOTE_HEADING.match(line.strip()):
            flush()
            in_fn = True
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
            flush()
        if not in_fn:
            body_lines.append(line)

    flush()
    return "\n".join(body_lines), defs


def strip_see_prefix(text: str) -> str:
    return re.sub(r"^(?:参见|详见|参看)\s*", "", text.strip())


def parse_footnote(text: str) -> dict:
    raw = text.strip()
    see = bool(re.match(r"^(?:参见|详见|参看)", raw))
    clean = strip_see_prefix(raw)
    abbrev = bool(ABBREV.search(raw))

    m_author = re.match(r"^([^：《]+?)：", clean)
    author = m_author.group(1).strip() if m_author else ""

    # 第一对书名号通常为篇名或专著书名；若有「载《刊名》」则第二处为期刊/集刊名
    first_title_m = re.search(r"《([^》]+)》", clean)
    work_title = first_title_m.group(1).strip() if first_title_m else ""
    journal_m = re.search(r"载《([^》]+)》", clean)
    journal = journal_m.group(1).strip() if journal_m else ""

    pages = re.findall(r"第\s*([\d、\-—－～~]+)\s*页", clean)
    em_dash_page = any(ch in p for p in pages for ch in ("—", "－", "～", "~"))

    # 归一化文献唯一键：优先「作者｜篇名/书名」，消除不同专著前8字撞车与「参见」前缀分裂
    norm_author = NATION_PREFIX.sub("", author).strip()
    if norm_author and work_title:
        work_key = f"{norm_author}：《{work_title}》"
    elif work_title:
        work_key = f"《{work_title}》"
    else:
        a_m = re.search(r"([\u4e00-\u9fff]{2,4}(?:等)?)文", clean)
        work_key = f"{a_m.group(1)}文" if a_m else clean[:18]

    # 外籍作者国籍检测：作者名含中圆点（卡尔·拉伦茨）或常见译名，且未标国籍括号
    has_middle_dot = bool(re.search(r"[·•・]", author))
    has_foreign_given = bool(FOREIGN_GIVEN.search(author))
    foreign_no_nation = (has_middle_dot or has_foreign_given) and not NATION_PREFIX.match(clean)

    serial = bool(
        ("论丛" in journal or "评论" in journal or "研究" in journal or "辑" in clean)
        and re.search(r"第\s*\d+\s*[辑卷]|主编", clean)
        and "年第" not in clean
    ) or ("论丛" in journal and "年第" not in clean)

    is_primary = bool(PRIMARY_SOURCE.match(clean)) and not m_author

    return {
        "raw": raw,
        "clean": clean,
        "see": see,
        "abbrev": abbrev,
        "author": author,
        "work_title": work_title,
        "journal": journal,
        "work_key": work_key,
        "pages": pages,
        "em_dash_page": em_dash_page,
        "foreign_no_nation": foreign_no_nation,
        "serial": serial,
        "is_primary": is_primary,
    }


def load_style_overrides(style_path: str | None, args: argparse.Namespace) -> tuple[bool, int]:
    """若传入期刊引注体例文件，可按其中的明确规则自动微调略写许可与重复上限。"""
    allow_abbrev = args.allow_abbrev
    max_repeat = args.max_repeat
    if style_path:
        p = pathlib.Path(style_path)
        if not p.exists():
            raise FileNotFoundError(f"未找到指定的体例文件：{p}")
        st = p.read_text(encoding="utf-8")
        if re.search(r"允许略写|采用略写|可使用「?前注", st) and not re.search(r"不得.{0,6}略写|不采用略写", st):
            allow_abbrev = True
        m_rep = re.search(r"重复引用.{0,12}?不超过\s*(\d+)\s*次", st)
        if m_rep:
            max_repeat = int(m_rep.group(1))
    return allow_abbrev, max_repeat


def main() -> int:
    ap = argparse.ArgumentParser(description="核对法学论文 Markdown 脚注体例")
    ap.add_argument("md", help="待核对的论文 Markdown 文件")
    ap.add_argument("--style", default=None, help="可选：期刊引注体例说明文件（.md/.txt）")
    ap.add_argument("--max-repeat", type=int, default=3, help="同一文献最大重复引用次数（默认 3，0 表示不限）")
    ap.add_argument("--allow-abbrev", action="store_true", help="允许使用「前注X」式略写")
    ap.add_argument("--no-require-see", action="store_true", help="不强制非直引脚注加「参见」")
    ap.add_argument("--warn-only", action="store_true", help="仅输出报告，发现问题仍返回退出码 0")
    a = ap.parse_args()

    text = pathlib.Path(a.md).read_text(encoding="utf-8")
    allow_abbrev, max_repeat = load_style_overrides(a.style, a)
    body, defs = extract_body_and_defs(text)

    if not defs:
        print("未检测到任何脚注定义（[^n]: ...）。")
        return 0 if a.warn_only else 1

    parsed = {cid: parse_footnote(t) for cid, t in defs.items()}

    # 仅按紧邻注号处的字符判定是否为直引，不再误把前40字内出现过引号的后续注号算作直引
    direct_ids: set[int] = set()
    blockquote_ids: set[int] = set()
    pos_issue: list[int] = []

    for m in MARK.finditer(body):
        cid = int(m.group(1))
        line_start = body.rfind("\n", 0, m.start()) + 1
        cur_line = body[line_start:m.start()]
        if cur_line.lstrip().startswith(">"):
            blockquote_ids.add(cid)
        b = cur_line.rstrip()
        if not b:
            continue
        if b[-1] in '”」』"':
            direct_ids.add(cid)
        elif (
            len(b) >= 2
            and b[-1] in "。，、；：！？"
            and b[-2] in '”」』"'
            and not parsed.get(cid, {}).get("see", False)
        ):
            # 句中字词直引把句读放在了引号与注号之间（且非带「参见」的整句概括引用）
            pos_issue.append(cid)
            direct_ids.add(cid)

    counter: Counter[str] = Counter()
    for cid, info in parsed.items():
        if not info["abbrev"] and not info["is_primary"]:
            counter[info["work_key"]] += 1

    hard_failures: list[str] = []

    print("=" * 66)
    print(f"A. 略写脚注（{'允许略写' if allow_abbrev else '投稿默认不采用略写'}）")
    ab = sorted(c for c, info in parsed.items() if info["abbrev"])
    print(f"   {len(ab)} / {len(defs)} 条为略写：{ab}")
    if ab and not allow_abbrev:
        hard_failures.append(f"A 存在略写脚注：{ab}")

    print(f"\nB. 同一文献重复引用次数（上限：{max_repeat if max_repeat > 0 else '不限'} 次）")
    over_rep = []
    for k, v in counter.most_common():
        over = max_repeat > 0 and v > max_repeat
        if over:
            over_rep.append((k, v))
        flag = "  ← 超限" if over else ""
        print(f"   {k:<30} {v} 次{flag}")
    if over_rep:
        hard_failures.append(f"B 同一文献重复引用超限：{over_rep}")

    print("\nC. 概括引用未加「参见」")
    should_see = sorted(
        c for c, info in parsed.items()
        if c not in direct_ids
        and c not in blockquote_ids
        and not info["is_primary"]
        and not info["abbrev"]
    )
    missing_see = [c for c in should_see if not parsed[c]["see"]]
    print(f"   非直引学说文献 {len(should_see)} 条，其中未加「参见」{len(missing_see)} 条：{missing_see}")
    if missing_see and not a.no_require_see:
        hard_failures.append(f"C 概括引用未加「参见」：{missing_see}")

    print("\nD. 直引字词的注号位置（应紧接后引号、置于句读标点之前）")
    print(f"   直引 {len(direct_ids)} 条，注号置于句读之后 {len(pos_issue)} 条：{sorted(pos_issue)}")
    if pos_issue:
        hard_failures.append(f"D 直引注号错置于句读之后：{sorted(pos_issue)}")

    print("\nE. 连续页码用短横线「-」")
    em = sorted(c for c, info in parsed.items() if info["em_dash_page"])
    print(f"   使用破折号/波浪线「—/～/－」的 {len(em)} 条：{em}")
    if em:
        hard_failures.append(f"E 页码区间未使用半角短横线：{em}")

    print("\nF. 阿拉伯数字与汉字之间的多余空格")
    n_body = len(SPACE_AROUND_NUM.findall(body))
    n_fn = sum(len(SPACE_AROUND_NUM.findall(t)) for t in defs.values())
    print(f"   正文命中 {n_body} 处；脚注中另有 {n_fn} 处")
    ex = [m.group(0) for m in SPACE_AROUND_NUM.finditer(body)][:6]
    if ex:
        print(f"   正文示例：{ex}")
    if n_body + n_fn > 0:
        hard_failures.append(f"F 汉字与数字间存在多余空格（正文 {n_body} 处，脚注 {n_fn} 处）")

    print("\nG. 外籍作者国籍标注")
    fg = sorted(c for c, info in parsed.items() if info["foreign_no_nation"])
    print(f"   疑似缺国籍标注：{fg}")
    for c in fg:
        print(f"     [{c}] {defs[c][:70]}")
    if fg:
        hard_failures.append(f"G 疑似外籍作者未标国籍：{fg}")

    print("\nH. 集刊／连续出版物的出版信息（应标主编与出版社及年份）")
    missing_serial_pub = []
    for c in sorted(parsed):
        info = parsed[c]
        if info["serial"]:
            has_pub = ("出版社" in info["clean"]) and ("年版" in info["clean"] or "年" in info["clean"])
            if not has_pub:
                missing_serial_pub.append(c)
            print(f"   第{c}条 集刊核查：{'已含出版信息' if has_pub else '缺出版社/年份'}｜{defs[c][:75]}")
    if missing_serial_pub:
        hard_failures.append(f"H 集刊缺少出版社或年份：{missing_serial_pub}")

    print("\n" + "=" * 66)
    print("I. 完全重复的脚注【人工确认项，不计入硬拦截退出码】")
    seen: dict[str, list[int]] = defaultdict(list)
    for c in sorted(defs):
        seen[defs[c]].append(c)
    exact_dups = {t: cs for t, cs in seen.items() if len(cs) > 1}
    for t, cs in exact_dups.items():
        print(f"   {cs} -> {t[:70]}")
    if not exact_dups:
        print("   无")
    if exact_dups:
        adj = [cs for cs in exact_dups.values() if any(cs[i + 1] - cs[i] == 1 for i in range(len(cs) - 1))]
        if adj:
            print(f"   [人工确认] 存在相邻完全重复脚注 {adj}，请人工核对引文页码是否确实相同或应合并。")
        else:
            print("   [人工确认] 存在跨段完全重复脚注，禁用略写体例下可合法存在，请人工确认页码无误。")

    if hard_failures:
        print("\n发现引注体例问题：")
        for item in hard_failures:
            print(f"  - {item}")
        return 0 if a.warn_only else 1

    print("\n引注体例核查全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
