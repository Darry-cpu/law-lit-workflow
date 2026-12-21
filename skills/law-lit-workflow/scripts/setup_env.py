# -*- coding: utf-8 -*-
"""law-lit-workflow 小白一键环境医生与安装引导器（兼容 Windows / macOS / Linux）。

让任何新电脑零门槛上手：
1. 检查 Python 版本（要求 >= 3.10）；
2. 检查并按需一键安装必选依赖（pypdf / python-docx / lxml / markitdown[pdf]）与推荐出图库（pypdfium2）；
3. 自动探测桌面现有浏览器（Edge / Chrome / Firefox），有桌面 Edge/Chrome 时明示免下 139 MB Playwright 内核；
4. 自动探测 WPS / LibreOffice（用于 PDF 渲染验收）与可选知网 MCP（未装时不报错，直接提示免配置开跑路径）；
5. 安装后自动调用 tests/skilltest.py 一键验收全绿。

用法::

    python scripts/setup_env.py                      # 只读环境体检（不修改系统）
    python scripts/setup_env.py --install            # 一键安装核心依赖并自动跑完自检
    python scripts/setup_env.py --install-downloader # 额外安装 playwright 批量下载依赖
"""
from __future__ import annotations

import argparse
import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SKILLTEST = SKILL_ROOT / "tests" / "skilltest.py"
DL_DIR = SKILL_ROOT / "scripts" / "cnki_downloader"

REQUIRED_PKGS = [
    ("pypdf", "pypdf>=4.0", "P3.5 印刷页码锚点映射"),
    ("docx", "python-docx>=1.1", "P9 原生页下注 Word 生成与 P9.5 校验"),
    ("lxml", "lxml>=4.9", "Word OOXML 与三线表处理"),
    ("markitdown", "markitdown[pdf]>=0.1.0", "P3 PDF/Office 转 Markdown"),
    ("pdfminer", "markitdown[pdf]>=0.1.0", "markitdown PDF 解析引擎（[pdf] extras）"),
]

RECOMMENDED_PKGS = [
    ("pypdfium2", "pypdfium2>=4.0", "P9.5 PDF 转图片逐页看图验收"),
]

OPTIONAL_DOWNLOADER_PKGS = [
    ("playwright", "playwright>=1.40", "P2 随附批量下载器（可选，可复用桌面 Edge/Chrome）"),
]


def can_import(mod_name: str) -> bool:
    try:
        importlib.import_module(mod_name)
        return True
    except Exception:  # noqa: BLE001
        return False


def detect_office_renderer() -> list[str]:
    found: list[str] = []
    if shutil.which("soffice") or os.environ.get("MIMO_SOFFICE"):
        found.append("LibreOffice (soffice)")
    if sys.platform == "win32":
        try:
            import winreg

            for prog_id, label in (("KWPS.Application", "WPS Office"), ("Word.Application", "Microsoft Word")):
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id):
                        found.append(label)
                except OSError:
                    continue
        except Exception:  # noqa: BLE001
            pass
    return found


def detect_desktop_browsers_safe() -> dict[str, Path]:
    sys.path.insert(0, str(DL_DIR))
    try:
        import download as dl  # type: ignore

        return dl.detect_desktop_browsers()
    except Exception:  # noqa: BLE001
        return {}


def pip_install(specs: list[str]) -> bool:
    unique_specs = list(dict.fromkeys(specs))
    cmd = [sys.executable, "-m", "pip", "install", *unique_specs]
    print(f"\n执行安装：{' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd)
    return r.returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser(description="law-lit-workflow 小白一键环境检测与安装器")
    ap.add_argument("--install", action="store_true", help="自动安装缺失的必选核心依赖与推荐出图库，并运行自检")
    ap.add_argument(
        "--install-downloader",
        action="store_true",
        help="额外安装 playwright 批量下载依赖（仅在无桌面 Edge/Chrome 时才下载内置 Chromium）",
    )
    ap.add_argument("--no-self-test", action="store_true", help="安装后不自动运行 skilltest.py")
    args = ap.parse_args()

    print("=" * 72)
    print("law-lit-workflow 环境医生（零基础新电脑开箱检查）")
    print("=" * 72)

    # 1) Python 版本
    ver = sys.version_info
    py_ok = (ver.major, ver.minor) >= (3, 10)
    print(f"[{'PASS' if py_ok else 'FAIL'}] Python 版本：{ver.major}.{ver.minor}.{ver.micro}（要求 >= 3.10）")
    print(f"       当前解释器：{sys.executable}")
    if not py_ok:
        print("\n请先安装 Python 3.10 及以上版本（推荐 Python 3.12），再重新运行本脚本。")
        return 1

    # 2) 必选核心依赖
    missing_req_specs: list[str] = []
    print("\n-- 必选核心依赖（P3–P9.5 全流程必需）--")
    for mod, spec, desc in REQUIRED_PKGS:
        ok = can_import(mod)
        print(f"  [{'PASS' if ok else 'MISS'}] {mod:<12} ({spec}) -> {desc}")
        if not ok:
            missing_req_specs.append(spec)

    # 3) 推荐出图依赖
    missing_rec_specs: list[str] = []
    print("\n-- 推荐渲染看图依赖（P9.5 视觉验收）--")
    for mod, spec, desc in RECOMMENDED_PKGS:
        ok = can_import(mod)
        print(f"  [{'PASS' if ok else 'INFO'}] {mod:<12} ({spec}) -> {desc}")
        if not ok:
            missing_rec_specs.append(spec)

    # 4) 桌面浏览器与可选下载器
    desktop_browsers = detect_desktop_browsers_safe()
    pw_ok = can_import("playwright")
    print("\n-- 桌面浏览器与知网下载器（可选，不锁死内置内核）--")
    if desktop_browsers:
        names = ", ".join(f"{k}" for k in desktop_browsers)
        print(f"  [PASS] 已探测到本机桌面浏览器：{names}")
        print("         提示：下载器可直接复用本机 Edge/Chrome（--browser msedge / chrome），无需白下 139 MB 内置 Chromium！")
    else:
        print("  [INFO] 未探测到桌面 Edge/Chrome，如需自动下载可安装 playwright 并执行 playwright install chromium")
    print(f"  [{'PASS' if pw_ok else 'INFO'}] playwright   (可选；未装时可直接用浏览器手动下载 PDF 归入任务子目录)")

    # 5) Office / PDF 转换器与可选 MCP
    office = detect_office_renderer()
    has_uv = shutil.which("uv") is not None
    has_cnki_mcp = shutil.which("cnki-mcp") is not None
    print("\n-- Office 渲染与知网 MCP（均为可选增强，缺失不阻塞使用）--")
    print(f"  [{'PASS' if office else 'INFO'}] docx→PDF 转换器：{', '.join(office) if office else '未检测到 WPS/Word/LibreOffice（可用手工另存 PDF 替代）'}")
    if has_cnki_mcp:
        print("  [PASS] 知网检索 MCP（cnki-mcp）：已安装（支持全自动 P1 检索）")
    else:
        print("  [INFO] 知网检索 MCP（cnki-mcp）：未安装（uv=" + ("已装" if has_uv else "未装") + "）")
        print("         ▶ 小白可直接走【免配置标准模式】：在浏览器搜知网 → 导出 TXT/RefWorks 或 CSV →")
        print("           用本技能 scripts/journal_filter.py 一键过三体系核心期刊白名单，后面 P2–P9.5 全自动！")

    # 6) 按需执行自动安装
    to_install: list[str] = []
    if args.install:
        to_install.extend(missing_req_specs)
        to_install.extend(missing_rec_specs)
    if args.install_downloader:
        if not pw_ok:
            to_install.extend(spec for _, spec, _ in OPTIONAL_DOWNLOADER_PKGS)

    if to_install:
        if not pip_install(to_install):
            print("\n✗ pip 安装失败，请检查网络连接或镜像源（可加 -i https://pypi.tuna.tsinghua.edu.cn/simple）。", file=sys.stderr)
            return 1
        # 仅当明确要求装下载器且本机没有任何桌面 Edge/Chrome 时，才下载 Playwright Chromium 内核
        if args.install_downloader and not ("msedge" in desktop_browsers or "chrome" in desktop_browsers):
            print("\n本机未检测到桌面 Edge/Chrome，正在为 playwright 安装 Chromium 内核...")
            subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"])
    elif args.install:
        print("\n所有必选与推荐 Python 依赖均已就位，无需重复安装。")

    # 7) 复查或给出下一步指引
    still_missing = [spec for mod, spec, _ in REQUIRED_PKGS if not can_import(mod)]
    if still_missing:
        print("\n结论：缺少必选依赖，请一键运行以下命令补齐：")
        print(f'  "{sys.executable}" "{Path(__file__).resolve()}" --install')
        return 1

    print("\n" + "=" * 72)
    print("✓ 核心运行环境已就绪！任何新电脑现在即可直接开跑 law-lit-workflow。")
    print("=" * 72)

    if args.install and not args.no_self_test and SKILLTEST.is_file():
        print("\n正在自动运行离线全量自检套件...")
        r = subprocess.run([sys.executable, str(SKILLTEST)])
        return r.returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
