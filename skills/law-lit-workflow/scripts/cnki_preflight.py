# -*- coding: utf-8 -*-
"""知网工具链体检与复位（cnki-mcp 检索 + cnki-dl 下载）。

核心体检项：
1. 浏览器档案与 Cookies 登录态是否存在；档案根目录 `lockfile` 是否正被占用；
2. 检索服务（cnki-mcp）是否存在多个并存实例互抢同一 Chromium 档案单例锁（复发超时的主因）；
   同时检查本机安装的 `cnki_mcp` 是否仍包含 `auth.ensure_login()` 无头预检；
3. 是否存在不属于任何活服务链的孤儿浏览器；
4. 是否存在重复的 `cnki-dl`（兼容 `cnki-downloader` 与 `cnki_downloader`）服务实例；
5. Playwright Chromium 浏览器目录与下载临时目录残留。

注意：单实例待命且当前无浏览器进程（例如刚启动尚未 login，或刚按 P1→P2 协议执行 logout
释放档案准备下载）属于**正常待命状态**，不计为故障。

用法：
    python cnki_preflight.py                # 只读体检
    python cnki_preflight.py --fix          # 清僵尸：孤儿浏览器 + 重复服务实例 + 临时目录
    python cnki_preflight.py --restart-mcp  # 连当前活着的 cnki-mcp 服务链一起结束（随后须在客户端重载）
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CNKI_PROFILE_ROOT = Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))
CNKI_PROFILE = CNKI_PROFILE_ROOT / "profiles" / "default"
COOKIES = CNKI_PROFILE / "Default" / "Network" / "Cookies"
LOCKFILE = CNKI_PROFILE / "lockfile"
TEMP_PREFIX = "cnki_dl_"


def _browser_candidates() -> list[Path]:
    cands: list[Path] = []
    env_p = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_p:
        cands.append(Path(env_p))
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        cands.append(Path(local_app) / "ms-playwright")
    cands.append(Path.home() / "AppData" / "Local" / "ms-playwright")
    for drv in "CDEFG":
        cands.append(Path(f"{drv}:/ms-playwright"))
    return cands


PS_LIST = (
    "Get-CimInstance Win32_Process | "
    "Where-Object { $_.Name -match 'chrome|msedge|python|node|cnki-mcp' } | "
    "Select-Object ProcessId,ParentProcessId,Name,CreationDate,CommandLine | ConvertTo-Json -Compress"
)


def format_wmi_date(val: str) -> str:
    """将 PowerShell ConvertTo-Json 的 /Date(1796972995360)/ 转为可读本地时间。"""
    if not val:
        return "未知"
    m = re.search(r"/Date\((\d+)\)/", str(val))
    if m:
        ts = int(m.group(1)) / 1000.0
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    return str(val)


def wmi_sort_key(val: str) -> int:
    m = re.search(r"/Date\((\d+)\)/", str(val or ""))
    if m:
        return int(m.group(1))
    return 0


def load_processes() -> list[dict]:
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_LIST],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
        )
        raw = (out.stdout or "").strip()
        if not raw:
            return []
        data = json.loads(raw)
        return [data] if isinstance(data, dict) else data
    except Exception:  # noqa: BLE001
        return []


def classify(procs: list[dict]) -> dict:
    by_pid = {int(p["ProcessId"]): p for p in procs if p.get("ProcessId")}

    def cmd(p: dict) -> str:
        return (p.get("CommandLine") or "").lower()

    servers = {pid for pid, p in by_pid.items() if "cnki-mcp" in cmd(p) and "serve" in cmd(p)}
    drivers = {pid for pid, p in by_pid.items() if "node.exe" in cmd(p) and "run-driver" in cmd(p)}
    chrome_main = {
        pid
        for pid, p in by_pid.items()
        if ("chrome.exe" in cmd(p) or "msedge.exe" in cmd(p))
        and ".cnki-mcp" in cmd(p)
        and "--type=" not in cmd(p)
    }

    def belongs_to_live_chain(pid: int) -> bool:
        seen: set[int] = set()
        cur = pid
        while cur and cur not in seen:
            seen.add(cur)
            if cur in servers or cur in drivers:
                return True
            parent = by_pid.get(cur, {}).get("ParentProcessId")
            cur = int(parent) if parent else 0
        return False

    orphans = [pid for pid in chrome_main if not belongs_to_live_chain(pid)]
    live_chrome = [pid for pid in chrome_main if belongs_to_live_chain(pid)]

    # 同时兼容 cnki-downloader（连字符）与 cnki_downloader（随包目录名下划线）
    dl_servers = [
        pid
        for pid, p in by_pid.items()
        if "server.py" in cmd(p) and ("cnki-downloader" in cmd(p) or "cnki_downloader" in cmd(p))
    ]
    dl_sorted = sorted(dl_servers, key=lambda pid: wmi_sort_key(str(by_pid[pid].get("CreationDate") or "")))
    dl_dup = dl_sorted[:-1] if len(dl_sorted) > 1 else []

    def root_of(pid: int) -> int:
        cur = pid
        seen: set[int] = set()
        while cur and cur not in seen:
            seen.add(cur)
            parent = by_pid.get(cur, {}).get("ParentProcessId")
            parent = int(parent) if parent else 0
            if parent in servers:
                cur = parent
                continue
            break
        return cur

    roots: dict[int, list[int]] = {}
    for pid in servers:
        roots.setdefault(root_of(pid), []).append(pid)
    inst = [
        {
            "root": r,
            "members": sorted(m),
            "created_raw": str(by_pid[r].get("CreationDate") or ""),
            "created": format_wmi_date(str(by_pid[r].get("CreationDate") or "")),
        }
        for r, m in roots.items()
    ]
    inst.sort(key=lambda d: wmi_sort_key(d["created_raw"]))
    mcp_dup = [d["root"] for d in inst[:-1]] if len(inst) > 1 else []

    return {
        "by_pid": by_pid,
        "servers": sorted(servers),
        "drivers": sorted(drivers),
        "chrome_main": sorted(chrome_main),
        "live_chrome": sorted(live_chrome),
        "orphans": sorted(orphans),
        "dl_servers": sorted(dl_servers),
        "dl_dup": sorted(dl_dup),
        "instances": inst,
        "mcp_dup": mcp_dup,
    }


def check_cnki_mcp_patch() -> str:
    """探测本机安装的 cnki-mcp 补丁状态（同时检查独立 venv / uv / MiMoCode 路径）。"""
    appdata = os.environ.get("APPDATA")
    venv_root = Path(os.environ.get("CNKI_MCP_VENV") or (Path.home() / ".law-lit-workflow" / "cnki-venv"))
    candidates: list[Path] = [
        venv_root / "Lib" / "site-packages" / "cnki_mcp" / "server" / "tool_registry.py",
    ]
    if (venv_root / "lib").is_dir():
        candidates.extend((venv_root / "lib").glob("python*/site-packages/cnki_mcp/server/tool_registry.py"))
    if appdata:
        candidates.append(
            Path(appdata) / "uv" / "tools" / "cnki-mcp" / "Lib" / "site-packages"
            / "cnki_mcp" / "server" / "tool_registry.py"
        )
    candidates.append(
        Path.home() / ".local" / "share" / "mimocode" / "mcp-servers"
        / "cnki-mcp" / "src" / "cnki_mcp" / "server" / "tool_registry.py"
    )
    for tr in candidates:
        if tr.is_file():
            txt = tr.read_text(encoding="utf-8", errors="replace")
            m_login = re.search(r"def\s+login\b.*?(?=\n\s*(?:@|def\s)|\Z)", txt, re.S)
            login_body = m_login.group(0) if m_login else txt
            uncommented = "\n".join(
                ln for ln in login_body.splitlines() if not ln.lstrip().startswith("#")
            )
            if "ensure_login" in uncommented:
                return f"未打补丁（{tr} 仍含 ensure_login 无头预检；请运行 python scripts/setup_cnki_mcp.py --patch 一键修复）"
            if "state.profile" in uncommented:
                return f"补丁有变量笔误（{tr} 仍返回 state.profile；请运行 python scripts/setup_cnki_mcp.py --patch 一键修复）"
            rt = tr.parent.parent / "core" / "runtime.py"
            has_desk_patch = rt.is_file() and "[law-lit-workflow]" in rt.read_text(encoding="utf-8", errors="replace")
            desk_note = "；已支持桌面 Edge/Chrome 回退" if has_desk_patch else "（可运行 setup_cnki_mcp.py --patch 附加桌面 Edge/Chrome 回退）"
            return f"已打补丁（{tr.parent.name}/tool_registry.py 已移除 login 无头预检{desk_note}）"
    return "未定位到 cnki_mcp 源码路径（可运行 python scripts/setup_cnki_mcp.py --install --register-mcp 一键开通）"


def detect_desktop_browsers_safe() -> dict[str, Path]:
    dl_dir = Path(__file__).resolve().parent / "cnki_downloader"
    if str(dl_dir) not in sys.path:
        sys.path.insert(0, str(dl_dir))
    try:
        import download as dl  # type: ignore

        return dl.detect_desktop_browsers()
    except Exception:  # noqa: BLE001
        return {}


def is_lockfile_held() -> bool:
    if not LOCKFILE.exists():
        return False
    try:
        # Windows 下若 Chromium 正持有 lockfile，独占重命名/打开将抛 PermissionError
        with open(LOCKFILE, "r+b"):
            return False
    except OSError:
        return True


def kill(pid: int) -> bool:
    try:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            capture_output=True, text=True, timeout=30,
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def temp_residue() -> list[Path]:
    try:
        return [p for p in Path(tempfile.gettempdir()).glob(TEMP_PREFIX + "*") if p.is_dir()]
    except OSError:
        return []


def pick_browser_dir() -> Path | None:
    for base in _browser_candidates():
        try:
            if base.is_dir() and any(base.glob("chromium-*")):
                return base
        except OSError:
            continue
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="知网工具链体检与复位")
    ap.add_argument("--fix", action="store_true", help="清僵尸：孤儿浏览器、重复的检索/下载实例、临时目录")
    ap.add_argument("--restart-mcp", action="store_true", help="额外结束活着的 cnki-mcp 服务链（随后须在客户端重载）")
    args = ap.parse_args()

    info = classify(load_processes())
    issues = 0

    print("== 1. 档案与单例锁 ==")
    if CNKI_PROFILE.exists():
        print(f"  档案目录：{CNKI_PROFILE}")
    else:
        print(f"  ✗ 缺失：{CNKI_PROFILE}（尚未执行过首次 login）")
        issues += 1
    if COOKIES.exists():
        mt = datetime.datetime.fromtimestamp(COOKIES.stat().st_mtime)
        print(f"  Cookies 最后写入：{mt:%Y-%m-%d %H:%M:%S}")
    else:
        print("  ✗ Cookies 未找到，登录态可能缺失")
        issues += 1
    locked = is_lockfile_held()
    print(f"  Chromium 档案锁（lockfile）：{'占用中（检索浏览器运行中，下载前须先 logout）' if locked else '空闲（可直接原档案下载）'}")

    print("== 2. 检索服务（cnki-mcp）==")
    print(f"  补丁状态：{check_cnki_mcp_patch()}")
    if info["servers"]:
        insts = info["instances"]
        print(f"  实例 {len(insts)} 个；Playwright 驱动进程：{info['drivers'] or '无'}")
        for d in insts:
            print(f"    root={d['root']} 进程={d['members']} 启动时间={d['created']}")
        if len(insts) > 1:
            issues += 1
            print(f"  ⚠ 存在 {len(insts)} 个并存实例（多余 {len(info['mcp_dup'])} 个）：多实例互抢档案单例锁会导致连续超时")
        if info["live_chrome"]:
            print(f"  活链浏览器主进程：{info['live_chrome']}（--fix 不会误杀）")
        else:
            print("  ℹ 当前无活跃检索浏览器（刚启动待命或已 logout 释放档案；若刚调 login 却超时，请检查上方补丁与多实例）")
    else:
        print("  ℹ 当前未检测到运行中的 cnki-mcp 服务进程（按需懒加载或尚未调用）")

    print("== 3. 孤儿浏览器 ==")
    if not info["orphans"]:
        print("  无")
    else:
        issues += 1
        print(f"  ⚠ {len(info['orphans'])} 个：{info['orphans']}（不属于任何活服务链，可由 --fix 清理）")

    print("== 4. 重复的 cnki-dl 服务 ==")
    if not info["dl_servers"]:
        print("  当前无运行中的 server.py")
    else:
        print(f"  共 {len(info['dl_servers'])} 个 server.py；保留最新 1 个，多余 {len(info['dl_dup'])} 个")
    if info["dl_dup"]:
        issues += 1
        print(f"  多余 PID：{info['dl_dup']}")

    print("== 5. 下载与检索用浏览器 ==")
    browser = pick_browser_dir()
    desktop_b = detect_desktop_browsers_safe()
    has_desk_chromium = ("msedge" in desktop_b) or ("chrome" in desktop_b)
    if browser:
        print(f"  ✓ Playwright 内置：{browser}")
    if desktop_b:
        print(f"  ✓ 桌面现有浏览器：{', '.join(desktop_b)}")
    if not browser and not has_desk_chromium:
        print("  ✗ 未找到 Playwright Chromium 或桌面 Edge/Chrome，请安装浏览器或运行 playwright install chromium")
        issues += 1

    print("== 6. 下载临时目录 ==")
    res = temp_residue()
    print(f"  {'无残留' if not res else f'ℹ 检测到 {len(res)} 个历史临时目录（不影响主档案运行，可由 --fix 尝试清理）'}")

    if args.fix or args.restart_mcp:
        print("\n== 执行清理 ==")
        if args.fix:
            n = sum(1 for pid in info["orphans"] + info["dl_dup"] + info["mcp_dup"] if kill(pid))
            print(f"  已清僵尸进程 {n} 个（孤儿浏览器／重复下载服务／多余检索实例）")
            import stat

            def _force_rm(func, fpath, _exc):
                try:
                    os.chmod(fpath, stat.S_IWRITE)
                    func(fpath)
                except OSError:
                    pass

            removed_dirs = 0
            for p in res:
                shutil.rmtree(p, onerror=_force_rm)
                if not p.exists():
                    removed_dirs += 1
            if res:
                print(f"  已清临时目录 {removed_dirs}/{len(res)} 个")
            issues = 0
        if args.restart_mcp:
            targets = info["servers"] + info["drivers"] + info["live_chrome"]
            n = sum(1 for pid in targets if kill(pid))
            print(f"  已结束检索服务链 {n} 个进程")
            print("  下一步：在客户端重载 cnki-mcp 服务器，再按需探路或 login。")
            issues = 0

    print()
    if issues == 0:
        print("结论：链路正常。")
    else:
        print("结论：发现上述可清理项或缺失项。可运行 `--fix` 清理僵尸进程与临时目录。")
    return 0 if issues == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
