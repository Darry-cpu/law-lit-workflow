# -*- coding: utf-8 -*-
"""law-lit-workflow 小白一键环境医生与全套安装器（兼容 Windows / macOS / Linux）。

让任何新电脑一条命令即可把「写作核心依赖 + 知网自动检索 cnki-mcp + 知网自动下载 cnki-dl」全部打通：
1. 检查 Python 版本（核心脚本 >= 3.10；全自动知网 MCP 推荐 >= 3.11 / 3.12）；
2. 检查并一键安装必选核心依赖（pypdf / python-docx / lxml / markitdown[pdf]）与推荐看图库（pypdfium2）；
3. 自动调用 scripts/setup_cnki_mcp.py 在独立隔离环境（~/.law-lit-workflow/cnki-venv，无需 uv）安装
   cnki-mcp 与 cnki-dl，自动打好「登录防自锁 + 复用桌面 Edge/Chrome（省 139 MB 内核）」全套补丁，
   初始化默认档案并自动合并写入本机 AI 客户端 MCP 配置（不覆盖已有自定义配置）；
4. 自动探测 Office PDF 转换器（WPS / Word / LibreOffice）；
5. 安装后自动调用 tests/skilltest.py 一键验收全绿。

用法::

    python scripts/setup_env.py                  # 只读环境体检（不修改系统）
    python scripts/setup_env.py --install        # 一键装齐核心依赖 + 知网 MCP（自动打补丁+注册）并跑自检
    python scripts/setup_env.py --install --no-cnki  # 仅装核心写作依赖（跳过知网 MCP）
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
SCRIPTS_DIR = SKILL_ROOT / "scripts"
SKILLTEST = SKILL_ROOT / "tests" / "skilltest.py"
DL_DIR = SCRIPTS_DIR / "cnki_downloader"
SETUP_CNKI_MCP = SCRIPTS_DIR / "setup_cnki_mcp.py"
TSINGHUA_PYPI = "https://pypi.tuna.tsinghua.edu.cn/simple"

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
    if str(DL_DIR) not in sys.path:
        sys.path.insert(0, str(DL_DIR))
    try:
        import download as dl  # type: ignore

        return dl.detect_desktop_browsers()
    except Exception:  # noqa: BLE001
        return {}


def load_cnki_setup_module():
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import setup_cnki_mcp as scm  # type: ignore

        return scm
    except Exception:  # noqa: BLE001
        return None


def pip_install(specs: list[str], index_url: str | None = None) -> bool:
    unique_specs = list(dict.fromkeys(specs))
    base_cmd = [sys.executable, "-m", "pip", "install", *unique_specs]
    if index_url:
        cmd = [*base_cmd, "-i", index_url]
        print(f"\n执行安装：{' '.join(cmd)}", flush=True)
        return subprocess.run(cmd).returncode == 0

    print(f"\n执行安装：{' '.join(base_cmd)}", flush=True)
    if subprocess.run(base_cmd).returncode == 0:
        return True
    print(f"默认 PyPI 源受阻，自动切换清华镜像重试：{TSINGHUA_PYPI}", flush=True)
    return subprocess.run([*base_cmd, "-i", TSINGHUA_PYPI]).returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser(description="law-lit-workflow 小白一键环境体检与全套安装器")
    ap.add_argument("--install", action="store_true", help="一键安装缺失核心依赖 + 开通知网 MCP（cnki-mcp/cnki-dl）并运行自检")
    ap.add_argument("--no-cnki", action="store_true", help="配合 --install，仅安装核心写作依赖、跳过知网 MCP 自动安装")
    ap.add_argument("--no-taiwan", action="store_true", help="配合 --install，跳过台湾法源 MCP（taiwan-law）注册；默认会注册并启用")
    ap.add_argument("--force-overwrite-mcp", action="store_true", help="配合 --install，覆盖客户端已有的同名 MCP 条目")
    ap.add_argument("--install-chromium", action="store_true", help="强制下载 Playwright 内置 Chromium 内核（有 Edge/Chrome 时一般无需此项）")
    ap.add_argument("--index-url", default=None, help="自定义 pip 镜像源（失败时默认自动回退清华源）")
    ap.add_argument("--no-self-test", action="store_true", help="安装后不自动运行 skilltest.py")
    args = ap.parse_args()

    print("=" * 72)
    print("law-lit-workflow 环境医生（零基础新电脑开箱检查）")
    print("=" * 72)

    # 1) Python 版本
    ver = sys.version_info
    py_ok = (ver.major, ver.minor) >= (3, 10)
    print(f"[{'PASS' if py_ok else 'FAIL'}] Python 版本：{ver.major}.{ver.minor}.{ver.micro}（核心脚本 >= 3.10；知网 MCP 推荐 >= 3.11）")
    print(f"       当前解释器：{sys.executable}")
    if not py_ok:
        print("\n请先安装 Python 3.11 及以上版本（推荐 Python 3.12），再重新运行本脚本。")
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

    # 4) 桌面浏览器与知网自动检索/下载 MCP
    desktop_browsers = detect_desktop_browsers_safe()
    scm = load_cnki_setup_module()
    cnki_pkgs = scm.find_cnki_mcp_package_dirs() if scm else []
    cnki_regs = scm.find_existing_cnki_registrations() if scm else {"cnki-mcp": [], "cnki-dl": [], "taiwan-law": []}

    print("\n-- 知网自动检索 + 自动下载 MCP（cnki-mcp + cnki-dl，免 uv 一键开通）--")
    if desktop_browsers:
        names = ", ".join(desktop_browsers)
        print(f"  [PASS] 本机桌面浏览器：{names}（cnki-mcp 与下载器均可直接复用，免下 139 MB 内置 Chromium）")
    else:
        print("  [INFO] 未探测到桌面 Edge/Chrome（安装知网 MCP 时将自动补装 Playwright Chromium）")

    if cnki_pkgs:
        print(f"  [PASS] cnki-mcp 程序包：已安装（{len(cnki_pkgs)} 处）")
    else:
        print("  [MISS] cnki-mcp 程序包：尚未安装（运行 --install 将在独立 venv 中免 uv 一键安装并自动打补丁）")

    if cnki_regs["cnki-mcp"] and cnki_regs["cnki-dl"]:
        print("  [PASS] 客户端 MCP 注册：cnki-mcp 与 cnki-dl 均已登记")
    else:
        missing_mcp = [k for k in ("cnki-mcp", "cnki-dl") if not cnki_regs[k]]
        print(f"  [INFO] 客户端 MCP 注册：待登记 {', '.join(missing_mcp)}（运行 --install 自动合并写入客户端配置）")

    tw_regs = cnki_regs.get("taiwan-law", [])
    if tw_regs:
        print(f"  [PASS] 台湾法源 MCP（taiwan-law，第三方公共远程服务）：已登记于 {len(tw_regs)} 处配置")
    else:
        print("  [INFO] 台湾法源 MCP（taiwan-law，第三方公共远程服务 legaltech.org.tw，默认组件）：待登记（--install 默认注册，--no-taiwan 可跳过）")

    # 5) Office / PDF 转换器
    office = detect_office_renderer()
    print("\n-- Office PDF 转换器（用于 P9.5 逐页看图验收）--")
    print(f"  [{'PASS' if office else 'INFO'}] docx→PDF 转换器：{', '.join(office) if office else '未检测到 WPS/Word/LibreOffice（可用手工另存 PDF 替代）'}")

    # 6) 按需执行一键安装（核心依赖 + 知网 MCP）
    if args.install:
        to_install = [*missing_req_specs, *missing_rec_specs]
        if to_install:
            if not pip_install(to_install, index_url=args.index_url):
                print("\n✗ 核心依赖安装失败，请检查网络连接。", file=sys.stderr)
                return 1
        else:
            print("\n所有必选与推荐核心 Python 依赖均已就位。")

        if not args.no_cnki and SETUP_CNKI_MCP.is_file():
            print("\n" + "-" * 72)
            print("正在一键开通知网 MCP（cnki-mcp 自动检索 + cnki-dl 自动下载）...")
            print("-" * 72)
            if cnki_pkgs and cnki_regs["cnki-mcp"] and cnki_regs["cnki-dl"]:
                # 本机已有完整配置：仅确保防自锁与桌面浏览器补丁已打齐，绝不覆盖用户现成配置
                cmd = [sys.executable, str(SETUP_CNKI_MCP), "--patch"]
            else:
                # 统一传 --no-taiwan，将 taiwan-law 注册收口至下方唯一入口（避免重复注册与 --no-taiwan 失效）
                cmd = [sys.executable, str(SETUP_CNKI_MCP), "--install", "--register-mcp", "--no-taiwan"]
                if args.force_overwrite_mcp:
                    cmd += ["--force-overwrite-mcp"]
                if args.index_url:
                    cmd += ["--index-url", args.index_url]
                if args.install_chromium:
                    cmd += ["--install-chromium"]
            rc_cnki = subprocess.run(cmd).returncode
            if rc_cnki != 0:
                print(
                    "\n⚠ 知网 MCP 自动开通未全部完成（可能受网络或 Python < 3.11 限制），"
                    "但不影响核心写作功能。你可随时单独重跑：\n"
                    f'  "{sys.executable}" "{SETUP_CNKI_MCP}" --install --register-mcp\n'
                    "  或先走免 MCP 降级通路（浏览器导出知网 TXT/CSV + scripts/journal_filter.py）。"
                )

        # 台湾法源 MCP：**默认组件**，随安装注册并启用（远程服务、免密钥，无需登录）
        if not args.no_taiwan and SETUP_CNKI_MCP.is_file():
            print("\n" + "-" * 72)
            print("正在注册台湾法源 MCP（taiwan-law：释字/宪判字、法规条文、裁判检索）...")
            print("-" * 72)
            rc_tw = subprocess.run(
                [sys.executable, str(SETUP_CNKI_MCP), "--register-taiwan"]
                + (["--force-overwrite-mcp"] if args.force_overwrite_mcp else [])
            ).returncode
            if rc_tw != 0:
                print(
                    "\n⚠ 台湾法源 MCP 未能全部自动写入（可能配置格式特殊或含注释）。"
                    "它不影响大陆知网主线；可按上面打印的 JSON/TOML 片段手工加入，"
                    "或在客户端的 MCP 设置里手动添加一个远程服务（URL：https://legaltech.org.tw/mcp）。"
                )

    # 7) 复查核心依赖
    still_missing = [spec for mod, spec, _ in REQUIRED_PKGS if not can_import(mod)]
    if still_missing:
        print("\n结论：缺少必选依赖，请一键运行以下命令补齐（含知网 MCP 同步开通）：")
        print(f'  "{sys.executable}" "{Path(__file__).resolve()}" --install')
        return 1

    print("\n" + "=" * 72)
    if cnki_pkgs or (args.install and not args.no_cnki):
        print("✓ 核心写作环境与知网 MCP 工具链已就绪！新电脑重启客户端即可直接开跑 law-lit-workflow。")
    else:
        print("✓ 核心写作环境已就绪！如需开通【知网自动检索 + 自动下载 MCP】，运行一条命令即可：")
        print(f'  "{sys.executable}" "{Path(__file__).resolve()}" --install')
    print("=" * 72)

    if args.install and not args.no_self_test and SKILLTEST.is_file():
        print("\n正在自动运行离线全量自检套件...")
        r = subprocess.run([sys.executable, str(SKILLTEST)])
        return r.returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
