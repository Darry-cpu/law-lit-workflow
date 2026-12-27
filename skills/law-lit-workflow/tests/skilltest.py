# -*- coding: utf-8 -*-
"""law-lit-workflow 技能自检（自包含增强版：覆盖正向端到端冒烟 ＋ 逆向门控拦截测试）。

运行::

    python <本技能目录>/tests/skilltest.py

通过标准：FAIL 数为 0。本脚本完全离线，全部使用 tests/assets/ 下自带夹具。
"""
from __future__ import annotations

import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

SKILL = pathlib.Path(__file__).resolve().parent.parent
SCR = SKILL / "scripts"
REF = SKILL / "references"
SKILL_ASSETS = SKILL / "assets"
ASSETS = SKILL / "tests" / "assets"
SAMPLE_PDF = ASSETS / "sample.pdf"
SAMPLE_MD = ASSETS / "sample.md"
CARDS = ASSETS / "cards"

results: list[tuple[str, bool | None, str]] = []


def check(name: str, cond: bool | None, detail: str = "") -> None:
    if cond is None:
        results.append((name, None, detail))
        print(f"[SKIP ] {name}  -> {detail}")
        return
    results.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  -> {detail}" if detail else ""))


def run(cmd: list[str], timeout: int = 300) -> tuple[int, str]:
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
        )
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


def py_with(module_expr: str) -> str | None:
    cands = [sys.executable, "python", "py"] if sys.executable else ["python", "py"]
    seen = set()
    for cand in cands:
        if not cand or cand in seen:
            continue
        seen.add(cand)
        try:
            r = subprocess.run([cand, "-c", f"import {module_expr}"], capture_output=True)
            if r.returncode == 0:
                return cand
        except Exception:  # noqa: BLE001
            continue
    return None


print("=" * 72)
print("一、安装完整性与渐进式披露规范")
print("=" * 72)

sk_path = SKILL / "SKILL.md"
t = sk_path.read_text(encoding="utf-8")
sk_kb = len(t.encode("utf-8")) / 1024.0

check(
    "frontmatter（name/description 含触发与负向边界）",
    (t.splitlines()[0] == "---")
    and bool(re.search(r"(?m)^name:\s*law-lit-workflow\s*$", t))
    and ("Use when" in t)
    and ("Do NOT use for" in t),
)
check("五个门控齐备", all(f"门控 {i}" in t for i in (1, 2, 3, 4, 5)))
check(
    "P0–P9.5 全部核心阶段标题齐备（含 P0 与 P2）",
    all(
        k in t
        for k in (
            "## P0", "## P1", "## P2", "## P3", "## P3.5",
            "## P4", "## P5", "## P6", "## P7", "## P8",
            "## P9", "## P9.4", "## P9.5", "## 冲突裁决", "## 技能自检",
        )
    ),
)
check("SKILL.md 渐进式披露体积合规（< 30 KB）", sk_kb < 30.0, f"{sk_kb:.1f} KB")

need_refs = [
    "topic-redteam-guide.md",
    "journal-whitelist.json",
    "foreign-journal-whitelist.json",
    "cnki-and-pdf-guide.md",
    "comparative-sources-guide.md",
    "zhongguofaxue-citation-guide.md",
    "polish-and-fidelity-guide.md",
    "word-and-rendering-guide.md",
    "conflict-resolutions.md",
]
missing_refs = [r for r in need_refs if not (REF / r).is_file()]
check("9 份按需参考文件（references/）齐备", not missing_refs, f"缺 {missing_refs or '无'}")

need_templates = [
    "topic-redteam-template.md",
    "reading-card-template.md",
    "evidence-map-template.md",
    "handover-template.md",
]
missing_tpls = [r for r in need_templates if not (SKILL_ASSETS / r).is_file()]
check("4 份可复制模板（assets/）齐备", not missing_tpls, f"缺 {missing_tpls or '无'}")
check("样例夹具齐备", SAMPLE_PDF.exists() and SAMPLE_MD.exists() and CARDS.is_dir())

need_scripts = [
    "setup_env", "setup_cnki_mcp", "topic_redteam", "journal_filter", "foreign_fetch", "ledger",
    "cnki_preflight",
    "mdconvert", "pdfpages", "papercheck", "citecheck", "fidelitycheck", "gatecheck",
    "docxcheck", "md2docx", "fixquotes", "stripbold", "carddigest",
]
found_scripts = {p.stem for p in SCR.glob("*.py") if not p.name.startswith("_")}
check(
    "18 个核心脚本与内部共享模块 _md_utils 随包分发",
    set(need_scripts) <= found_scripts and (SCR / "_md_utils.py").is_file(),
    f"缺 {sorted(set(need_scripts) - found_scripts) or '无'}",
)

hardcoded_hits = [
    str(p.relative_to(SKILL))
    for p in SCR.rglob("*.py")
    if re.search(r"(?<![A-Za-z0-9_])[A-Za-z]:[/\\]", p.read_text(encoding="utf-8"))
]
check("全部脚本（含子目录）无写死盘符绝对路径（同时查正反斜杠）", not hardcoded_hits, f"命中: {hardcoded_hits or '无'}")

print()
print("=" * 72)
print("二、运行时探测")
print("=" * 72)

PY_MAIN = py_with("pypdf, docx")
PY_MD = py_with("markitdown")
check("找到能跑 pypdf＋python-docx 的解释器", PY_MAIN is not None, str(PY_MAIN))
check("找到能 import markitdown 的解释器", PY_MD is not None, str(PY_MD))

if PY_MAIN is None or PY_MD is None:
    print("\n缺少必要 Python 依赖（要求 Python >= 3.10），跳过冒烟测试。请执行：")
    print('  python -m pip install "pypdf>=4.0" "python-docx>=1.1" "lxml>=4.9" "markitdown[pdf]>=0.1.0"')
    sys.exit(1)

tmp = pathlib.Path(tempfile.mkdtemp(prefix="lawskill_selftest_"))

try:
    print()
    print("=" * 72)
    print("三、正向端到端冒烟测试")
    print("=" * 72)

    # 1) P1 白名单精确过滤（确保《法学》命中，而《时代法学》绝不因包含“法学”误命中）
    rc, o = run([
        PY_MAIN, str(SCR / "journal_filter.py"),
        "--check", "法学", "时代法学", "法律科学(西北政法大学学报)", "政法论丛"
    ])
    lines_jf = o.strip().splitlines()
    check(
        "P1 journal_filter 精确匹配与防误中",
        rc == 0
        and any("法学 ->" in ln and "CLSCI / CSSCI / 北大核心" in ln for ln in lines_jf)
        and any("时代法学 ->" in ln and "非白名单" in ln for ln in lines_jf)
        and any("法律科学(西北政法大学学报)" in ln and "「法律科学」" in ln for ln in lines_jf)
        and any("政法论丛 ->" in ln and "CLSCI / CSSCI" in ln for ln in lines_jf),
    )

    # 2) P3.5 页码锚点
    out_paged = tmp / "sample_paged.md"
    rc, o = run([PY_MAIN, str(SCR / "pdfpages.py"), str(out_paged), str(SAMPLE_PDF), "--start", "1", "--expect", "2"])
    paged = out_paged.read_text(encoding="utf-8") if out_paged.exists() else ""
    m1 = re.search(r"印刷页 1 =+ -->(.{0,80})", paged, re.S)
    m2 = re.search(r"印刷页 2 =+ -->(.{0,80})", paged, re.S)
    check("P3.5 pdfpages 物理页→印刷页映射", rc == 0 and "印刷页 1" in paged and "印刷页 2" in paged)
    check(
        "P3.5 各页内容落位正确",
        bool(m1 and "第一页" in m1.group(1)) and bool(m2 and "第二页" in m2.group(1)),
    )

    # 3) P3 转 MD
    odir = tmp / "conv"
    rc, o = run([PY_MD, str(SCR / "mdconvert.py"), str(SAMPLE_PDF), "-o", str(odir)])
    got = list(odir.glob("*.md")) if odir.exists() else []
    check("P3 mdconvert 转 MD", rc == 0 and len(got) == 1, got[0].name if got else o[-120:])

    # 4) P9.4 stripbold（同时验证冒号在 ** 内部的 **摘要：** 兼容规范化）
    draft = tmp / "bold_test.md"
    raw_sample = SAMPLE_MD.read_text(encoding="utf-8").replace("**摘要**：", "**摘要：**")
    raw_sample = raw_sample.replace("自动化辅助写作", "**违规正文加粗**自动化辅助写作")
    draft.write_text(raw_sample, encoding="utf-8")
    rc, o = run([PY_MAIN, str(SCR / "stripbold.py"), str(draft)])
    after = draft.read_text(encoding="utf-8")
    check(
        "P9.4 stripbold 清除正文加粗并规范化「**摘要**：」标签",
        rc == 0 and after.count("**") == 4 and "**摘要**：" in after and "**关键词**：" in after,
        f"残留 ** 数={after.count('**')}",
    )

    # 5) P9 md2docx（含四级标题 ####、块引用 >、三线表与真页下注）
    docx_out = tmp / "out.docx"
    rc, o = run([PY_MAIN, str(SCR / "md2docx.py"), str(SAMPLE_MD), str(docx_out)])
    check("P9 md2docx 生成原生页下注与三线表 .docx", rc == 0 and docx_out.exists())

    # 6) P9.5 papercheck
    rc, o = run([PY_MAIN, str(SCR / "papercheck.py"), str(SAMPLE_MD)])
    check("P9.5 papercheck 正向全项通过", rc == 0 and "全部合规" in o)

    # 7) P9.5 citecheck（含 --style 参数兼容性）
    style_file = tmp / "style.md"
    style_file.write_text("投稿不采用略写；同一文献重复引用原则上不超过 3 次。\n", encoding="utf-8")
    rc, o = run([PY_MAIN, str(SCR / "citecheck.py"), str(SAMPLE_MD), "--style", str(style_file)])
    check("P9.5 citecheck（含 --style 参数）正向全项通过", rc == 0 and "全部通过" in o)

    # 8) P9.5 docxcheck
    rc, o = run([PY_MAIN, str(SCR / "docxcheck.py"), str(docx_out)])
    check("P9.5 docxcheck 四要件＋零违规加粗＋纯黑标题通过", rc == 0 and "四要件齐备" in o)

    # 9) fixquotes & carddigest
    rc_fq, _ = run([PY_MAIN, str(SCR / "fixquotes.py"), str(SAMPLE_MD), "--check"])
    rc_cd, o_cd = run([PY_MAIN, str(SCR / "carddigest.py"), str(CARDS), "-o", str(tmp / "dig.md"), "--sections", "0,3,5,6"])
    check("fixquotes --check 与 carddigest 可正常执行", rc_fq == 0 and rc_cd == 0)

    print()
    print("=" * 72)
    print("四、逆向门控拦截测试（违规输入必须返回非零退出码）")
    print("=" * 72)

    # 10) pdfpages 页数失配必须拦截
    rc_mis, _ = run([PY_MAIN, str(SCR / "pdfpages.py"), str(tmp / "mis.md"), str(SAMPLE_PDF), "--expect", "99"])
    check("逆向：pdfpages 页数不符时返回非零退出码", rc_mis != 0)

    # 11) papercheck 拦截短摘要/自我指称「本文」/空关键词
    bad_paper = tmp / "bad_paper.md"
    bad_paper.write_text(
        "# 标题\n\n**摘要：**本文只有短短几十个字且含禁用词。\n\n**关键词：**\n\n## 一、正文\n\n正文[^1]。\n\n## 二、结论\n\n- 分点结论违规\n\n## 脚注\n\n[^1]: 王利明：《民法总则研究》，中国人民大学出版社2018年版，第1页。\n",
        encoding="utf-8",
    )
    rc_bp, o_bp = run([PY_MAIN, str(SCR / "papercheck.py"), str(bad_paper)])
    check(
        "逆向：papercheck 拦截摘要禁语/字数不符/空关键词/结论分点",
        rc_bp != 0 and "零自我指称" in o_bp and "分点罗列" in o_bp and "关键词" in o_bp,
    )

    # 12) citecheck 拦截略写、外籍作者漏国籍（卡尔·拉伦茨）、非直引漏参见
    bad_cite = tmp / "bad_cite.md"
    bad_cite.write_text(
        "# 标题\n\n前句有引语“直引”[^1]，后句无引号概括引用却未加参见[^2]，外籍学者漏国籍[^3]。\n\n## 脚注\n\n"
        "[^1]: 同前注，第1—5页。\n"
        "[^2]: 王利明：《民法总则研究》，中国人民大学出版社2018年版，第10页。\n"
        "[^3]: 参见卡尔·拉伦茨：《法学方法论》，商务印书馆2003年版，第50页。\n",
        encoding="utf-8",
    )
    rc_bc, o_bc = run([PY_MAIN, str(SCR / "citecheck.py"), str(bad_cite)])
    check(
        "逆向：citecheck 拦截略写/破折号页码/相邻引号后漏参见/中圆点外籍作者漏国籍",
        rc_bc != 0 and "A 存在略写" in o_bc and "C 概括引用未加「参见」：[2]" in o_bc and "G 疑似外籍作者未标国籍：[3]" in o_bc,
    )

    # 13) docxcheck 拦截正文违规加粗
    bold_md = tmp / "illegal_bold.md"
    bold_md.write_text(
        SAMPLE_MD.read_text(encoding="utf-8").replace("自动化辅助写作", "**正文违规加粗词**自动化辅助写作"),
        encoding="utf-8",
    )
    bold_docx = tmp / "illegal_bold.docx"
    run([PY_MAIN, str(SCR / "md2docx.py"), str(bold_md), str(bold_docx)])
    rc_bd, o_bd = run([PY_MAIN, str(SCR / "docxcheck.py"), str(bold_docx)])
    check("逆向：docxcheck 拦截正文违规加粗", rc_bd != 0 and "正文违规加粗" in o_bd)

    # 14) 逆向：漏摘要的稿子必须失败
    no_abs_lines = [ln for ln in SAMPLE_MD.read_text(encoding="utf-8").splitlines() if not ln.startswith("**摘要**")]
    no_abs_md = tmp / "no_abstract.md"
    no_abs_md.write_text("\n".join(no_abs_lines), encoding="utf-8")
    rc_na, o_na = run([PY_MAIN, str(SCR / "papercheck.py"), str(no_abs_md)])
    check("逆向：papercheck 拦截漏摘要文稿", rc_na != 0 and "未检测到「**摘要**：」" in o_na)

    # 15) 回归：同作者同刊不同篇不被误合并为超限
    same_auth_md = tmp / "same_author_diff_articles.md"
    same_auth_md.write_text(
        "# 标题\n\n"
        "观点一[^1]，观点二[^2]，观点三[^3]，观点四[^4]。\n\n"
        "## 脚注\n\n"
        "[^1]: 参见张明楷：《法益初论》，载《中国法学》2022年第1期，第10页。\n"
        "[^2]: 参见张明楷：《法益初论》，载《中国法学》2022年第1期，第25页。\n"
        "[^3]: 参见张明楷：《责任主义与刑法解释》，载《中国法学》2024年第2期，第30页。\n"
        "[^4]: 参见张明楷：《责任主义与刑法解释》，载《中国法学》2024年第2期，第45页。\n",
        encoding="utf-8",
    )
    rc_sa, o_sa = run([PY_MAIN, str(SCR / "citecheck.py"), str(same_auth_md)])
    check(
        "回归：citecheck 同作者同刊不同篇不被误合并超限",
        rc_sa == 0 and "← 超限" not in o_sa and "全部通过" in o_sa,
    )

    # 16) 逆向：脚注 ID 不对应（数量相同但集合不匹配）必须失败
    import zipfile

    mismatch_docx = tmp / "id_mismatch.docx"
    with zipfile.ZipFile(docx_out, "r") as zin, zipfile.ZipFile(mismatch_docx, "w", zipfile.ZIP_DEFLATED) as zout:
        for name in zin.namelist():
            data = zin.read(name)
            if name == "word/footnotes.xml":
                ft_str = data.decode("utf-8").replace('<w:footnote w:id="2">', '<w:footnote w:id="99">', 1)
                data = ft_str.encode("utf-8")
            zout.writestr(name, data)
    rc_mm, o_mm = run([PY_MAIN, str(SCR / "docxcheck.py"), str(mismatch_docx)])
    check("逆向：docxcheck 拦截脚注定义与引用 ID 集合不对应", rc_mm != 0 and "ID 集合不一致" in o_mm)

    # 17) 逆向：0 脚注文档（含仅有分离符的 footnotes.xml）不许假通过
    zero_fn_docx = tmp / "zero_fn.docx"
    with zipfile.ZipFile(docx_out, "r") as zin, zipfile.ZipFile(zero_fn_docx, "w", zipfile.ZIP_DEFLATED) as zout:
        for name in zin.namelist():
            data = zin.read(name)
            if name == "word/document.xml":
                d_str = re.sub(r'<w:footnoteReference w:id="\d+"\s*/>', "", data.decode("utf-8"))
                data = d_str.encode("utf-8")
            elif name == "word/footnotes.xml":
                f_str = re.sub(r'<w:footnote w:id="[1-9]\d*">.*?</w:footnote>', "", data.decode("utf-8"), flags=re.S)
                data = f_str.encode("utf-8")
            zout.writestr(name, data)
    rc_zf, o_zf = run([PY_MAIN, str(SCR / "docxcheck.py"), str(zero_fn_docx)])
    check("逆向：docxcheck 拦截 0 脚注文档防假通过", rc_zf != 0 and "本文档无脚注" in o_zf)

    # 18) 安全回归：cnki_downloader 官方域名白名单校验（不依赖 playwright 安装）
    dl_check_code = (
        f"import ast, pathlib, re; from urllib.parse import urlparse; "
        f"src = pathlib.Path(r'{SCR / 'cnki_downloader' / 'download.py'}').read_text(encoding='utf-8'); "
        f"ns = {{'re': re, 'urlparse': urlparse}}; "
        f"tree = ast.parse(src); "
        f"keep = [n for n in tree.body if isinstance(n, (ast.Assign, ast.FunctionDef)) and ("
        f"  (isinstance(n, ast.FunctionDef) and n.name == 'is_valid_cnki_url') or "
        f"  (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ('ABSTRACT_RE', 'CNKI_ALLOWED_DOMAINS') for t in n.targets))"
        f")]; "
        f"exec(compile(ast.Module(body=keep, type_ignores=[]), 'dl', 'exec'), ns); "
        f"f = ns['is_valid_cnki_url']; "
        f"assert f('https://kns.cnki.net/kcms2/article/abstract?v=abc123'); "
        f"assert f('https://chn.oversea.cnki.net/kcms2/article/abstract?v=abc123'); "
        f"assert not f('https://evil.example.com/kcms2/article/abstract?v=abc123'); "
        f"assert not f('https://kns.cnki.net.evil.com/kcms2/article/abstract?v=abc123'); "
        f"print('OK')"
    )
    rc_dl, o_dl = run([PY_MAIN, "-c", dl_check_code])
    check("安全：cnki_downloader 仅放行知网官方域名（拦截伪造域名）", rc_dl == 0 and "OK" in o_dl)

    # 19) 回退策略：不锁死 Playwright 内置浏览器，遇缺失/风控正确编排桌面浏览器回退链
    plan_check_code = (
        f"import sys; sys.path.insert(0, r'{SCR / 'cnki_downloader'}'); "
        f"import download as dl; from pathlib import Path; "
        f"fake_desk = {{'msedge': Path('msedge.exe'), 'chrome': Path('chrome.exe')}}; "
        f"p1 = dl.build_browser_plan('auto', desktop_browsers=fake_desk, has_playwright_chromium=False); "
        f"assert [x['value'] for x in p1] == ['msedge', 'chrome'], p1; "
        f"p2 = dl.build_browser_plan('auto', desktop_browsers=fake_desk, has_playwright_chromium=True); "
        f"assert [x['kind'] for x in p2] == ['playwright', 'channel', 'channel'], p2; "
        f"p3 = dl.build_browser_plan('msedge', desktop_browsers=fake_desk, has_playwright_chromium=True); "
        f"assert p3[0]['value'] == 'msedge' and len(p3) == 3, p3; "
        f"p4 = dl.build_browser_plan('system', desktop_browsers=fake_desk, has_playwright_chromium=True); "
        f"assert p4[0]['kind'] == 'system', p4; "
        f"print('OK')"
    )
    rc_pl, o_pl = run([PY_MAIN, "-c", plan_check_code])
    check("回退：cnki_downloader 多桌面浏览器回退链编排正确", rc_pl == 0 and "OK" in o_pl)

    # 20) 一键环境医生 setup_env.py 只读体检
    rc_env, o_env = run([PY_MAIN, str(SCR / "setup_env.py")])
    check("环境医生：setup_env.py 只读体检正常运行", rc_env == 0 and "核心写作环境" in o_env)

    # 21) P0 法学红队：生成骨架 + 合规填写后正向通过
    rt_ok = tmp / "redteam_ok.md"
    rc_init, _ = run([PY_MAIN, str(SCR / "topic_redteam.py"), "--init", str(rt_ok), "--title", "测试法学选题", "--type", "规范论文"])
    rt_ok.write_text(
        "# P0 法学选题红队纠错批判记录表\n\n"
        "- **拟定题目**：法官绩效考核的规范边界\n"
        "- **论文类型**：规范论文\n"
        "- **生成日期**：2026-12-21\n\n"
        "## 一、红队攻击清单\n\n"
        "| 编号 | 攻击维度（R1-R6） | 严重度 | 红队尖锐质疑 | 应对方案 | 处置状态 |\n"
        "|---|---|---|---|---|---|\n"
        "| RT-1 | R1 法条时效与过渡条款 | 致命 | 所批评的2011版31项指标体系已由2023—2026年多轮修订精简至11项，原立论靶点过时 | 改以2026年最新11项指标下“文本限缩与实践扩张”悖论为切口 | 已修改选题 |\n"
        "| RT-2 | R2 法源位阶与效力错认 | 重大 | 是否混淆指导性案例“裁判理由参照”与司法解释普遍适用效力 | 正文严格区分六类法律来源，明确参照与依据界限 | 已纳入大纲回应 |\n"
        "| RT-3 | R4 最强反对说与相反判例 | 重大 | 实务界主张通过指标体系“管住案、管住人”，单纯批判易被定性为反管理 | 第二章专节辨析界定边界并非反管理，回应高院实务立场 | 已实质反驳 |\n\n"
        "## 二、研究者终裁\n\n"
        "- **研究者终裁结论**：同意进入P1\n"
        "- **终裁意见与微调说明**：已按RT-1更新切入点\n"
        "- **确认签名 / 日期**：研究者本人 2026-12-21\n",
        encoding="utf-8",
    )
    rc_rt_ok, o_rt_ok = run([PY_MAIN, str(SCR / "topic_redteam.py"), "--check", str(rt_ok)])
    check("P0 topic_redteam 模板初始化与合规终裁正向通过", rc_init == 0 and rc_rt_ok == 0 and "门控通过" in o_rt_ok)

    # 22) 逆向：红队拦截未处置致命项与 AI 代签终裁
    rt_bad = tmp / "redteam_bad.md"
    rt_bad.write_text(
        rt_ok.read_text(encoding="utf-8")
        .replace("已修改选题", "待处置")
        .replace("同意进入P1", "AI自动通过"),
        encoding="utf-8",
    )
    rc_rt_bad, o_rt_bad = run([PY_MAIN, str(SCR / "topic_redteam.py"), "--check", str(rt_bad)])
    check("逆向：topic_redteam 拦截未处置致命项与 AI 代签终裁", rc_rt_bad != 0 and "致命" in o_rt_bad and "不得由 AI" in o_rt_bad)

    # 23) 逆向：实证论文缺少 R6 数据偏差核查必须拦截
    rt_emp = tmp / "redteam_emp.md"
    rt_emp.write_text(rt_ok.read_text(encoding="utf-8").replace("规范论文", "实证论文"), encoding="utf-8")
    rc_rt_emp, o_rt_emp = run([PY_MAIN, str(SCR / "topic_redteam.py"), "--check", str(rt_emp)])
    check("逆向：topic_redteam 拦截实证论文缺失 R6 选择偏差核查", rc_rt_emp != 0 and "R6" in o_rt_emp)

    # 24) 免 MCP 小白导入：journal_filter 解析知网网页导出的 RefWorks TXT 与 CSV 并排除硕博论文
    rw_txt = tmp / "cnki_refworks.txt"
    rw_txt.write_text(
        "RT Journal Article\n"
        "T1 法官绩效考核制度的非司法化困境及其调试\n"
        "A1 杨铜铜;\n"
        "JF 法制与社会发展\n"
        "YR 2022\n\n"
        "RT Dissertation\n"
        "T1 某县法院员额法官绩效考核研究\n"
        "A1 张三;\n"
        "JF 某财经大学\n"
        "YR 2024\n",
        encoding="utf-8",
    )
    rw_out = tmp / "rw_kept.json"
    rc_rw, o_rw = run([PY_MAIN, str(SCR / "journal_filter.py"), "--input", str(rw_txt), "--output", str(rw_out)])
    csv_in = tmp / "cnki_export.csv"
    csv_in.write_text(
        "题名,作者,来源,发表时间,文献类型\n"
        "审判管理的运行体系和制度逻辑,樊传明,法学研究,2024-09-23,期刊\n"
        "普通非核心文章,李四,时代法学,2024-05-01,期刊\n",
        encoding="utf-8",
    )
    csv_out = tmp / "csv_kept.json"
    rc_csv, o_csv = run([PY_MAIN, str(SCR / "journal_filter.py"), "--input", str(csv_in), "--output", str(csv_out)])
    check(
        "免 MCP 兼容：journal_filter 原生解析知网网页 RefWorks TXT 与 CSV",
        rc_rw == 0 and rc_csv == 0
        and "入选候选 1 条，排除 1 条" in o_rw
        and "入选候选 1 条，排除 1 条" in o_csv,
    )

    # 25) 知网 MCP 一键安装器只读体检与标准 JSON 输出
    rc_scm_chk, o_scm_chk = run([PY_MAIN, str(SCR / "setup_cnki_mcp.py"), "--check"])
    rc_scm_cfg, o_scm_cfg = run([PY_MAIN, str(SCR / "setup_cnki_mcp.py"), "--print-config"])
    check(
        "知网 MCP：setup_cnki_mcp.py 只读体检与标准配置生成正常",
        rc_scm_chk == 0 and rc_scm_cfg == 0 and '"cnki-mcp"' in o_scm_cfg and '"cnki-dl"' in o_scm_cfg,
    )

    # 26) 自动打补丁：兼容上游 cnki-mcp 0.2.1 与 0.2.0 tool_registry.py，幂等且保留 .bak
    patch_tr_code = (
        f"import sys; from pathlib import Path; sys.path.insert(0, r'{SCR}'); "
        f"import setup_cnki_mcp as scm; "
        f"base = Path(r'{tmp}') / 'fake_cnki_tr'; base.mkdir(parents=True, exist_ok=True); "
        f"src_021 = ("
        f"'from typing import Any\\n'"
        f"'class S:\\n'"
        f"'    def login(self, profile: str | None = None) -> dict[str, Any]:\\n'"
        f"'        resolved_profile = auth.require_profile(profile)\\n'"
        f"'        if self.worker.is_running and self.worker.current_profile == resolved_profile:\\n'"
        f"'            return {{\"success\": True, \"profile\": resolved_profile}}\\n'"
        f"'        with ThreadPoolExecutor(max_workers=1) as executor:\\n'"
        f"'            state = executor.submit(auth.ensure_login, profile=resolved_profile).result()\\n'"
        f"'        self.worker.start(profile=state.profile)\\n'"
        f"'        return {{\"success\": True, \"profile\": state.profile}}\\n'"
        f"'    def logout(self):\\n'"
        f"'        return None\\n'"
        f"); "
        f"p1 = base / 'tr_021.py'; p1.write_text(src_021, encoding='utf-8'); "
        f"st1, _ = scm.patch_tool_registry(p1); "
        f"txt1 = p1.read_text(encoding='utf-8'); "
        f"assert st1 == 'patched' and p1.with_suffix('.py.bak').is_file(); "
        f"assert 'auth.ensure_login' not in txt1 and 'state.profile' not in txt1 and 'resolved_profile' in txt1; "
        f"st2, _ = scm.patch_tool_registry(p1); assert st2 == 'already_patched'; "
        f"src_020 = src_021.replace('with ThreadPoolExecutor(max_workers=1) as executor:\\n            state = executor.submit(', 'state = _AUTH_EXECUTOR.submit('); "
        f"p2 = base / 'tr_020.py'; p2.write_text(src_020, encoding='utf-8'); "
        f"st3, _ = scm.patch_tool_registry(p2); "
        f"txt2 = p2.read_text(encoding='utf-8'); "
        f"assert st3 == 'patched' and 'auth.ensure_login' not in txt2 and 'state.profile' not in txt2; "
        f"print('OK')"
    )
    rc_ptr, o_ptr = run([PY_MAIN, "-c", patch_tr_code])
    check("知网 MCP：自动打补丁兼容 0.2.0/0.2.1 登录防自锁且幂等备份", rc_ptr == 0 and "OK" in o_ptr, o_ptr[-120:] if rc_ptr != 0 else "")

    # 27) 自动打补丁：runtime.py / auth.py 注入桌面 Edge/Chrome 通道回退 + 默认档案初始化
    patch_ch_code = (
        f"import json, sys; from pathlib import Path; sys.path.insert(0, r'{SCR}'); "
        f"import setup_cnki_mcp as scm; "
        f"pkg = Path(r'{tmp}') / 'fake_pkg' / 'cnki_mcp'; "
        f"(pkg / 'server').mkdir(parents=True, exist_ok=True); (pkg / 'core').mkdir(parents=True, exist_ok=True); "
        f"(pkg / 'server' / 'tool_registry.py').write_text('from typing import Any\\nclass S:\\n    def login(self, profile: str | None = None) -> dict[str, Any]:\\n        resolved_profile = auth.require_profile(profile)\\n        return {{\"success\": True, \"profile\": resolved_profile}}\\n', encoding='utf-8'); "
        f"(pkg / 'core' / 'runtime.py').write_text('class Runtime:\\n    def start(self):\\n        return self._playwright.chromium.launch_persistent_context(user_data_dir=\"x\", headless=False)\\n', encoding='utf-8'); "
        f"(pkg / 'core' / 'auth.py').write_text('def login():\\n    return p.chromium.launch_persistent_context(user_data_dir=\"x\", headless=False)\\n', encoding='utf-8'); "
        f"res1 = scm.patch_cnki_mcp_package(pkg); "
        f"assert res1['runtime'][0] == 'patched' and res1['auth'][0] == 'patched'; "
        f"assert '_launch_cnki_context(self._playwright.chromium,' in (pkg / 'core' / 'runtime.py').read_text(encoding='utf-8'); "
        f"assert '_launch_cnki_context(p.chromium,' in (pkg / 'core' / 'auth.py').read_text(encoding='utf-8'); "
        f"res2 = scm.patch_cnki_mcp_package(pkg); "
        f"assert res2['runtime'][0] == 'already_patched' and res2['auth'][0] == 'already_patched'; "
        f"h = Path(r'{tmp}') / 'fake_cnki_home'; "
        f"pst1, _ = scm.ensure_cnki_default_profile(h); "
        f"assert pst1 == 'created' and (h / 'profiles' / 'default').is_dir(); "
        f"assert json.loads((h / 'profiles' / 'config.json').read_text(encoding='utf-8'))['default_profile'] == 'default'; "
        f"pst2, _ = scm.ensure_cnki_default_profile(h); assert pst2 == 'existing'; "
        f"print('OK')"
    )
    rc_pch, o_pch = run([PY_MAIN, "-c", patch_ch_code])
    check("知网 MCP：桌面 Edge/Chrome 通道回退补丁与默认档案初始化正常", rc_pch == 0 and "OK" in o_pch, o_pch[-120:] if rc_pch != 0 else "")

    # 28) 客户端 MCP 配置安全合并（保留其他服务、自动 .bak、默认不覆盖已有自定义项）
    merge_code = (
        f"import json, sys; from pathlib import Path; sys.path.insert(0, r'{SCR}'); "
        f"import setup_cnki_mcp as scm; "
        f"cfg = Path(r'{tmp}') / 'mcp_config.json'; "
        f"cfg.write_text(json.dumps({{'mcpServers': {{'keep-me': {{'command': 'demo'}}}}}}, ensure_ascii=False), encoding='utf-8'); "
        f"svrs = scm.build_mcp_servers_config(Path(r'{tmp}') / 'venv', Path(r'{SKILL}'), browser_channel='msedge'); "
        f"assert svrs['cnki-mcp']['env']['CNKI_BROWSER_CHANNEL'] == 'msedge'; "
        f"assert svrs['cnki-dl']['env']['CNKI_DL_BROWSER'] == 'msedge'; "
        f"st1, _ = scm.merge_mcp_config(cfg, svrs, overwrite=False); "
        f"assert st1 == 'updated' and cfg.with_suffix('.json.bak').is_file(); "
        f"data = json.loads(cfg.read_text(encoding='utf-8')); "
        f"assert set(data['mcpServers']) == {{'keep-me', 'cnki-mcp', 'cnki-dl'}}; "
        f"st2, _ = scm.merge_mcp_config(cfg, svrs, overwrite=False); assert st2 == 'skipped'; "
        f"st3, _ = scm.merge_mcp_config(cfg, svrs, overwrite=True); assert st3 == 'updated'; "
        f"print('OK')"
    )
    rc_mg, o_mg = run([PY_MAIN, "-c", merge_code])
    check("知网 MCP：客户端配置安全合并、保留原有服务与防覆盖机制正常", rc_mg == 0 and "OK" in o_mg, o_mg[-120:] if rc_mg != 0 else "")

    # 29) 漏洞回归：fixquotes --check 必须拦截成对残留的半角直引号（不再假通过）
    fq_ascii = tmp / "ascii_quotes.md"
    fq_ascii.write_text('# 标题\n\n正文误留了成对半角直引号 "司法管理" 与正常弯引号“审判独立”。\n', encoding="utf-8")
    rc_fqa_chk, o_fqa_chk = run([PY_MAIN, str(SCR / "fixquotes.py"), str(fq_ascii), "--check"])
    rc_fqa_fix, _ = run([PY_MAIN, str(SCR / "fixquotes.py"), str(fq_ascii)])
    rc_fqa_after, _ = run([PY_MAIN, str(SCR / "fixquotes.py"), str(fq_ascii), "--check"])
    check(
        "回归：fixquotes --check 拦截成对半角直引号，修复后转绿",
        rc_fqa_chk != 0 and "未转换的半角双引号" in o_fqa_chk and rc_fqa_fix == 0 and rc_fqa_after == 0,
    )

    # 30) papercheck 纯法学语言校对提示（跳过块引用/直引/脚注防误报，检出正文硬禁用词/工程黑话/英文被动且仅提示不硬拦）
    base_clean_sample = SAMPLE_MD.read_text(encoding="utf-8").replace("在法学场域的落地", "在法学场域的应用")
    pc_hint_clean = tmp / "pc_hint_clean.md"
    pc_hint_clean.write_text(
        base_clean_sample.replace(
            "## 一、",
            "> 原条文块引用含抓手、界分与需要被认识均不得误报。\n\n## 一、",
            1,
        ),
        encoding="utf-8",
    )
    rc_phc, o_phc = run([PY_MAIN, str(SCR / "papercheck.py"), str(pc_hint_clean)])
    pc_hint_hit = tmp / "pc_hint_hit.md"
    pc_hint_hit.write_text(
        base_clean_sample.replace(
            "自动化辅助写作",
            "通过制度抓手与概念界分进行讨论，这一边界需要被清醒认识，自动化辅助写作",
            1,
        ),
        encoding="utf-8",
    )
    rc_phh, o_phh = run([PY_MAIN, str(SCR / "papercheck.py"), str(pc_hint_hit)])
    check(
        "papercheck 纯法学语言提示：跳过块引用零误报、正文命中仅提示退出0",
        rc_phc == 0 and "语言校对提示（硬禁用词/工程黑话/英文被动双破折号）：无" in o_phc
        and rc_phh == 0 and "硬禁用词 1 处" in o_phh and "工程黑话 1 处" in o_phh and "英文被动/双破折号 1 处" in o_phh,
    )

    # 31) HTML 注释剥离回归：<!-- parties: 2024 甲公司 --> 不触发 citecheck 空格误报、不泄露进 Word
    cmt_md = tmp / "comment_safe.md"
    cmt_md.write_text(
        "<!-- parties: 甲公司 2024 年记录, 乙公司 -->\n\n"
        + SAMPLE_MD.read_text(encoding="utf-8").replace("自动化辅助写作", "自动化辅助写作<!-- 行内备注 2024 -->", 1),
        encoding="utf-8",
    )
    cmt_docx = tmp / "comment_safe.docx"
    rc_cc_cmt, _ = run([PY_MAIN, str(SCR / "citecheck.py"), str(cmt_md)])
    rc_md_cmt, _ = run([PY_MAIN, str(SCR / "md2docx.py"), str(cmt_md), str(cmt_docx)])
    rc_dc_cmt, _ = run([PY_MAIN, str(SCR / "docxcheck.py"), str(cmt_docx)])
    check(
        "回归：HTML 注释不触发 citecheck 误报且导出 Word 零泄露",
        rc_cc_cmt == 0 and rc_md_cmt == 0 and rc_dc_cmt == 0,
    )

    # 32-42) P9.4 / P9.5 双稿内容保真、独立语义复核绑定、四方 SHA-256 原子交付与防替换全路径测试
    import hashlib
    import json
    import os

    def _sha(p: pathlib.Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def _write_review(
        dst: pathlib.Path,
        orig_p: pathlib.Path,
        rev_p: pathlib.Path,
        *,
        verdict: str = "PASS",
        issues: list | None = None,
        scope: list[str] | None = None,
    ) -> pathlib.Path:
        payload = {
            "schema_version": 1,
            "reviewed_at": "2026-12-23T23:45:00+08:00",
            "reviewer": "selftest-semantic-reviewer",
            "original_path": str(orig_p),
            "original_sha256": _sha(orig_p),
            "revised_path": str(rev_p),
            "revised_sha256": _sha(rev_p),
            "scope_checked": scope if scope is not None else [
                "obligation_intensity",
                "applicability_conditions",
                "exceptions",
                "negation_scope",
                "subjects_and_parties",
            ],
            "verdict": verdict,
            "issues": issues or [],
            "summary": "测试语义复核记录",
        }
        dst.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return dst

    fic_orig = tmp / "fic_orig.md"
    fic_orig_text = (
        "# 违约损害赔偿范围的规范界定\n\n"
        "<!-- parties: 甲公司, 乙公司, 张某 -->\n\n"
        "**摘要**：商事合同违约损害赔偿纠纷在司法实务中频发，各级法院对可得利益计算基准、可预见性规则以及减损义务的审查尺度存在明显分歧，导致同类交易案件裁判结果差异显著。围绕违约损害赔偿范围界定难题，采用规范分析与裁判实证相结合的方法，依托《民法典》第五百八十四条确立的完全赔偿与可预见限制双重结构，结合典型商事二审判例梳理违约方赔偿义务的成立条件、因果关系限度及减损义务的阻却功能。裁判审查须严格区分一般直接损失与可得利益损失的举证门槛，将可预见性标准锚定于订立合同时违约方能够合理预见的商业风险范围，并同步核查守约方是否及时采取合理止损措施，避免赔偿数额过度扩张或不当限缩。明确违约损害赔偿计算步骤与免责例外边界，有助于统一商事裁判尺度并稳定长期交易预期。\n\n"
        "**关键词**：违约损害赔偿；可得利益；可预见性规则；减损义务\n\n"
        "## 一、违约损害赔偿的规范基准与裁判样本\n\n"
        "当前商事审判在适用赔偿规则时，缺乏清晰的规范抓手来区分一般损失与可得利益。在（2024）京01民终128号案中，法院于2024年3月15日认定《民法典》第584条确立的完全赔偿原则具有边界约束，并重申“损失赔偿额应当相当于因违约所造成的损失”[^1]。\n\n"
        "> 第五百八十四条 当事人一方不履行合同义务或者履行合同义务不符合约定，造成对方损失的，损失赔偿额应当相当于因违约所造成的损失，包括合同履行后可以获得的利益；但是，不得超过违约一方订立合同时预见到或者应当预见到的因违约可能造成的损失。\n\n"
        "| 责任类型 | 核心条文 | 举证重点 |\n"
        "|---|---|---|\n"
        "| 直接损失 | 第584条 | 实际支出凭证 |\n"
        "| 可得利益 | 第584条 | 可预见商业风险 |\n\n"
        "在具体分担上，一审法院判令甲公司赔偿10万元，乙公司赔偿20万元，且除法律另有规定外，违约方应当赔偿守约方经核实的可得利益损失[^2]。与此同时，原告张某提交的补充审计明细显示其直接成本支出为35000元。\n\n"
        "## 二、义务强度区分与当事人程序权利\n\n"
        "依诚实信用原则，违约通知阶段甲公司应当履行及时披露义务，乙公司可以申请合理宽限期。该项披露义务不构成合同解除的先决条件，相关争议应结合交易惯例审慎认定。\n\n"
        "守约方主张可得利益时，须同时满足交易链条清晰与计算方法合理两项要件，否则法院应驳回超出部分的请求。\n\n"
        "## 三、结语\n\n"
        "商事违约责任的司法认定归根结底在于实现交易安全与责任可预期之间的衡平。唯有恪守法定条文确立的因果链条与可预见限度，方能在救济守约方的同时防范惩罚性后果不当外溢。\n\n"
        "## 脚注\n\n"
        "[^1]: 《中华人民共和国民法典》第584条。\n"
        "[^2]: 参见王利明：《合同法研究（第二卷）》，中国人民大学出版社2018年版，第612页。\n"
    )
    fic_orig.write_text(fic_orig_text, encoding="utf-8")

    # 32) 路径一：正常润色 → 双稿核对 ＋ 独立语义复核绑定 → gatecheck 全新原子导出 Word ＋ 四方绑定复验通过
    fic_rev_ok = tmp / "fic_rev_ok.md"
    fic_rev_ok.write_text(
        fic_orig_text.replace(
            "当前商事审判在适用赔偿规则时，缺乏清晰的规范抓手来区分一般损失与可得利益。",
            "商事审判适用赔偿规则时，尚缺明确标准以区分直接损失与可得利益。",
        ).replace(
            "相关争议应结合交易惯例审慎认定。",
            "此类争议须结合商事交易惯例审慎查明。",
        ),
        encoding="utf-8",
    )
    rev_ok_json = _write_review(tmp / "rev_ok_semantic.json", fic_orig, fic_rev_ok)
    audit_ok = tmp / "audit_ok.md"
    docx_p1 = tmp / "path1_final.docx"
    manifest_p1 = tmp / "path1_final.docx.manifest.json"
    rc_g1, o_g1 = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_rev_ok), str(docx_p1),
        "--original", str(fic_orig),
        "--review", str(rev_ok_json),
        "--report", str(audit_ok),
        "--min-chars", "200",
    ])
    rc_vd1, o_vd1 = run([PY_MAIN, str(SCR / "gatecheck.py"), "--verify-delivery", str(manifest_p1)])
    check(
        "P9.4/P9.5 路径一：正常润色经语义复核绑定全新原子导出 Word 且四方校验通过",
        rc_g1 == 0 and rc_vd1 == 0 and docx_p1.is_file() and manifest_p1.is_file()
        and audit_ok.is_file() and "正式交付放行通过" in o_g1 and "四方 SHA-256 绑定校验通过" in o_vd1,
        o_g1[-160:] if rc_g1 != 0 else "",
    )

    # 33) 路径二：拦截「应当→可以」、金额互换、脚注挪句、同段模态互换及「除法律另有规定外→除合同另有约定外」
    fic_rev_bad = tmp / "fic_rev_bad.md"
    fic_rev_bad.write_text(
        fic_orig_text
        .replace("甲公司赔偿10万元，乙公司赔偿20万元", "甲公司赔偿20万元，乙公司赔偿10万元")
        .replace("除法律另有规定外，违约方应当赔偿守约方经核实的可得利益损失[^2]。与此同时，原告张某提交的补充审计明细显示其直接成本支出为35000元。",
                 "除合同另有约定外，违约方可以赔偿守约方经核实的可得利益损失。与此同时，原告张某提交的补充审计明细显示其直接成本支出为35000元[^2]。")
        .replace("甲公司应当履行及时披露义务，乙公司可以申请合理宽限期。",
                 "甲公司可以履行及时披露义务，乙公司应当申请合理宽限期。"),
        encoding="utf-8",
    )
    rc_f2, o_f2 = run([PY_MAIN, str(SCR / "fidelitycheck.py"), str(fic_orig), str(fic_rev_bad)])
    check(
        "P9.4 路径二：拦截「应当→可以」、金额互换、脚注挪句、模态互换与例外来源偷换",
        rc_f2 != 0
        and "AMOUNT_MISMATCH" in o_f2
        and "MODALITY_DRIFT" in o_f2
        and "FOOTNOTE_POSITION_SHIFT" in o_f2
        and "EXCEPTION_DRIFT" in o_f2,
        o_f2[-180:] if rc_f2 == 0 else "",
    )

    # 34) 路径三：混合稿件（好润色段 + 错误段 + 存疑段 + 不对齐整节）局部回退后重审绑定并由 gatecheck 交付整篇 Word
    fic_rev_mix = tmp / "fic_rev_mix.md"
    fic_rev_mix.write_text(
        fic_orig_text
        .replace(
            "当前商事审判在适用赔偿规则时，缺乏清晰的规范抓手来区分一般损失与可得利益。",
            "商事审判适用赔偿规则时，尚缺明确标准以区分直接损失与可得利益。",
        )
        .replace("甲公司赔偿10万元，乙公司赔偿20万元", "甲公司赔偿20万元，乙公司赔偿10万元")
        .replace("违约方应当赔偿守约方", "违约方可以赔偿守约方")
        .replace(
            "该项披露义务不构成合同解除的先决条件，相关争议应结合交易惯例审慎认定。\n\n守约方主张可得利益时",
            "该项披露义务不构成合同解除的先决条件，相关争议应结合交易惯例审慎认定。守约方主张可得利益时",
        )
        .replace(
            "商事违约责任的司法认定归根结底在于实现交易安全与责任可预期之间的衡平。",
            "商事违约责任的司法认定重在兼顾效率优先与灵活裁量。",
        ),
        encoding="utf-8",
    )
    fic_recovered = tmp / "fic_recovered.md"
    audit_rb = tmp / "audit_rb.md"
    docx_p3 = tmp / "path3_final.docx"
    rc_f3, o_f3 = run([
        PY_MAIN, str(SCR / "fidelitycheck.py"),
        str(fic_orig), str(fic_rev_mix),
        "--auto-rollback",
        "--rollback-blocks", "B13",
        "--out", str(fic_recovered),
        "--report", str(audit_rb),
    ])
    rec_text = fic_recovered.read_text(encoding="utf-8") if fic_recovered.is_file() else ""
    rev_p3_json = _write_review(tmp / "rev_p3_semantic.json", fic_orig, fic_recovered)
    rc_g3, o_g3 = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_recovered), str(docx_p3),
        "--original", str(fic_orig),
        "--review", str(rev_p3_json),
        "--min-chars", "200",
    ])
    rc_vd3, _ = run([PY_MAIN, str(SCR / "gatecheck.py"), "--verify-delivery", str(tmp / "path3_final.docx.manifest.json")])
    check(
        "P9.4/P9.5 路径三：局部回退后重审绑定并由 gatecheck 原子交付整篇 Word",
        rc_f3 == 0 and rc_g3 == 0 and rc_vd3 == 0
        and "尚缺明确标准以区分直接损失与可得利益" in rec_text
        and "甲公司赔偿10万元，乙公司赔偿20万元" in rec_text
        and "违约方应当赔偿守约方" in rec_text
        and "守约方主张可得利益时" in rec_text
        and "实现交易安全与责任可预期之间的衡平" in rec_text
        and audit_rb.is_file(),
        f"f3={rc_f3} g3={rc_g3} vd3={rc_vd3} {o_g3[-120:] if rc_g3 else ''}",
    )

    # 35) 高回退比例提醒：路径三回退段数超过 50% 时输出 [高回退提示]（仍退出 0）
    check(
        "P9.4 高回退提醒：回退超 50% 输出极简提示并写入校对记录",
        rc_f3 == 0 and "[高回退提示]" in o_f3 and "高回退提示" in audit_rb.read_text(encoding="utf-8"),
    )

    # 36) 逆向（新版 Markdown 配旧 Word）：docxcheck --source-md 与 gatecheck --verify-existing-docx 必须拦住
    old_docx = tmp / "old_from_orig.docx"
    run([PY_MAIN, str(SCR / "md2docx.py"), str(fic_orig), str(old_docx)])
    rc_old_w, o_old_w = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_rev_ok), str(old_docx),
        "--original", str(fic_orig),
        "--review", str(rev_ok_json),
        "--verify-existing-docx",
        "--min-chars", "200",
    ])
    check(
        "P9.5 逆向：新版 Markdown 配旧 Word 必须拦截（核对正文/表格/脚注/引用位置）",
        rc_old_w != 0 and "DOCX_BODY_MISMATCH" in o_old_w,
        o_old_w[-140:] if rc_old_w == 0 else "",
    )

    # 37) 逆向（表格单元格与脚注引用位置改动）：docxcheck --source-md 精准拦住表格不一致与脚注偏移
    fic_tbl_diff = tmp / "fic_tbl_diff.md"
    fic_tbl_diff.write_text(fic_rev_ok.read_text(encoding="utf-8").replace("实际支出凭证", "实际付款凭证"), encoding="utf-8")
    rc_td, o_td = run([PY_MAIN, str(SCR / "docxcheck.py"), str(docx_p1), "--source-md", str(fic_tbl_diff)])
    fic_fnpos_diff = tmp / "fic_fnpos_diff.md"
    fic_fnpos_diff.write_text(
        fic_rev_ok.read_text(encoding="utf-8").replace("可得利益损失[^2]。与此同时", "可得利益损失。与此同时[^2]"),
        encoding="utf-8",
    )
    rc_fp, o_fp = run([PY_MAIN, str(SCR / "docxcheck.py"), str(docx_p1), "--source-md", str(fic_fnpos_diff)])
    check(
        "P9.5 逆向：docxcheck --source-md 精准拦截表格内容偏差与脚注引用位置偏差",
        rc_td != 0 and "DOCX_TABLE_MISMATCH" in o_td and rc_fp != 0 and "DOCX_FOOTNOTE_POS_MISMATCH" in o_fp,
    )

    # 38) 逆向（没传原稿 / 原稿不可读 / 缺语义复核记录）：必须全部拦住
    rc_no_orig, o_no_orig = run([
        PY_MAIN, str(SCR / "gatecheck.py"), str(fic_rev_ok), str(tmp / "no_orig.docx"),
        "--review", str(rev_ok_json), "--min-chars", "200",
    ])
    rc_miss_orig, o_miss_orig = run([
        PY_MAIN, str(SCR / "gatecheck.py"), str(fic_rev_ok), str(tmp / "miss_orig.docx"),
        "--original", str(tmp / "nonexistent_orig.md"), "--review", str(rev_ok_json), "--min-chars", "200",
    ])
    rc_no_rev, o_no_rev = run([
        PY_MAIN, str(SCR / "gatecheck.py"), str(fic_rev_ok), str(tmp / "no_rev.docx"),
        "--original", str(fic_orig), "--min-chars", "200",
    ])
    check(
        "P9.5 逆向：没传原稿、原稿不可读或缺少语义复核记录均阻断放行",
        rc_no_orig != 0 and "必须传入 --original" in o_no_orig
        and rc_miss_orig != 0 and "原稿不存在" in o_miss_orig
        and rc_no_rev != 0 and "必须传入 --review" in o_no_rev,
    )

    # 39) 逆向（复核后又改稿）：必须拦住，且原稿与上次已合格的 Word 均原封不动
    good_docx_sha_before = _sha(docx_p1)
    orig_sha_before = _sha(fic_orig)
    fic_post_edit = tmp / "fic_post_edit.md"
    fic_post_edit.write_text(
        fic_rev_ok.read_text(encoding="utf-8").replace("尚缺明确标准", "仍缺统一标准"),
        encoding="utf-8",
    )
    rc_stale, o_stale = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_post_edit), str(docx_p1),
        "--original", str(fic_orig),
        "--review", str(rev_ok_json),
        "--min-chars", "200",
    ])
    check(
        "P9.5 逆向：复核后又改稿立即阻断，且失败不动原稿和上次合格 Word",
        rc_stale != 0 and "已过期" in o_stale
        and _sha(docx_p1) == good_docx_sha_before
        and _sha(fic_orig) == orig_sha_before,
        o_stale[-140:] if rc_stale == 0 else "",
    )

    # 40) 逆向（验完后换 Word）：--verify-delivery 必须拦截
    docx_swapped = tmp / "path1_swap_test.docx"
    manifest_swapped = tmp / "path1_swap_test.docx.manifest.json"
    rc_sw_init, _ = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_rev_ok), str(docx_swapped),
        "--original", str(fic_orig),
        "--review", str(rev_ok_json),
        "--min-chars", "200",
    ])
    shutil.copy2(old_docx, docx_swapped)
    rc_sw_chk, o_sw_chk = run([PY_MAIN, str(SCR / "gatecheck.py"), "--verify-delivery", str(manifest_swapped)])
    check(
        "P9.5 逆向：验完后替换交付 Word 必须被四方绑定校验拦截",
        rc_sw_init == 0 and rc_sw_chk != 0 and "DOCX_TAMPERED_OR_REPLACED" in o_sw_chk,
    )

    # 41) 逆向（输出指向原稿：相对路径写法 + 硬链接指向同一物理文件）：全部拒绝且原稿毫发无伤
    sub_dir = tmp / "nested"
    sub_dir.mkdir(exist_ok=True)
    rel_to_orig = sub_dir / ".." / "fic_orig.md"
    hardlink_orig = tmp / "hardlink_to_orig.md"
    os.link(fic_orig, hardlink_orig)
    rc_same_rel, o_same_rel = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_rev_ok), str(rel_to_orig),
        "--original", str(fic_orig),
        "--review", str(rev_ok_json),
        "--min-chars", "200",
    ])
    rc_same_hl_gc, o_same_hl_gc = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_rev_ok), str(hardlink_orig),
        "--original", str(fic_orig),
        "--review", str(rev_ok_json),
        "--min-chars", "200",
    ])
    rc_same_hl_fc, _ = run([
        PY_MAIN, str(SCR / "fidelitycheck.py"),
        str(fic_orig), str(fic_rev_mix),
        "--auto-rollback", "--out", str(hardlink_orig),
    ])
    rc_same_hl_md, _ = run([
        PY_MAIN, str(SCR / "md2docx.py"),
        str(fic_rev_ok), str(hardlink_orig),
        "--original", str(fic_orig),
    ])
    check(
        "P9.4/P9.5 安全：输出通过相对路径或硬链接指向原稿一律拒绝且原稿零改动",
        rc_same_rel != 0 and "同一物理文件" in o_same_rel
        and rc_same_hl_gc != 0 and "同一物理文件" in o_same_hl_gc
        and rc_same_hl_fc != 0 and rc_same_hl_md != 0
        and _sha(fic_orig) == orig_sha_before,
    )

    # 42) 逆向（单项 Markdown 缺陷如残留半角引号）：gatecheck 阻断导出且不动上次合格 Word
    fic_bad_q = tmp / "fic_bad_quote.md"
    fic_bad_q.write_text(
        fic_rev_ok.read_text(encoding="utf-8").replace("尚缺明确标准", '尚缺"明确标准"'),
        encoding="utf-8",
    )
    rev_badq_json = _write_review(tmp / "rev_badq.json", fic_orig, fic_bad_q)
    rc_gc_fail, o_gc_fail = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_bad_q), str(docx_p1),
        "--original", str(fic_orig),
        "--review", str(rev_badq_json),
        "--min-chars", "200",
    ])
    check(
        "P9.5 逆向：单项缺陷（残留半角引号）阻断原子导出且不动上次合格 Word",
        rc_gc_fail != 0 and "[FAIL] 5. 中文引号核查" in o_gc_fail and _sha(docx_p1) == good_docx_sha_before,
    )

    # ==================================================================================
    # 五、域外法源与《中国法学》五语种引注体例（v3.1 新增）
    # ==================================================================================
    print()
    print("=" * 72)
    print("五、域外法域隔离、五语种引注与证据定位")
    print("=" * 72)

    # 43) 台湾刊名归一化 + 国立字样提示
    rc_tw, o_tw = run([
        PY_MAIN, str(SCR / "journal_filter.py"),
        "--region", "TW", "--check", "台大法学论丛", "國立臺灣大學法學論叢", "政大法学评论",
    ])
    check(
        "P1 法域隔离：台湾刊名归一化为《中国法学》体例并提示去除国立字样",
        rc_tw == 0
        and "台大法学论丛 -> 规范名:「台大法学论丛」" in o_tw
        and "需去除“国立/國立/中央”字样" in o_tw
        and "政大法学评论 -> 规范名:「政大法学评论」" in o_tw,
    )

    # 44) 短缩写仅在本法域精确命中，子串绝不误中
    rc_de, o_de = run([PY_MAIN, str(SCR / "journal_filter.py"), "--region", "DE", "--check", "JZ", "AG"])
    rc_us, o_us = run([PY_MAIN, str(SCR / "journal_filter.py"), "--region", "US", "--check", "Harvard", "HLR"])
    check(
        "P1 法域隔离：短缩写 JZ/AG/HLR 精确命中，Harvard 等子串不误中",
        rc_de == 0 and "JuristenZeitung" in o_de and "Die Aktiengesellschaft" in o_de
        and rc_us == 0 and "HLR -> 规范名:「Harvard Law Review」" in o_us and "Harvard -> ✗ 未命中" in o_us,
    )

    # 45) 日本『法學』与大陆《法学》绝不混同
    rc_all, o_all = run([PY_MAIN, str(SCR / "journal_filter.py"), "--region", "ALL", "--check", "法学", "法學"])
    check(
        "P1 跨法域隔离：日本『法學』不得与大陆《法学》混同",
        rc_all == 0 and "法学 -> 规范名:「法学」 | 法域: CN" in o_all and "法學 -> 规范名:「法學」 | 法域: JP" in o_all,
    )

    # 46) 配比体检：分区计数、去重、剔除法条，且明确非放行条件
    mix_csv = tmp / "mix_region.csv"
    mix_csv.write_text(
        "题名,作者,来源,发表时间,文献类型\n"
        "大陆论文甲,张三,法学研究,2024,期刊\n"
        "大陆论文乙,李四,中国法学,2023,期刊\n"
        "大陆论文甲重复载体,张三,法学研究,2024,期刊\n"
        "德国论文,Benjamin Vogel,Zeitschrift für die gesamte Strafrechtswissenschaft,2017,期刊\n"
        "日本论文,於保不二雄,ジュリスト,2018,期刊\n"
        "美国论文,Stephen J. Choi,Harvard Law Review,2003,期刊\n"
        "台湾论文,林道一,台大法学论丛,2025,期刊\n"
        "某法律条文,,中华人民共和国刑法,2020,法律\n",
        encoding="utf-8",
    )
    rc_bud, o_bud = run([PY_MAIN, str(SCR / "journal_filter.py"), "--region", "ALL", "--input", str(mix_csv), "--budget-check"])
    check(
        "P1 配比体检：分区计数＋去重＋剔除法条，并声明非放行条件",
        rc_bud == 0 and "去重后学术文献总数：7 篇" in o_bud and "台湾单列" in o_bud
        and "不作为放行条件" in o_bud and "目录自检" in o_bud,
    )

    # 47) 域外抓取：未知域名必须拦截，且日志不写代理地址
    rc_ff, o_ff = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "fetch",
        "--region", "JP", "--url", "https://evil.example.com/a.pdf",
        "--out-dir", str(tmp / "ff_out"), "--no-save",
    ])
    check(
        "P2 域外抓取：未知域名拦截且仅记“是否走代理”",
        rc_ff != 0 and "DOMAIN_NOT_ALLOWED" in o_ff and '"via_proxy"' in o_ff,
    )

    # 48/49) 域外导入：HTML 假 PDF 拦为待核、合法小 PDF 不因体积拒收；重复导入不重复编号
    ff_in = tmp / "ff_in"
    ff_in.mkdir()
    (ff_in / "fake.pdf").write_bytes(b"<html><body>not a pdf</body></html>")
    shutil.copy(SAMPLE_PDF, ff_in / "real_sample.pdf")
    ff_ledger = tmp / "ff_plan" / "sources.md"
    rc_imp1, o_imp1 = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "import",
        "--region", "TW", "--import-dir", str(ff_in), "--ledger", str(ff_ledger),
    ])
    check(
        "P2 域外导入：HTML 假 PDF 判待核，合法小 PDF 不因体积被拒",
        rc_imp1 == 0 and "NOT_PDF" in o_imp1 and "偏小但不据此拒收" in o_imp1 and "原刊/仓储PDF已取" in o_imp1,
    )
    rc_imp2, o_imp2 = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "import",
        "--region", "TW", "--import-dir", str(ff_in), "--ledger", str(ff_ledger),
    ])
    check(
        "P2 域外导入：同一材料重复导入按 SHA-256 去重、不重复编号",
        rc_imp2 == 0 and "DUPLICATE" in o_imp2 and "TW-D03" not in o_imp2,
    )

    # 50) 五语种引注正向
    five_md = tmp / "five_lang.md"
    five_md.write_text(
        "# 五语种引注测试\n\n"
        "论点一[^1]，论点二[^2]，论点三[^3]，论点四[^4]，论点五[^5]，论点六[^6]。\n\n"
        "## 脚注\n\n"
        "[^1]: 参见林道一：《人工智慧与侵权责任》，载《台大法学论丛》第54卷第2期（2025年），第33-58页。\n"
        "[^2]: *See* Stephen J. Choi & Adam C. Pritchard, *Behavioral Economics and the SEC*, Stanford Law Review, Vol.56:1, p.1-73 (2003).\n"
        "[^3]: vgl. Benjamin Vogel, Rechtsgüterschutz und Normgeltung, ZStW 129 (2017), S. 630.\n"
        "[^4]: 於保不二雄「付加物及び従物と抵当権」民商法雑誌29巻5号（1954年）1頁以下参照。\n"
        "[^5]: Voir Jean Rivero, *Les droits de l homme*, Revue du droit public, n° 3 (1998), p. 45.\n"
        "[^6]: 参见张明楷：《刑法学》，法律出版社2021年版，第10页；*See* Stephen J. Choi, *Behavioral Economics*, Stanford Law Review, Vol.56:1, p.1 (2003).\n",
        encoding="utf-8",
    )
    rc_five, o_five = run([PY_MAIN, str(SCR / "citecheck.py"), str(five_md)])
    check("P8 五语种引注（中英德日法＋混排）正向全通过", rc_five == 0 and "全部通过" in o_five, o_five[-140:] if rc_five != 0 else "")

    # 51) 台湾：卷期＋公元年不误判集刊；「國立」硬拦
    tw_ok = tmp / "tw_ok.md"
    tw_ok.write_text(
        "# 标题\n\n论点[^1]。\n\n## 脚注\n\n"
        "[^1]: 参见林道一：《人工智慧与侵权责任》，载《台大法学论丛》第47卷第4期（2018年），第33-58页。\n",
        encoding="utf-8",
    )
    rc_twok, o_twok = run([PY_MAIN, str(SCR / "citecheck.py"), str(tw_ok)])
    tw_bad = tmp / "tw_bad.md"
    tw_bad.write_text(
        "# 标题\n\n论点[^1]。\n\n## 脚注\n\n"
        "[^1]: 参见國立臺灣大學法學論叢編輯委員會：《編輯說明》，載《國立臺灣大學法學論叢》第47卷第4期（2018年），第1-5页。\n",
        encoding="utf-8",
    )
    rc_twbad, o_twbad = run([PY_MAIN, str(SCR / "citecheck.py"), str(tw_bad)])
    check(
        "P8 台湾引注：卷期＋公元年不误判集刊，「國立」字样硬拦",
        rc_twok == 0 and "全部通过" in o_twok
        and rc_twbad != 0 and "J 台湾文献出现禁用字样" in o_twbad,
    )

    # 52) 英文特规与混排句末标点
    en_bad = tmp / "en_bad.md"
    en_bad.write_text(
        "# 标题\n\n论点一[^1]，论点二[^2]。\n\n## 脚注\n\n"
        '[^1]: See "The Right to Privacy", Harvard Law Review, Vol.4:1, pp.193-220 (1890).\n'
        "[^2]: 参见张明楷：《刑法学》，法律出版社2021年版，第10页；*See* Stephen J. Choi, *Behavioral Economics*, Stanford Law Review, Vol.56:1, p.1 (2003)。\n",
        encoding="utf-8",
    )
    rc_en, o_en = run([PY_MAIN, str(SCR / "citecheck.py"), str(en_bad)])
    check(
        "P8 英文特规：拦截 pp. 与「加引号未斜体」，混排句末标点随末条语种",
        rc_en != 0 and "K 英文页码未统一用 p." in o_en and "L 英文文章名应斜体且不加引号" in o_en
        and "M 混排句末标点与末条语种不一致" in o_en,
    )

    # 53) 标点保护：不改西文撇号、西文引号、«» 与日文引号
    fq_protect = tmp / "fq_protect.md"
    protect_line = (
        '[^1]: See "The Right to Privacy", Harvard Law Review, Vol.4:1, p.193 (1890); '
        "参见 Harper's Weekly 与 L'État 的讨论。\n"
    )
    fq_protect.write_text(
        "# 标题\n\n正文[^1]。\n\n## 脚注\n\n" + protect_line +
        "[^2]: 参见«Les droits de l homme»的评论；另参「付加物及び従物」与『新訂担保物権法』。\n",
        encoding="utf-8",
    )
    run([PY_MAIN, str(SCR / "fixquotes.py"), str(fq_protect)])
    protected = fq_protect.read_text(encoding="utf-8")
    check(
        "P9 标点保护：不改西文撇号、西文引号、«» 与日文引号",
        '"The Right to Privacy"' in protected and "Harper's" in protected and "L'État" in protected
        and "«Les droits de l homme»" in protected and "「付加物及び従物」" in protected,
    )

    # 54) 稿本定位模式必须写入禁止冒充终刊页标记
    ms_out = tmp / "manuscript_paged.md"
    rc_ms, _ = run([
        PY_MAIN, str(SCR / "pdfpages.py"), str(ms_out), str(SAMPLE_PDF),
        "--start", "1", "--expect", "2", "--locator-mode", "manuscript",
    ])
    ms_text = ms_out.read_text(encoding="utf-8") if ms_out.exists() else ""
    check(
        "P3.5 稿本定位：manuscript 模式写入禁止冒充终刊印刷页标记",
        rc_ms == 0 and "MANUSCRIPT_ONLY_DO_NOT_CITE_AS_VOR_PAGE" in ms_text and "印刷页 1" in ms_text,
    )

    # 55) 证据定位门控：非终刊版/未核定位不得写成终刊印刷页
    ev_dir = tmp / "evcase"
    (ev_dir / "plan").mkdir(parents=True)
    ev_md = ev_dir / "paper.md"
    ev_md.write_text("# 标题\n\n论点[^1]。\n\n## 脚注\n\n[^1]: 参见 JP-D01，第12页。\n", encoding="utf-8")
    (ev_dir / "plan" / "evidence-map.md").write_text(
        "| 状态 | 来源类别 | Source ID | AM | 发现 | 命题 | 注号槽 |\n|---|---|---|---|---|---|---|\n"
        "| 【有据】 | 学术文献 | JP-D01 | AM | 甲 | 甲 | ① |\n",
        encoding="utf-8",
    )
    ev_code = (
        f"import sys, pathlib; sys.path.insert(0, r'{SCR}'); "
        f"import gatecheck; "
        f"errs = gatecheck.check_evidence_locators(pathlib.Path(r'{ev_md}')); "
        f"assert errs, errs; "
        f"print('BLOCKED')"
    )
    rc_ev, o_ev = run([PY_MAIN, "-c", ev_code])
    (ev_dir / "plan" / "evidence-map.md").write_text(
        "| 状态 | 来源类别 | Source ID | VoR | 发现 | 命题 | 注号槽 |\n|---|---|---|---|---|---|---|\n"
        "| 【有据】 | 学术文献 | JP-D01 | VoR | 甲 | 甲 | ① |\n",
        encoding="utf-8",
    )
    ev_code_ok = (
        f"import sys, pathlib; sys.path.insert(0, r'{SCR}'); "
        f"import gatecheck; "
        f"errs = gatecheck.check_evidence_locators(pathlib.Path(r'{ev_md}')); "
        f"assert not errs, errs; "
        f"print('PASS')"
    )
    rc_ev_ok, o_ev_ok = run([PY_MAIN, "-c", ev_code_ok])
    check(
        "P9.5 证据定位：非终刊版配印刷页硬拦，VoR 条目正常放行",
        rc_ev == 0 and "BLOCKED" in o_ev and rc_ev_ok == 0 and "PASS" in o_ev_ok,
    )

    # 56) 五语种脚注 Word 真斜体、无星号残留、终检一致
    five_docx = tmp / "five_lang.docx"
    run([PY_MAIN, str(SCR / "md2docx.py"), str(five_md), str(five_docx)])
    ft_xml = ""
    if five_docx.exists():
        with zipfile.ZipFile(five_docx, "r") as z:
            ft_xml = z.read("word/footnotes.xml").decode("utf-8")
    ft_plain = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", ft_xml))
    rc_dc5, o_dc5 = run([PY_MAIN, str(SCR / "docxcheck.py"), str(five_docx), "--source-md", str(five_md)])
    check(
        "P9 五语种脚注：Word 真斜体（<w:i/>）且无星号残留、终检一致",
        "<w:i/>" in ft_xml and "*" not in ft_plain and rc_dc5 == 0 and "斜体" in o_dc5,
        o_dc5[-140:] if rc_dc5 != 0 else "",
    )

    # 57) 台湾 MCP 结果入账（本机无法直连台湾官网时的主通道）
    mcp_json = tmp / "tw_mcp_748.json"
    mcp_json.write_text(
        '{"case_id":"釋字第748號","case_number":"釋字第748號【同性二人婚姻自由案】",'
        '"date":"中華民國 106年05月24日","issues":"婚姻章是否違反憲法第22條",'
        '"main_text":"民法第4編親屬第2章婚姻規定，未使相同性別二人成立永久結合關係，於此範圍內與憲法保障婚姻自由及平等權之意旨有違。",'
        '"has_reasoning":true,"source_url":"https://cons.judicial.gov.tw/docdata.aspx?fid=100&id=310929"}',
        encoding="utf-8",
    )
    mcp_ledger = tmp / "tw_plan" / "sources.md"
    rc_m1, o_m1 = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "source", "--region", "TW",
        "--from-mcp", str(mcp_json), "--ledger", str(mcp_ledger),
    ])
    rc_m2, o_m2 = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "source", "--region", "TW",
        "--from-mcp", str(mcp_json), "--ledger", str(mcp_ledger),
    ])
    ledger_text = mcp_ledger.read_text(encoding="utf-8") if mcp_ledger.exists() else ""
    ledger_bytes = mcp_ledger.read_bytes() if mcp_ledger.exists() else b""
    rc_mlc, o_mlc = run([PY_MAIN, str(SCR / "ledger.py"), "check", str(mcp_ledger)])
    check(
        "P2 台湾 MCP 结果入账：TW-G 前缀编号、五态登记、去重、LF行尾且过 ledger check 可引",
        rc_m1 == 0 and '"TW-G01"' in o_m1 and "仅开放HTML" in o_m1
        and rc_m2 == 0 and "DUPLICATE" in o_m2 and "TW-G02" not in o_m2
        and ledger_text.count("| TW-G01 |") == 1
        and b"\r\n" not in ledger_bytes
        and rc_mlc == 0 and "不可作为「有据」材料" not in o_mlc,
        o_mlc[-160:] if rc_mlc != 0 else "",
    )

    # ==================================================================================
    # 六、台账脚本化与域外记账纪律（v3.2 新增：来自真实事故）
    # ==================================================================================
    print()
    print("=" * 72)
    print("六、台账脚本化、域名放行与阅读覆盖度")
    print("=" * 72)

    # 57) ledger.py：合规台账应通过，且未取全文的学术文献判为不可引
    led_ok = tmp / "ledger_ok.md"
    led_ok.write_text(
        "# 台账\n\n## 一、域外文献\n\n"
        "| ID | 法域 | 文献 | 载体·出处 | 获取状态 | locator_type | read_coverage | 落地路径 | SHA-256 |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| DE-D01 | DE | 某专著 | Nomos 2024 | 仅元数据可核 | unverified | 仅元数据 | DOI 10.5/x | 非适用 |\n"
        "| DE-R01 | DE | BGH I ZR 155/21 | ECLI:DE:BGH:2023:1 | 全文已取并已核 | rn | 仅关键说理段 Rn.35–42 | DE/R01.md | 非适用 |\n"
        "| JP-D01 | JP | 木村敦 2022 | 危機管理学研究 第6号 | 原刊/仓储PDF已取 | print_page | 全篇通读 | JP/D01.pdf | abc123 |\n",
        encoding="utf-8",
    )
    rc_lc, o_lc = run([PY_MAIN, str(SCR / "ledger.py"), "check", str(led_ok)])
    check(
        "P2 台账校验：合规台账通过，未取全文/仅元数据者判为不可引",
        rc_lc == 0 and "不可作为「有据」材料的条目 1 项" in o_lc and "DE-D01" in o_lc and "DE-R01" not in o_lc,
        o_lc[-160:] if rc_lc != 0 else "",
    )

    # 58) ledger.py 逆向：ID 重复、列数错位、locator 写「待确认」必须硬拦
    led_bad = tmp / "ledger_bad.md"
    led_bad.write_text(
        "# 台账\n\n"
        "| ID | 法域 | 文献 | 出处 | 获取状态 | locator_type |\n"
        "|---|---|---|---|---|---|\n"
        "| DE-R01 | DE | 判决甲 | X | 原刊/仓储PDF已取 | rn |\n"
        "| DE-R01 | DE | 判决乙 | Y | 原刊/仓储PDF已取 | print_page（待确认） |\n"
        "| XX-9 | DE | 前缀非法 | Z | 原刊/仓储PDF已取 | rn | 多出一列 |\n",
        encoding="utf-8",
    )
    rc_lb, o_lb = run([PY_MAIN, str(SCR / "ledger.py"), "check", str(led_bad)])
    check(
        "P2 台账逆向：ID 重复/列数错位/ID 前缀非法/locator 写待确认 均硬拦",
        rc_lb != 0 and "ID 重复" in o_lb and "列数" in o_lb and "不合规" in o_lb and "未核实应记 unverified" in o_lb,
    )

    # 59) ledger.py：CRLF→LF 归一化 + upsert 新增/更新且列数不错位
    led_crlf = tmp / "ledger_crlf.md"
    led_crlf.write_bytes(
        ("# 台账\r\n\r\n| ID | 法域 | 获取状态 | read_coverage |\r\n|---|---|---|---|\r\n"
         "| JP-D01 | JP | 原刊/仓储PDF已取 | 全篇通读 |\r\n").encode("utf-8")
    )
    rc_nz, o_nz = run([PY_MAIN, str(SCR / "ledger.py"), "normalize", str(led_crlf)])
    raw_after = led_crlf.read_bytes()
    rc_up, o_up = run([
        PY_MAIN, str(SCR / "ledger.py"), "upsert", str(led_crlf),
        "--id", "JP-D02", "--set", "法域=JP", "--set", "获取状态=原刊/仓储PDF已取",
        "--set", "read_coverage=仅关键说理段",
    ])
    rc_up2, o_up2 = run([
        PY_MAIN, str(SCR / "ledger.py"), "upsert", str(led_crlf),
        "--id", "JP-D01", "--set", "read_coverage=全篇通读（已复核）",
    ])
    led_after = led_crlf.read_text(encoding="utf-8")
    rc_ck2, o_ck2 = run([PY_MAIN, str(SCR / "ledger.py"), "check", str(led_crlf)])
    check(
        "P2 台账维护：CRLF 归一为 LF，upsert 新增与更新行且列数对齐",
        rc_nz == 0 and b"\r\n" not in raw_after
        and rc_up == 0 and rc_up2 == 0 and rc_ck2 == 0
        and "JP-D02" in led_after and "已复核" in led_after,
        o_ck2[-140:] if rc_ck2 != 0 else "",
    )

    # 60) foreign_fetch 域名规则：学术机构后缀放行、伪造域名仍拒、--allow-domain 显式放行
    dom_code = (
        f"import sys; sys.path.insert(0, r'{SCR}'); import foreign_fetch as ff; "
        f"assert ff.check_domain('https://www.crm.nihon-u.ac.jp/a.pdf')[0]; "
        f"assert ff.check_domain('https://nihon-u.repo.nii.ac.jp/a.pdf')[0]; "
        f"assert not ff.check_domain('https://evil.example.com/a.pdf')[0]; "
        f"assert not ff.check_domain('https://kns.cnki.net.evil.com/a.pdf')[0]; "
        f"print('OK')"
    )
    rc_dom, o_dom = run([PY_MAIN, "-c", dom_code])
    rc_ad, o_ad = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "fetch", "--region", "JP",
        "--url", "https://portal.example-univ.ac.uk/p.pdf", "--out-dir", str(tmp / "ff_allow"),
        "--no-save", "--allow-domain", "portal.example-univ.ac.uk",
    ])
    rc_no, o_no = run([
        PY_MAIN, str(SCR / "foreign_fetch.py"), "fetch", "--region", "JP",
        "--url", "https://portal.example-univ.ac.uk/p.pdf", "--out-dir", str(tmp / "ff_allow"),
        "--no-save",
    ])
    check(
        "P2 域名规则：学术机构后缀放行、伪造域名拒、--allow-domain 显式放行并存补救提示",
        rc_dom == 0 and "OK" in o_dom
        and rc_no != 0 and "DOMAIN_NOT_ALLOWED" in o_no and "--allow-domain" in o_no
        and "DOMAIN_NOT_ALLOWED" not in o_ad,
    )

    # 61) 回归：foreign_fetch._pdf_text 正常调用 io.BytesIO 且 URL 脱敏不泄漏 api_key
    ff_reg_code = (
        f"import sys, pathlib; sys.path.insert(0, r'{SCR}'); import foreign_fetch as ff; "
        f"txt = ff._pdf_text(pathlib.Path(r'{SAMPLE_PDF}').read_bytes()); "
        f"assert len(txt) > 0; "
        f"red = ff._redact_url('https://content.openalex.org/works/W1.pdf?api_key=SECRET123&x=1'); "
        f"assert 'SECRET123' not in red and 'api_key=***' in red; print('OK')"
    )
    rc_ffr, o_ffr = run([PY_MAIN, "-c", ff_reg_code])
    check(
        "回归：foreign_fetch._pdf_text 支持 pypdf 内存读取且 URL 脱敏不泄 api_key",
        rc_ffr == 0 and "OK" in o_ffr,
        o_ffr[-140:] if rc_ffr != 0 else "",
    )

    # 62) 回归：citecheck 识别美国含 § 法条与域外一手判例（不误判德语/不误报漏参见），且不误杀「中共中央」
    cc_reg_md = tmp / "cc_reg.md"
    cc_reg_md.write_text(
        "# 测试\n\n"
        "美国行政程序法设有明确规则。[^1] 德国宪法法院亦有经典裁判。[^2] 大陆政策文件与台湾文献同注。[^3]\n\n"
        "[^1]: Administrative Procedure Act § 6, 5 U.S.C. § 555 (2006).\n"
        "[^2]: BVerfGE 75, 369 (380).\n"
        "[^3]: 《中共中央关于全面推进依法治国若干重大问题的决定》，2014年10月23日通过；参见林道一：《民法论》，载《台大法学论丛》第47卷第4期（2018年），第12页。\n",
        encoding="utf-8",
    )
    rc_ccr, o_ccr = run([PY_MAIN, str(SCR / "citecheck.py"), str(cc_reg_md)])
    check(
        "回归：citecheck 正确放行美国 § 法条、德美一手判例及「中共中央」非台湾禁词",
        rc_ccr == 0,
        o_ccr[-160:] if rc_ccr != 0 else "",
    )

    # 63) 回归：gatecheck 按列解析 evidence-map，不因德语介词 am 或法条「非适用」误拦
    em_reg = tmp / "em_reg.md"
    em_reg.write_text(
        "| 状态 | 来源类别 | Source ID | 标准引注句柄 | 效力状态 | version_type | locator_type | retrieval_status | 页码 |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
        "| 【有据】 | 法令 | DE-L01 | § 823 BGB (abgerufen am 10. Oktober 2026) | 现行 | 非适用 | clause | 仅开放HTML | § 823 |\n"
        "| 【有据】 | 学术文献 | US-D01 | Smith (2025) | 终刊 | AM | unverified | 待人工下载/核验 | p. 12 |\n",
        encoding="utf-8",
    )
    md_em_ok = tmp / "md_em_ok.md"
    md_em_ok.write_text("正文。[^1]\n\n[^1]: DE-L01 第823页\n", encoding="utf-8")
    md_em_bad = tmp / "md_em_bad.md"
    md_em_bad.write_text("正文。[^1]\n\n[^1]: US-D01, p. 12.\n", encoding="utf-8")
    gc_reg_code = (
        f"import sys, pathlib; sys.path.insert(0, r'{SCR}'); import gatecheck as gc; "
        f"e_ok = gc.check_evidence_locators(pathlib.Path(r'{md_em_ok}'), pathlib.Path(r'{em_reg}')); "
        f"e_bad = gc.check_evidence_locators(pathlib.Path(r'{md_em_bad}'), pathlib.Path(r'{em_reg}')); "
        f"assert not e_ok, e_ok; assert len(e_bad) == 1, e_bad; print('OK')"
    )
    rc_gcr, o_gcr = run([PY_MAIN, "-c", gc_reg_code])
    check(
        "回归：gatecheck 按列解析 evidence-map（不误杀德语 am/法条非适用，且拦截外文 p. 页码）",
        rc_gcr == 0 and "OK" in o_gcr,
        o_gcr[-140:] if rc_gcr != 0 else "",
    )

    # 64) 回归：journal_filter --input 模式正确传入期刊类型 jtype 以识别实务/商业刊评审状态
    jf_pr_csv = tmp / "jf_pr.csv"
    jf_pr_csv.write_text(
        "title,author,journal,year,type\n"
        "German Practice,Max Mustermann,NJW,2024,Article\n"
        "Japanese Commercial,山田太郎,ジュリスト,2024,Article\n"
        "US Flagship,Jane Doe,Harvard Law Review,2024,Article\n",
        encoding="utf-8",
    )
    jf_pr_out = tmp / "jf_pr_kept.json"
    rc_jfp, _ = run([
        PY_MAIN, str(SCR / "journal_filter.py"), "--region", "ALL",
        "--input", str(jf_pr_csv), "--output", str(jf_pr_out),
    ])
    jf_pr_data = json.loads(jf_pr_out.read_text(encoding="utf-8")) if jf_pr_out.exists() else []
    pr_by_j = {x["canonical_journal"]: x.get("peer_review", "") for x in jf_pr_data}
    check(
        "回归：journal_filter --input 正确区分德/日实务商业刊与美旗舰刊同行评审状态",
        rc_jfp == 0
        and "非同行评审" in pr_by_j.get("Neue Juristische Wochenschrift", "")
        and "非同行评审" in pr_by_j.get("ジュリスト", "")
        and "名单标注为学术类" in pr_by_j.get("Harvard Law Review", ""),
        str(pr_by_j),
    )

    # 65) 回归：carddigest 抽取第 9 节时不因 ### 9.1 / 9.2 / 9.3 互相覆盖丢失内容
    cd_dir = tmp / "cd_cards"
    cd_dir.mkdir()
    (cd_dir / "DE-J01_精读卡.md").write_text(
        "# DE-J01\n\n## 0. 题录\n元数据\n\n## 9. 域外裁判专用节\n\n"
        "### 9.1 定位方式\n边码 Rn. 35 命题甲\n\n### 9.2 语境限度\n仅借用思考方式\n\n### 9.3 获取路径\n官方 API\n",
        encoding="utf-8",
    )
    cd_out = tmp / "cd_digest.md"
    rc_cd, _ = run([PY_MAIN, str(SCR / "carddigest.py"), str(cd_dir), "-o", str(cd_out), "--sections", "0,9"])
    cd_txt = cd_out.read_text(encoding="utf-8") if cd_out.exists() else ""
    check(
        "回归：carddigest 抽取第 9 节完整保留 9.1/9.2/9.3 三小节不被覆盖",
        rc_cd == 0 and "边码 Rn. 35" in cd_txt and "仅借用思考方式" in cd_txt and "官方 API" in cd_txt,
    )

    # 66) 回归：ledger check 兼容规范五态「仅开放HTML」与「Source ID」非首列 upsert
    led_html = tmp / "led_html.md"
    led_html.write_text(
        "| 状态 | Source ID | 法域 | 获取状态 | locator_type |\n"
        "|---|---|---|---|---|\n"
        "| 【有据】 | DE-L01 | DE | 仅开放HTML | clause |\n",
        encoding="utf-8",
    )
    rc_lh1, o_lh1 = run([PY_MAIN, str(SCR / "ledger.py"), "check", str(led_html)])
    rc_lh2, _ = run([
        PY_MAIN, str(SCR / "ledger.py"), "upsert", str(led_html),
        "--id", "JP-L01", "--set", "状态=【有据】", "--set", "法域=JP",
        "--set", "获取状态=仅开放HTML", "--set", "locator_type=clause",
    ])
    rc_lh3, o_lh3 = run([PY_MAIN, str(SCR / "ledger.py"), "check", str(led_html)])
    check(
        "回归：ledger.py 正确识别「仅开放HTML」且支持非首列 Source ID 的 upsert",
        rc_lh1 == 0 and rc_lh2 == 0 and rc_lh3 == 0 and "JP-L01" in led_html.read_text(encoding="utf-8"),
        (o_lh1 + o_lh3)[-160:] if (rc_lh1 != 0 or rc_lh3 != 0) else "",
    )

    # ==================================================================================
    # 七、taiwan-law 默认组件的客户端无关注册（v3.3 新增）
    # ==================================================================================
    print()
    print("=" * 72)
    print("七、台湾法源 MCP 默认注册（MiMo / Claude / Codex 等客户端无关）")
    print("=" * 72)

    # 61) 客户端探测：假 home 下放各家配置，应全部识别（含 Codex 的 TOML、MiMo 的 jsonc）
    fake_home = tmp / "fakehome"
    (fake_home / ".config" / "mimocode").mkdir(parents=True)
    (fake_home / ".config" / "mimocode" / "mimocode.jsonc").write_text('{"mcp": {}}', encoding="utf-8")
    (fake_home / ".codex").mkdir(parents=True)
    (fake_home / ".codex" / "config.toml").write_text('[mcp_servers.x]\ncommand = "y"\n', encoding="utf-8")
    (fake_home / ".gemini" / "config").mkdir(parents=True)
    (fake_home / ".gemini" / "config" / "mcp_config.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    (fake_home / ".cursor").mkdir(parents=True)
    (fake_home / ".cursor" / "mcp.json").write_text('{"mcpServers": {}}', encoding="utf-8")
    detect_code = (
        f"import sys; sys.path.insert(0, r'{SCR}'); import setup_cnki_mcp as scm;"
        f"from pathlib import Path;"
        f"got = dict(scm.detect_client_mcp_configs(Path(r'{fake_home}')));"
        f"names = ' | '.join(got.keys());"
        f"assert any('MiMo' in k for k in got), names;"
        f"assert any('Codex' in k for k in got), names;"
        f"assert any('Antigravity' in k for k in got), names;"
        f"assert any('Cursor' in k for k in got), names;"
        f"print('OK', names)"
    )
    rc_det, o_det = run([PY_MAIN, "-c", detect_code])
    check(
        "P2 客户端探测：MiMo/Codex/Antigravity/Cursor 配置均被识别（客户端无关）",
        rc_det == 0 and "OK" in o_det and "Codex" in o_det,
        o_det[-160:] if rc_det != 0 else "",
    )

    # 62) 四种写入情形：通用 JSON、MiMo 的 mcp 键、Codex TOML、带注释 JSONC 拒写；且幂等
    reg_dir = tmp / "regcase"
    reg_dir.mkdir()
    reg_code = f'''
import sys, json, pathlib
sys.path.insert(0, r"{SCR}")
import setup_cnki_mcp as scm
d = pathlib.Path(r"{reg_dir}")

# 通用 mcpServers：追加且保留原有服务
p1 = d / "generic.json"
p1.write_text(json.dumps({{"mcpServers": {{"other": {{"command": "x"}}}}}}), encoding="utf-8")
st1, _ = scm.merge_remote_mcp_config(p1)
d1 = json.loads(p1.read_text(encoding="utf-8"))
assert st1 == "updated" and "other" in d1["mcpServers"] and "taiwan-law" in d1["mcpServers"], (st1, d1)
assert d1["mcpServers"]["taiwan-law"]["type"] == "http", d1

# MiMo：顶层 mcp 键 + type=remote + enabled
p2 = d / "mimo.jsonc"
p2.write_text(json.dumps({{"mcp": {{"cnki-mcp": {{"command": "y"}}}}}}), encoding="utf-8")
st2, _ = scm.merge_remote_mcp_config(p2)
d2 = json.loads(p2.read_text(encoding="utf-8"))
assert st2 == "updated" and "cnki-mcp" in d2["mcp"], (st2, d2)
t = d2["mcp"]["taiwan-law"]
assert t["type"] == "remote" and t["enabled"] is True, t

# Codex TOML：追加块 + 幂等
p3 = d / "config.toml"
p3.write_text('[mcp_servers.existing]\\ncommand = "z"\\n', encoding="utf-8")
st3, _ = scm.merge_remote_mcp_config(p3)
txt = p3.read_text(encoding="utf-8")
assert st3 == "updated" and "[mcp_servers.taiwan-law]" in txt and "[mcp_servers.existing]" in txt, txt
st3b, _ = scm.merge_remote_mcp_config(p3)
assert st3b == "skipped", st3b

# 带注释 JSONC：必须拒写且零改动
p4 = d / "commented.jsonc"
p4.write_text('{{\\n  // 注释\\n  "mcp": {{}}\\n}}\\n', encoding="utf-8")
before = p4.read_text(encoding="utf-8")
st4, notes4 = scm.merge_remote_mcp_config(p4)
assert st4 == "manual" and p4.read_text(encoding="utf-8") == before, (st4, notes4)
print("OK")
'''
    rc_reg, o_reg = run([PY_MAIN, "-c", reg_code])
    check(
        "P2 默认注册：JSON/ MiMo mcp 键 / Codex TOML 均写入且保留原服务，带注释 JSONC 拒写",
        rc_reg == 0 and "OK" in o_reg,
        o_reg[-200:] if rc_reg != 0 else "",
    )

    # 63) 安装脚本默认带台湾：--no-taiwan 开关存在，且 --register-taiwan 已被接入
    rc_h1, o_h1 = run([PY_MAIN, str(SCR / "setup_env.py"), "--help"])
    rc_h2, o_h2 = run([PY_MAIN, str(SCR / "setup_cnki_mcp.py"), "--help"])
    check(
        "P2 默认组件：安装默认注册 taiwan-law，并可按需 --no-taiwan 跳过",
        rc_h1 == 0 and "--no-taiwan" in o_h1
        and rc_h2 == 0 and "--register-taiwan" in o_h2 and "--no-taiwan" in o_h2,
    )

    # 64) 回归：Codex TOML --force-overwrite-mcp 原地替换节，绝不写出重复表头损坏 TOML
    toml_ov_code = f'''
import sys, pathlib, tomllib
sys.path.insert(0, r"{SCR}")
import setup_cnki_mcp as scm
p = pathlib.Path(r"{reg_dir}") / "codex_overwrite.toml"
p.write_text('[mcp_servers.a]\\ncommand = "a"\\n\\n[mcp_servers.taiwan-law]\\nurl = "https://old.example/mcp"\\n\\n[mcp_servers.b]\\ncommand = "b"\\n', encoding="utf-8")
st, _ = scm.merge_remote_mcp_config(p, overwrite=True)
txt = p.read_text(encoding="utf-8")
parsed = tomllib.loads(txt)
assert st == "updated", st
assert txt.count("[mcp_servers.taiwan-law]") == 1, txt
assert parsed["mcp_servers"]["taiwan-law"]["url"] == scm.TAIWAN_MCP_URL, parsed
assert "a" in parsed["mcp_servers"] and "b" in parsed["mcp_servers"], parsed
print("OK")
'''
    rc_tov, o_tov = run([PY_MAIN, "-c", toml_ov_code])
    check(
        "回归：Codex TOML 强制覆盖原地替换节，无重复表头且可通过 tomllib 解析",
        rc_tov == 0 and "OK" in o_tov,
        o_tov[-160:] if rc_tov != 0 else "",
    )

    # 65) 回归：merge_mcp_config 不损坏 Codex TOML 与含注释 JSONC，且 MiMo 写入 mcp 不注入 mcpServers
    mc_safe_code = f'''
import sys, json, pathlib
sys.path.insert(0, r"{SCR}")
import setup_cnki_mcp as scm
d = pathlib.Path(r"{reg_dir}")
srv = {{"cnki-mcp": {{"command": "cnki-mcp"}}}}

p_toml = d / "safe_codex.toml"
p_toml.write_text('[mcp_servers.x]\\ncommand = "x"\\n', encoding="utf-8")
st_t, _ = scm.merge_mcp_config(p_toml, srv)
assert st_t == "manual" and p_toml.read_text(encoding="utf-8").startswith("[mcp_servers.x]"), st_t

p_jc = d / "safe_comment.jsonc"
p_jc.write_text('{{\\n  // keep me\\n  "mcp": {{}}\\n}}\\n', encoding="utf-8")
st_jc, _ = scm.merge_mcp_config(p_jc, srv)
assert st_jc == "manual" and "// keep me" in p_jc.read_text(encoding="utf-8"), st_jc

p_mimo = d / "safe_mimo.json"
p_mimo.write_text(json.dumps({{"mcp": {{"other": {{"type": "remote"}}}}}}), encoding="utf-8")
st_m, _ = scm.merge_mcp_config(p_mimo, srv)
dm = json.loads(p_mimo.read_text(encoding="utf-8"))
assert st_m == "updated" and "mcpServers" not in dm and "cnki-mcp" in dm["mcp"] and dm["mcp"]["cnki-mcp"]["enabled"] is True, dm
print("OK")
'''
    rc_mcs, o_mcs = run([PY_MAIN, "-c", mc_safe_code])
    check(
        "回归：merge_mcp_config 保护 TOML 与带注释 JSONC，MiMo 写入 mcp 键不污染 mcpServers",
        rc_mcs == 0 and "OK" in o_mcs,
        o_mcs[-180:] if rc_mcs != 0 else "",
    )

    # 66) 回归：非 MiMo 带注释 JSONC 提示 mcpServers/http 格式；find_existing_cnki_registrations 检出三类配置里的 taiwan-law
    det_tw_code = f'''
import sys, pathlib
sys.path.insert(0, r"{SCR}")
import setup_cnki_mcp as scm
d = pathlib.Path(r"{reg_dir}")
p_cur = d / "cursor_commented.json"
p_cur.write_text('{{\\n  // cursor comment\\n  "mcpServers": {{}}\\n}}\\n', encoding="utf-8")
st_c, notes_c = scm.merge_remote_mcp_config(p_cur)
joined = "\\n".join(notes_c)
assert st_c == "manual" and '"mcpServers"' in joined and '"type": "http"' in joined and '"remote"' not in joined, notes_c

fh = d / "fh_tw_scan"
(fh / ".config" / "mimocode").mkdir(parents=True)
(fh / ".config" / "mimocode" / "mimocode.jsonc").write_text('// c\\n{{"mcp": {{"taiwan-law": {{"type": "remote"}}}}}}\\n', encoding="utf-8")
(fh / ".codex").mkdir(parents=True)
(fh / ".codex" / "config.toml").write_text('[mcp_servers.taiwan-law]\\nurl = "https://legaltech.org.tw/mcp"\\n', encoding="utf-8")
regs = scm.find_existing_cnki_registrations(fh)
assert len(regs.get("taiwan-law", [])) == 2, regs
print("OK")
'''
    rc_dtw, o_dtw = run([PY_MAIN, "-c", det_tw_code])
    check(
        "回归：非 MiMo 注释 JSONC 返回 http 片段，且跨 JSONC/TOML 准确探测 taiwan-law 注册",
        rc_dtw == 0 and "OK" in o_dtw,
        o_dtw[-180:] if rc_dtw != 0 else "",
    )

    # 67) 回归：setup_env.py 透传 --no-taiwan 防重复注册，且 --register-taiwan 遇坏 JSON 返回非零退出码
    bad_json_cfg = reg_dir / "broken.json"
    bad_json_cfg.write_text("{broken json", encoding="utf-8")
    rc_bt, _ = run([
        PY_MAIN, str(SCR / "setup_cnki_mcp.py"), "--register-taiwan", "--config-file", str(bad_json_cfg),
    ])
    setup_env_src = (SCR / "setup_env.py").read_text(encoding="utf-8")
    check(
        "回归：setup_env 调知网安装透传 --no-taiwan（唯一入口），且单跑 --register-taiwan 失败返回非零",
        rc_bt != 0 and '"--register-mcp", "--no-taiwan"' in setup_env_src,
    )

    # 68) 回归：cnki_downloader 撞码即停、权限/无按钮单独分类、单批500/单日3000硬上限到线即停
    dl_hardening_code = f'''
import os, sys, pathlib
from unittest.mock import MagicMock, patch
sys.path.insert(0, r"{SCR / 'cnki_downloader'}")
import download as dl

tmp_home = pathlib.Path(r"{tmp}") / "dl_harden_home"
os.environ["CNKI_MCP_HOME"] = str(tmp_home)
os.environ.pop("CNKI_BATCH_LIMIT", None)
os.environ.pop("CNKI_DAILY_LIMIT", None)
assert dl.resolve_batch_limit() == 500 and dl.resolve_daily_limit() == 3000

out_d = tmp_home / "out"
out_d.mkdir(parents=True, exist_ok=True)
ok_pdf = out_d / "ok.pdf"
ok_pdf.write_bytes(b"%PDF-1.7\\nok")
u1 = "https://kns.cnki.net/kcms2/article/abstract?v=h1"
u2 = "https://kns.cnki.net/kcms2/article/abstract?v=h2"
u3 = "https://kns.cnki.net/kcms2/article/abstract?v=h3"
called = []
def fake_dl(page, url, o, *, file_format="pdf"):
    called.append(url)
    if url == u1:
        return ok_pdf
    if url == u2:
        raise dl.RiskControlError("滑块验证")
    raise AssertionError("should stop on first captcha")

with patch.object(dl, "acquire_rate_limit", return_value=0.0), patch.object(dl, "download_one", side_effect=fake_dl):
    recs = dl._download_urls_on_page(MagicMock(), "桌面 msedge", [u1, u2, u3], out_d, delay=0, file_format="pdf")
assert called == [u1, u2], called
assert [r.status for r in recs] == ["success", "captcha_blocked", "skipped_after_block"], recs

# 权限不足与无按钮单独分类
def fake_dl_perm(page, url, o, *, file_format="pdf"):
    if url == u1:
        raise dl.PermissionDeniedError("未订购")
    raise dl.NoDownloadButtonError("无按钮")
with patch.object(dl, "acquire_rate_limit", return_value=0.0), patch.object(dl, "download_one", side_effect=fake_dl_perm):
    recs2 = dl._download_urls_on_page(MagicMock(), "桌面 msedge", [u1, u2], out_d, delay=0, file_format="pdf")
assert [r.status for r in recs2] == ["permission_denied", "no_download_button"], recs2

# 单批硬上限到线即停
with patch.object(dl, "acquire_rate_limit", return_value=0.0), patch.object(dl, "download_one", return_value=ok_pdf) as m_lim:
    recs3 = dl._download_urls_on_page(MagicMock(), "桌面 msedge", [u1, u2, u3], out_d, delay=0, file_format="pdf", batch_limit=1, daily_limit=10)
assert m_lim.call_count == 1
assert [r.status for r in recs3] == ["success", "batch_limit_reached", "batch_limit_reached"], recs3
print("OK")
'''
    rc_dh, o_dh = run([PY_MAIN, "-c", dl_hardening_code])
    check(
        "回归：cnki_downloader 撞码即停、权限/无按钮单列与单批/单日默认硬上限生效",
        rc_dh == 0 and "OK" in o_dh,
        o_dh[-180:] if rc_dh != 0 else "",
    )

    # 69) 回归：cnki_preflight 不跨服务误杀 cnki-search-dl-mcp，且 setup_cnki_mcp 幂等修补全局共享限速器
    pf_rl_code = f'''
import sys, pathlib
sys.path.insert(0, r"{SCR}")
import cnki_preflight as pf
import setup_cnki_mcp as scm

procs = [
    {{"ProcessId": 1001, "ParentProcessId": 1, "CreationDate": "/Date(1700000000000)/", "CommandLine": "cnki-search-dl-mcp serve --transport stdio"}},
    {{"ProcessId": 1002, "ParentProcessId": 1001, "CreationDate": "/Date(1700000001000)/", "CommandLine": "msedge.exe --user-data-dir=~/.cnki-mcp/profiles/default"}},
    {{"ProcessId": 2001, "ParentProcessId": 1, "CreationDate": "/Date(1700000002000)/", "CommandLine": "cnki-mcp serve --transport stdio"}},
]
info = pf.classify(procs)
assert 1001 in info["unified_servers"] and 1001 not in info["mcp_dup"] and 1002 not in info["orphans"], info

rl_file = pathlib.Path(r"{tmp}") / "fake_rl.py"
rl_file.write_text("class RateLimiter:\\n    def acquire(self): pass\\ndef rate_limited():\\n    RateLimiter().acquire()\\n", encoding="utf-8")
st1, _ = scm.patch_ratelimit(rl_file)
st2, _ = scm.patch_ratelimit(rl_file)
assert st1 == "patched" and st2 == "already_patched" and "_get_shared_rate_limiter().acquire()" in rl_file.read_text(encoding="utf-8")
print("OK")
'''
    rc_pr, o_pr = run([PY_MAIN, "-c", pf_rl_code])
    check(
        "回归：cnki_preflight 服务家族隔离不误杀，且 setup_cnki_mcp 幂等修补全局限速器",
        rc_pr == 0 and "OK" in o_pr,
        o_pr[-180:] if rc_pr != 0 else "",
    )

    # 70) 回归（T1/T2/T3/T6/T10/T11）：统一视口+opacity验证码判定、实时运行态清单、Playwright多缓存诊断与解释器发现
    t1_t11_code = f'''
import json, os, sys, pathlib
from unittest.mock import MagicMock, patch
sys.path.insert(0, r"{SCR / 'cnki_downloader'}")
import download as dl

# T1/T2/T3: 统一 JS 视口相交 + 祖先 opacity 判据，不再用 locator.is_visible()
assert "安全验证" not in dl.VISIBLE_CAPTCHA_MARKERS
assert "opacity" in dl._JS_IS_VISUALLY_ON_SCREEN and "r.bottom <= 0" in dl._JS_IS_VISUALLY_ON_SCREEN
p = MagicMock()
p.evaluate.return_value = False
assert dl.has_visible_tencent_captcha(p) is False and dl.has_visible_captcha_text(p) is False
p.get_by_text.assert_not_called()

# T6: 实时运行态 download_manifest.json (state=running -> completed)
tmp_d = pathlib.Path(r"{tmp}") / "t6_manifest"
tmp_d.mkdir(parents=True, exist_ok=True)
os.environ["CNKI_MCP_HOME"] = str(tmp_d)
pdf_f = tmp_d / "a.pdf"
pdf_f.write_bytes(b"%PDF-1.7\\na")
states = []
def _f_dl(page, url, out_d, *, file_format="pdf"):
    mf = json.loads((out_d / "download_manifest.json").read_text(encoding="utf-8"))
    states.append((mf["state"], mf["summary"]["processed"]))
    return pdf_f
with patch.object(dl, "acquire_rate_limit", return_value=0.0), patch.object(dl, "download_one", side_effect=_f_dl):
    dl._download_urls_on_page(MagicMock(), "桌面 msedge", ["https://kns.cnki.net/kcms2/article/abstract?v=t6"], tmp_d, delay=0, file_format="pdf")
assert states == [("running", 0)], states

# T11: 多缓存 Playwright 修订号错位诊断
c1 = tmp_d / "c1"; c2 = tmp_d / "c2"
(c1 / "chromium-1259").mkdir(parents=True); (c2 / "chromium-1248").mkdir(parents=True)
with patch.object(dl, "_expected_chromium_revision", return_value="1248"), patch.object(dl, "_browser_dir_candidates", return_value=[c1, c2]):
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(c1)
    diag = dl.diagnose_playwright_browsers()
    assert diag["matched_dir"] == c2 and any(b == c1 for b, _ in diag["mismatched_caches"]), diag
print("OK")
'''
    rc_t11, o_t11 = run([PY_MAIN, "-c", t1_t11_code])
    check(
        "回归：统一视口+opacity验证码判据、实时运行态清单与Playwright缓存错位诊断正常",
        rc_t11 == 0 and "OK" in o_t11,
        o_t11[-180:] if rc_t11 != 0 else "",
    )

finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("=" * 72)
n_ok = sum(1 for _, c, _ in results if c is True)
n_fail = sum(1 for _, c, _ in results if c is False)
n_skip = sum(1 for _, c, _ in results if c is None)
print(f"结果：通过 {n_ok} / 失败 {n_fail} / 跳过 {n_skip}（共 {len(results)}）")
for name, c, d in results:
    if c is False:
        print(f"  ✗ {name}  {d}")
print("=" * 72)
sys.exit(0 if n_fail == 0 else 1)
