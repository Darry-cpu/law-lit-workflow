# -*- coding: utf-8 -*-
"""按《中国法学》引注体例（默认）核对论文脚注，覆盖中文与英、德、日、法五语种。

优先级：用户 --style 指定的目标刊物体例 ＞ 《中国法学》默认配置 ＞ 通用手册。
体例细则见 references/zhongguofaxue-citation-guide.md。

用法::

    python citecheck.py 论文.md
    python citecheck.py 论文.md --style plan/引注体例_期刊要求.md
    python citecheck.py 论文.md --max-repeat 5 --allow-abbrev
    python citecheck.py 论文.md --warn-only

检查项：
  A 略写：投稿不采用略写——中文「前注X／同前注／同上注」，英文 Id./supra note，
    法文 Ibid./op. cit.，德文 (Fn. X)（均属面向投稿的保守默认，--allow-abbrev 可放行；中文部分为刊方明文）
  B 重复引用超过上限（默认 3 次，按「作者＋篇名/书名」归一化统计）
  C 概括引用未加引领词（中文「参见」/英文 See/德文 vgl./日文句尾「参照」）
  D 句中直引字词的注号位置：应紧接后引号、置于句读标点之前
  E 连续页码应用短横线「-」而非一字线/破折号「—」
  F 阿拉伯数字与汉字之间不应有多余空格（仅检查中文片段，放行外文合法空格与日文卷号）
  G 外籍作者姓名前应加方括号注明国籍（仅中文片段）
  H 集刊（连续出版物）应标主编与出版社及年份；台湾「卷期＋公元年」格式不误判
  I 完全重复的脚注【人工确认项，不计入硬拦截退出码】
  J 台湾文献禁用「国立／國立／中央」字样（硬拦截）
  K 英文页码单复数一律用 p.，禁 pp.（硬拦截）
  L 英文文章名应斜体、不加双引号（硬拦截）
  M 中外文混排时，整条脚注结尾句号须与最后一条文献的语种一致（硬拦截）
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
from collections import Counter, defaultdict

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _md_utils import split_body_and_footnotes, strip_html_comments

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
FOREIGN_WHITELIST = SKILL_ROOT / "references" / "foreign-journal-whitelist.json"

MARK = re.compile(r"\[\^(\d+)\]")
CJK = r"\u4e00-\u9fff\u3000-\u303f\uff00-\uffef"
SPACE_AROUND_NUM = re.compile(rf"([{CJK}]) +(\d)|(\d) +([{CJK}])")

# 中文略写（刊方明文）
ABBREV_ZH = re.compile(r"前注\s*\d*|同前注|同上注|同注\s*\d+", re.I)
# 外文略写（本项目面向投稿的保守默认）
ABBREV_EN = re.compile(r"(?<![A-Za-z])Id\.|(?<![A-Za-z])id\.|\bsupra\s+note\b", re.I)
ABBREV_FR = re.compile(r"(?<![A-Za-z])Ibid\.|\bop\.\s*cit\.?", re.I)
ABBREV_DE = re.compile(r"(?<![A-Za-z])Fn\.\s*\d+")

FOREIGN_GIVEN = re.compile(
    r"(?:^|[、，,\s])(?:伦纳德|凯文|约翰|迈克尔|玛丽|威廉|罗伯特|查尔斯|托马斯|"
    r"卡尔|汉斯|罗纳德|哈特|尤尔根|克劳斯|君特|弗里德里希|理查德|大卫|保罗|彼得|马克斯)"
)
NATION_PREFIX = re.compile(r"^(?:\[[^\]]+\]|【[^】]+】|〔[^〕]+〕|（[^）]{1,4}）|\([^)]{1,4}\))")
PRIMARY_SOURCE = re.compile(
    r"^(?:《[^》]+(?:法|条例|规定|办法|解释|决定|意见|通知|纲要|公报|报告|宪法|章程)》"
    r"|[（(]\d{4}[）)][\u4e00-\u9fff]+\d+[\u4e00-\u9fff]+\d+号"
    r"|最高人民法院|最高人民检察院|国务院|全国人民代表大会"
    r"|司法院[释釋]字|司法院大法官|[宪憲]法法庭"
    r"|大[審审]院\s*\d{4}\s*年|最高裁判所\s*\d{4}\s*年"
    r"|BVerfGE\s+\d+|BGH\s+[A-Z]+|§\s*\d+[a-zA-Z]?\s+(?:[IVX]+\s+)?(?:StGB|BGB|StPO|ZPO|HGB|GG)\b|Art\.\s*\d+\s+(?:[IVX]+\s+)?GG\b"
    r"|Art\.\s*\d+\s+et\s+s\.|CE\.\s+\d+|CIJ,\s+"
    r"|.*\bU\.S\.C\.\s*§|.*\bU\.S\.\s+\d+\s*\(\d{4}\)|.*\bF\.\d+d\s+\d+|.*\*?v\.\*?\s+[A-Z])"
)

KANA = re.compile(r"[\u3040-\u309f\u30a0-\u30ff]")
CJK_CHAR = re.compile(r"[\u4e00-\u9fff]")
URL_RE = re.compile(r"https?://[^\s；;]+")

# 台湾「卷期＋公元年」：第47卷第4期（2018年）
TW_VOL_YEAR = re.compile(r"第\s*\d+\s*[卷期].{0,12}?[（(]\s*\d{4}\s*年\s*[）)]")
TW_MARKERS = ("司法院", "大法官", "憲法法庭", "宪法法庭", "释字", "釋字", "宪判", "憲判", "台湾", "臺灣", "台北", "臺北")
TW_FORBIDDEN = ("国立", "國立", "中央")


def load_tw_journals() -> set[str]:
    """从域外白名单读取台湾刊名与别名，用于 J 项最小化误判范围。"""
    try:
        import json

        data = json.loads(FOREIGN_WHITELIST.read_text(encoding="utf-8"))
        body = (data.get("regions") or {}).get("TW") or {}
        names = {j.get("name", "") for j in body.get("journals", []) if j.get("name")}
        names |= set((body.get("aliases") or {}).keys())
        names |= set((body.get("aliases") or {}).values())
        return {n for n in names if n}
    except Exception:  # noqa: BLE001
        return set()


def extract_body_and_defs(text: str) -> tuple[str, dict[int, str]]:
    """安全分离正文与脚注定义，不因缺失 '## 脚注' 标题而崩溃。"""
    body_lines, defs, _, _, _ = split_body_and_footnotes(text)
    return "\n".join(body_lines), defs


def split_segments(text: str) -> list[str]:
    """按分号拆分同注多文献，保护 URL、书名号/引号/括号内的分号与西文标点。"""
    placeholders: list[str] = []

    def _prot(m: re.Match) -> str:
        placeholders.append(m.group(0))
        return f"\u0000{len(placeholders) - 1}\u0000"

    protected = URL_RE.sub(_prot, text)
    pairs = {"《": "》", "「": "」", "『": "』", "“": "”", "‘": "’", "«": "»", "(": ")", "（": "）", "[": "]"}
    closers = set(pairs.values())
    segs: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in protected:
        if ch in pairs:
            depth += 1
        elif ch in closers:
            depth = max(0, depth - 1)
        if ch in "；;" and depth == 0:
            segs.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    segs.append("".join(cur))

    out: list[str] = []
    for s in segs:
        for i, ph in enumerate(placeholders):
            s = s.replace(f"\u0000{i}\u0000", ph)
        if s.strip():
            out.append(s.strip())
    return out


def detect_lang(seg: str) -> str:
    """判定单条文献语种：ja / fr / de / en / zh / unknown。"""
    s = seg or ""
    if KANA.search(s) or "頁" in s:
        return "ja"
    if re.search(r"«|»|\bn°|\bop\.\s*cit|\breq\.\s*n|\bet\s+s\.", s, re.I):
        return "fr"
    # 美国法典/判例也含 §（如 5 U.S.C. § 555），须先于德语 bare § 判定
    if re.search(r"\bU\.S\.C\.|\bU\.S\.\s+\d|\bF\.\d+d\b|\bVol\.\s*\d|\bpp?\.\s*\d|\*?\s*See\b|\bet al\.|\beds?\.|\*?v\.\*?\s+[A-Z]", s):
        return "en"
    if re.search(r"§|\bRn\.|(?<![A-Za-z.])S\.\s*\d|\bAufl\.|\bvgl\.|\bHrsg\.|\bZStW\b|\bNJW\b|\bBVerfGE\b|\bStGB\b|\bBGB\b|\bStPO\b|\bAbs\.", s):
        return "de"
    if CJK_CHAR.search(s):
        return "zh"
    if re.search(r"[A-Za-z]{3,}", s):
        return "en"
    return "unknown"


SEE_PATTERNS = {
    "zh": re.compile(r"^(?:参见|详见|参看)"),
    "en": re.compile(r"^\*?\s*See\b", re.I),
    "de": re.compile(r"^vgl\.", re.I),
    "fr": re.compile(r"^(?:Voir|Cf\.)", re.I),
}
ABBREV_PATTERNS = {"zh": ABBREV_ZH, "en": ABBREV_EN, "fr": ABBREV_FR, "de": ABBREV_DE}


def strip_see_prefix(text: str) -> str:
    t = text.strip()
    for pat in SEE_PATTERNS.values():
        if pat.match(t):
            return pat.sub("", t).strip()
    return t


def parse_footnote(text: str) -> dict:
    raw = text.strip()
    segments = split_segments(raw)
    langs = [detect_lang(s) for s in segments] or ["unknown"]

    see = any(SEE_PATTERNS.get(lang, SEE_PATTERNS["zh"]).match(s.strip()) for s, lang in zip(segments, langs))
    if any(lang == "ja" and re.search(r"参照\s*。?\s*$", s) for s, lang in zip(segments, langs)):
        see = True

    clean = strip_see_prefix(raw)
    abbrev = any(ABBREV_PATTERNS[lang].search(s) for s, lang in zip(segments, langs) if lang in ABBREV_PATTERNS)

    m_author = re.match(r"^([^：《]+?)：", clean)
    author = m_author.group(1).strip() if m_author else ""

    first_title_m = re.search(r"《([^》]+)》", clean)
    work_title = first_title_m.group(1).strip() if first_title_m else ""
    journal_m = re.search(r"载《([^》]+)》", clean)
    journal = journal_m.group(1).strip() if journal_m else ""

    pages = re.findall(r"第\s*([\d、\-—－～~]+)\s*页", clean)
    em_dash_page = any(ch in p for p in pages for ch in ("—", "－", "～", "~"))

    norm_author = NATION_PREFIX.sub("", author).strip()
    if norm_author and work_title:
        work_key = f"{norm_author}：《{work_title}》"
    elif work_title:
        work_key = f"《{work_title}》"
    else:
        # 外文文献以「首段前 40 字」作键，避免不同外文文献被并成一条
        head = strip_see_prefix(segments[0]) if segments else clean
        head = re.sub(r"\s+", " ", re.sub(r"\*", "", head))
        work_key = head[:40] if not CJK_CHAR.search(head) else (re.search(r"([\u4e00-\u9fff]{2,4}(?:等)?)文", clean).group(1) + "文" if re.search(r"([\u4e00-\u9fff]{2,4}(?:等)?)文", clean) else clean[:18])

    has_middle_dot = bool(re.search(r"[·•・]", author))
    has_foreign_given = bool(FOREIGN_GIVEN.search(author))
    foreign_no_nation = (has_middle_dot or has_foreign_given) and not NATION_PREFIX.match(clean)

    # 集刊判定：台湾「卷期＋公元年」格式一律不算集刊（修复误报）
    tw_vol_year = bool(TW_VOL_YEAR.search(clean))
    is_zh = any(l == "zh" for l in langs)
    serial = False
    if is_zh and not tw_vol_year:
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
        "abbrev": bool(abbrev),
        "author": author,
        "work_title": work_title,
        "journal": journal,
        "work_key": work_key,
        "pages": pages,
        "em_dash_page": em_dash_page,
        "foreign_no_nation": foreign_no_nation,
        "serial": serial,
        "is_primary": is_primary,
        "segments": segments,
        "langs": langs,
        "is_zh": is_zh,
        "tw_vol_year": tw_vol_year,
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
    ap = argparse.ArgumentParser(description="按《中国法学》体例核对法学论文脚注（含五语种）")
    ap.add_argument("md", help="待核对的论文 Markdown 文件")
    ap.add_argument("--style", default=None, help="可选：目标期刊引注体例说明文件（.md/.txt），其明文优先于默认体例")
    ap.add_argument("--max-repeat", type=int, default=3, help="同一文献最大重复引用次数（默认 3，0 表示不限）")
    ap.add_argument("--allow-abbrev", action="store_true", help="允许略写（中文前注/同上，外文 Id./Ibid./op. cit./(Fn. X)）")
    ap.add_argument("--no-require-see", action="store_true", help="不强制非直引脚注加引领词")
    ap.add_argument("--warn-only", action="store_true", help="仅输出报告，发现问题仍返回退出码 0")
    a = ap.parse_args()

    text = pathlib.Path(a.md).read_text(encoding="utf-8")
    allow_abbrev, max_repeat = load_style_overrides(a.style, a)
    body, defs = extract_body_and_defs(text)

    if not defs:
        print("未检测到任何脚注定义（[^n]: ...）。")
        return 0 if a.warn_only else 1

    parsed = {cid: parse_footnote(t) for cid, t in defs.items()}
    tw_journals = load_tw_journals()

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
            pos_issue.append(cid)
            direct_ids.add(cid)

    counter: Counter[str] = Counter()
    for cid, info in parsed.items():
        if not info["abbrev"] and not info["is_primary"]:
            counter[info["work_key"]] += 1

    hard_failures: list[str] = []
    style_label = "目标刊物体例（--style）" if a.style else "《中国法学》默认体例"
    print("=" * 66)
    print(f"引注体例：{style_label}")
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

    print("\nC. 概括引用未加引领词（中文参见／英文 See／德文 vgl.／日文句尾 参照）")
    should_see = sorted(
        c for c, info in parsed.items()
        if c not in direct_ids
        and c not in blockquote_ids
        and not info["is_primary"]
        and not info["abbrev"]
    )
    missing_see = [c for c in should_see if not parsed[c]["see"]]
    print(f"   非直引学说文献 {len(should_see)} 条，其中未加引领词 {len(missing_see)} 条：{missing_see}")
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

    print("\nF. 阿拉伯数字与汉字之间的多余空格（仅检查中文片段）")
    body_visible = strip_html_comments(body)
    n_body = len(SPACE_AROUND_NUM.findall(body_visible))
    zh_text = []
    for info in parsed.values():
        for s, lang in zip(info["segments"], info["langs"]):
            if lang in ("zh", "unknown"):
                zh_text.append(s)
    n_fn = sum(len(SPACE_AROUND_NUM.findall(t)) for t in zh_text)
    print(f"   正文命中 {n_body} 处；中文脚注片段中另有 {n_fn} 处")
    ex = [m.group(0) for m in SPACE_AROUND_NUM.finditer(body_visible)][:6]
    if ex:
        print(f"   正文示例：{ex}")
    if n_body + n_fn > 0:
        hard_failures.append(f"F 汉字与数字间存在多余空格（正文 {n_body} 处，脚注 {n_fn} 处）")

    print("\nG. 外籍作者国籍标注（仅中文片段）")
    fg = sorted(c for c, info in parsed.items() if info["foreign_no_nation"] and info["is_zh"])
    print(f"   疑似缺国籍标注：{fg}")
    for c in fg:
        print(f"     [{c}] {defs[c][:70]}")
    if fg:
        hard_failures.append(f"G 疑似外籍作者未标国籍：{fg}")

    print("\nH. 集刊／连续出版物的出版信息（台湾「卷期＋公元年」不误判）")
    missing_serial_pub = []
    for c in sorted(parsed):
        info = parsed[c]
        if info["tw_vol_year"]:
            print(f"   第{c}条 台湾卷期＋公元年格式：按期刊处理，无需主编")
            continue
        if info["serial"]:
            has_pub = ("出版社" in info["clean"]) and ("年版" in info["clean"] or "年" in info["clean"])
            if not has_pub:
                missing_serial_pub.append(c)
            print(f"   第{c}条 集刊核查：{'已含出版信息' if has_pub else '缺出版社/年份'}｜{defs[c][:75]}")
    if missing_serial_pub:
        hard_failures.append(f"H 集刊缺少出版社或年份：{missing_serial_pub}")

    print("\nJ. 台湾文献禁用「国立／國立／中央」字样")
    j_hits = []
    MAINLAND_CENTRAL = re.compile(r"中共中央|党中央|中央文献出版社|中央人民政府|中央编译出版社|中央党校")
    for c in sorted(parsed):
        info = parsed[c]
        bad_all: list[str] = []
        for seg in info["segments"]:
            is_tw = bool(tw_journals and any(n and n in seg for n in tw_journals)) or any(m in seg for m in TW_MARKERS)
            if not is_tw:
                continue
            seg_clean = MAINLAND_CENTRAL.sub("", seg)
            for t in TW_FORBIDDEN:
                if t in seg_clean and t not in bad_all:
                    bad_all.append(t)
        if bad_all:
            j_hits.append((c, bad_all))
            print(f"   第{c}条 命中禁用字样 {bad_all}｜{defs[c][:75]}")
    if not tw_journals:
        print("   [提示] 未读取到域外白名单，J 项仅按台湾标识词判定")
    if not j_hits:
        print("   无")
    if j_hits:
        hard_failures.append(f"J 台湾文献出现禁用字样：{[c for c, _ in j_hits]}")

    print("\nK. 英文页码单复数（一律用 p.，禁 pp.）")
    k_hits = []
    for c in sorted(parsed):
        info = parsed[c]
        for s, lang in zip(info["segments"], info["langs"]):
            if lang == "en" and re.search(r"(?<![A-Za-z])pp\.\s*\d", s):
                k_hits.append(c)
                break
    print(f"   命中 pp. 的 {len(k_hits)} 条：{sorted(set(k_hits))}")
    if k_hits:
        hard_failures.append(f"K 英文页码未统一用 p.：{sorted(set(k_hits))}")

    print("\nL. 英文文章名应斜体、不加双引号")
    l_hits = []
    for c in sorted(parsed):
        info = parsed[c]
        for s, lang in zip(info["segments"], info["langs"]):
            if lang != "en":
                continue
            if re.search(r"[\"“][^\"“”]{4,}[\"”]", s) and not re.search(r"\*[^*]{4,}\*", s):
                l_hits.append(c)
                break
    print(f"   命中「加引号未斜体」的 {len(l_hits)} 条：{sorted(set(l_hits))}")
    if l_hits:
        hard_failures.append(f"L 英文文章名应斜体且不加引号：{sorted(set(l_hits))}")

    print("\nM. 中外文混排时整条脚注结尾句号与末条语种一致")
    m_hits = []
    for c in sorted(parsed):
        info = parsed[c]
        langs = [l for l in info["langs"] if l not in ("unknown",)]
        if len(set(langs)) <= 1:
            continue
        last_lang = info["langs"][-1]
        tail = info["raw"].rstrip()[-1:]
        if last_lang in ("zh", "ja"):
            ok = tail in "。？！"
        else:
            ok = tail == "."
        if not ok:
            m_hits.append((c, last_lang, tail))
            print(f"   第{c}条 末条语种={last_lang} 结尾字符={tail!r}｜{defs[c][-40:]}")
    if not m_hits:
        print("   无")
    if m_hits:
        hard_failures.append(f"M 混排句末标点与末条语种不一致：{[c for c, _, _ in m_hits]}")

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
