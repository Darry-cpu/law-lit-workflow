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
    "cnki-and-pdf-guide.md",
    "polish-and-fidelity-guide.md",
    "word-and-rendering-guide.md",
    "conflict-resolutions.md",
]
missing_refs = [r for r in need_refs if not (REF / r).is_file()]
check("6 份按需参考文件（references/）齐备", not missing_refs, f"缺 {missing_refs or '无'}")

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
    "setup_env", "setup_cnki_mcp", "topic_redteam", "journal_filter", "cnki_preflight",
    "mdconvert", "pdfpages", "papercheck", "citecheck", "fidelitycheck", "gatecheck",
    "docxcheck", "md2docx", "fixquotes", "stripbold", "carddigest",
]
found_scripts = {p.stem for p in SCR.glob("*.py") if not p.name.startswith("_")}
check(
    "16 个核心脚本与内部共享模块 _md_utils 随包分发",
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

    # 32-34) P9.4 双稿内容保真核对与自动回退三条完整路径（使用虚构法学论文稿件）
    fic_orig = tmp / "fic_orig.md"
    fic_orig_text = (
        "# 违约损害赔偿范围的规范界定\n\n"
        "<!-- parties: 甲公司, 乙公司, 张某 -->\n\n"
        "**摘要**：商事合同违约损害赔偿纠纷在司法实务中频发，各级法院对可得利益计算基准、可预见性规则以及减损义务的审查尺度存在明显分歧，导致同类交易案件裁判结果差异显著。围绕违约损害赔偿范围界定难题，采用规范分析与裁判实证相结合的方法，依托《民法典》第五百八十四条确立的完全赔偿与可预见限制双重结构，结合典型商事二审判例梳理违约方赔偿义务的成立条件、因果关系限度及减损义务的阻却功能。裁判审查须严格区分一般直接损失与可得利益损失的举证门槛，将可预见性标准锚定于订立合同时违约方能够合理预见的商业风险范围，并同步核查守约方是否及时采取合理止损措施，避免赔偿数额过度扩张或不当限缩。明确违约损害赔偿计算步骤与免责例外边界，有助于统一商事裁判尺度并稳定长期交易预期。\n\n"
        "**关键词**：违约损害赔偿；可得利益；可预见性规则；减损义务\n\n"
        "## 一、违约损害赔偿的规范基准与裁判样本\n\n"
        "当前商事审判在适用赔偿规则时，缺乏清晰的规范抓手来区分一般损失与可得利益。在（2024）京01民终128号案中，法院于2024年3月15日认定《民法典》第584条确立的完全赔偿原则具有边界约束，并重申“损失赔偿额应当相当于因违约所造成的损失”[^1]。\n\n"
        "> 第五百八十四条 当事人一方不履行合同义务或者履行合同义务不符合约定，造成对方损失的，损失赔偿额应当相当于因违约所造成的损失，包括合同履行后可以获得的利益；但是，不得超过违约一方订立合同时预见到或者应当预见到的因违约可能造成的损失。\n\n"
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

    # 32) 路径一：正常润色（去工程词、精炼语病，不改动法条/案号/金额/脚注位置/模态）→ 保真通过并成功导出 Word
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
    audit_ok = tmp / "audit_ok.md"
    docx_p1 = tmp / "path1_final.docx"
    rc_f1, o_f1 = run([PY_MAIN, str(SCR / "fidelitycheck.py"), str(fic_orig), str(fic_rev_ok), "--report", str(audit_ok)])
    rc_p1, _ = run([PY_MAIN, str(SCR / "papercheck.py"), str(fic_rev_ok)])
    rc_c1, _ = run([PY_MAIN, str(SCR / "citecheck.py"), str(fic_rev_ok)])
    rc_m1, _ = run([PY_MAIN, str(SCR / "md2docx.py"), str(fic_rev_ok), str(docx_p1)])
    rc_d1, o_d1 = run([PY_MAIN, str(SCR / "docxcheck.py"), str(docx_p1)])
    check(
        "P9.4 路径一：虚构稿件正常润色双稿保真通过并导出完整 Word",
        rc_f1 == 0 and rc_p1 == 0 and rc_c1 == 0 and rc_m1 == 0 and rc_d1 == 0
        and audit_ok.is_file() and "保留合规润色 2 段" in o_f1 and "四要件齐备" in o_d1,
        o_f1[-120:] if rc_f1 != 0 else "",
    )

    # 33) 路径二：拦截「应当」改「可以」、金额互换（词频相同）、脚注挪到别句（数量与升序相同）、同段模态互换
    fic_rev_bad = tmp / "fic_rev_bad.md"
    fic_rev_bad.write_text(
        fic_orig_text
        # 1) 金额互换：10万元与20万元对调（全文词频完全一致）
        .replace("甲公司赔偿10万元，乙公司赔偿20万元", "甲公司赔偿20万元，乙公司赔偿10万元")
        # 2) 「应当」改成「可以」
        .replace("违约方应当赔偿守约方经核实的可得利益损失[^2]。与此同时，原告张某提交的补充审计明细显示其直接成本支出为35000元。",
                 "违约方可以赔偿守约方经核实的可得利益损失。与此同时，原告张某提交的补充审计明细显示其直接成本支出为35000元[^2]。")
        # 3) 同段「应当」与「可以」互换（词频相同但对象相反）
        .replace("甲公司应当履行及时披露义务，乙公司可以申请合理宽限期。",
                 "甲公司可以履行及时披露义务，乙公司应当申请合理宽限期。"),
        encoding="utf-8",
    )
    rc_f2, o_f2 = run([PY_MAIN, str(SCR / "fidelitycheck.py"), str(fic_orig), str(fic_rev_bad)])
    check(
        "P9.4 路径二：拦截「应当→可以」、金额互换、脚注挪句与同段模态互换",
        rc_f2 != 0
        and "AMOUNT_MISMATCH" in o_f2
        and "MODALITY_DRIFT" in o_f2
        and "FOOTNOTE_POSITION_SHIFT" in o_f2,
        o_f2[-180:] if rc_f2 == 0 else "",
    )

    # 34) 路径三：混合稿件（好润色段 + 机械错误段 + AI 标记语义存疑段 + 段落数不对齐整节）自动回退并继续交付整篇 Word
    fic_rev_mix = tmp / "fic_rev_mix.md"
    fic_rev_mix.write_text(
        fic_orig_text
        # 好润色段（应保留）
        .replace(
            "当前商事审判在适用赔偿规则时，缺乏清晰的规范抓手来区分一般损失与可得利益。",
            "商事审判适用赔偿规则时，尚缺明确标准以区分直接损失与可得利益。",
        )
        # 机械错误段（金额互换 + 应当改可以，应自动回退）
        .replace("甲公司赔偿10万元，乙公司赔偿20万元", "甲公司赔偿20万元，乙公司赔偿10万元")
        .replace("违约方应当赔偿守约方", "违约方可以赔偿守约方")
        # 第二节合并为一段（段落数不对齐，应自动整节回退）
        .replace(
            "该项披露义务不构成合同解除的先决条件，相关争议应结合交易惯例审慎认定。\n\n守约方主张可得利益时",
            "该项披露义务不构成合同解除的先决条件，相关争议应结合交易惯例审慎认定。守约方主张可得利益时",
        )
        # 结语段（模拟 AI 语义复核认为结论表述可能存疑，主动传 --rollback-blocks B12 回退）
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
        "--rollback-blocks", "B12",
        "--out", str(fic_recovered),
        "--report", str(audit_rb),
    ])
    rec_text = fic_recovered.read_text(encoding="utf-8") if fic_recovered.is_file() else ""
    rc_p3, o_p3 = run([PY_MAIN, str(SCR / "papercheck.py"), str(fic_recovered)])
    rc_c3, o_c3 = run([PY_MAIN, str(SCR / "citecheck.py"), str(fic_recovered)])
    rc_m3, o_m3 = run([PY_MAIN, str(SCR / "md2docx.py"), str(fic_recovered), str(docx_p3)])
    rc_d3, o_d3 = run([PY_MAIN, str(SCR / "docxcheck.py"), str(docx_p3)])
    check(
        "P9.4 路径三：错误段、存疑段与不对齐整节自动回退、保留好润色并交付完整 Word",
        rc_f3 == 0 and rc_p3 == 0 and rc_c3 == 0 and rc_m3 == 0 and rc_d3 == 0
        and "尚缺明确标准以区分直接损失与可得利益" in rec_text
        and "甲公司赔偿10万元，乙公司赔偿20万元" in rec_text
        and "违约方应当赔偿守约方" in rec_text
        and "守约方主张可得利益时" in rec_text
        and "实现交易安全与责任可预期之间的衡平" in rec_text
        and audit_rb.is_file()
        and "四要件齐备" in o_d3,
        f"f3={rc_f3} p3={rc_p3} c3={rc_c3} m3={rc_m3} d3={rc_d3} {o_p3[-80:] if rc_p3 else ''}",
    )

    # 35) 高回退比例提醒：路径三回退段数超过 50% 时必须输出 [高回退提示]（仍退出 0）
    check(
        "P9.4 高回退提醒：回退超 50% 输出极简提示并写入校对记录",
        rc_f3 == 0 and "[高回退提示]" in o_f3 and "高回退提示" in audit_rb.read_text(encoding="utf-8"),
    )

    # 36) P9.5 一键总检入口 gatecheck.py：正向 6 项全过 & 单项缺陷（残留半角引号）即硬阻断
    rc_gc_ok, o_gc_ok = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_rev_ok), str(docx_p1),
        "--original", str(fic_orig),
        "--min-chars", "200",
    ])
    fic_bad_q = tmp / "fic_bad_quote.md"
    fic_bad_q.write_text(
        fic_rev_ok.read_text(encoding="utf-8").replace("尚缺明确标准", '尚缺"明确标准"'),
        encoding="utf-8",
    )
    rc_gc_fail, o_gc_fail = run([
        PY_MAIN, str(SCR / "gatecheck.py"),
        str(fic_bad_q), str(docx_p1),
        "--original", str(fic_orig),
        "--min-chars", "200",
    ])
    check(
        "P9.5 gatecheck.py 一键 6 项串联总检：正向全绿且单项缺陷即硬阻断",
        rc_gc_ok == 0 and "全部 6 项机械门控通过" in o_gc_ok
        and rc_gc_fail != 0 and "[FAIL] 5. 中文引号核查" in o_gc_fail,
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
