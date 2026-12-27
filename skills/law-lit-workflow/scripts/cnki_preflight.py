# -*- coding: utf-8 -*-
"""知网工具链体检与复位（兼容 cnki-mcp + cnki-dl 与独立一体化 cnki-search-dl-mcp）。

核心体检项：
1. 浏览器档案与 Cookies 登录态是否存在（动态读取 profiles/config.json 并兼容 CNKI_CDP_URL）；
   档案单例锁（lockfile / SingletonLock / Cookies）是否正被占用；
2. 检索服务（cnki-mcp / cnki-search-dl-mcp）是否存在多个并存实例互抢同一档案单例锁；
   同时检查本机安装的 `cnki_mcp` 是否仍包含 `auth.ensure_login()` 无头预检；
3. 是否存在不属于任何活服务链的孤儿浏览器（支持 Windows 与 macOS/Linux）；
4. 是否存在重复的 `cnki-dl` 服务实例；
5. Playwright Chromium 浏览器目录（精确修订号匹配）、桌面现有浏览器、下载临时目录与今日下载尝试计数。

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
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

TEMP_PREFIX = "cnki_dl_"


def _load_dl_module():
    dl_dir = Path(__file__).resolve().parent / "cnki_downloader"
    if str(dl_dir) not in sys.path:
        sys.path.insert(0, str(dl_dir))
    try:
        import download as dl  # type: ignore

        return dl
    except Exception:  # noqa: BLE001
        return None


def _get_cnki_home() -> Path:
    return Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))


def _get_profile_dir() -> Path:
    dl = _load_dl_module()
    if dl is not None and hasattr(dl, "resolve_profile_dir"):
        try:
            return dl.resolve_profile_dir()
        except Exception:  # noqa: BLE001
            pass
    return _get_cnki_home() / "profiles" / "default"


PS_LIST = (
    "Get-CimInstance Win32_Process | "
    "Where-Object { $_.Name -match 'chrome|msedge|python|node|cnki-mcp|cnki-search-dl-mcp' } | "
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
    return int(m.group(1)) if m else 0


def _load_posix_processes() -> list[dict]:
    try:
        out = subprocess.run(
            ["ps", "-eo", "pid=,ppid=,args="],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        if out.returncode != 0:
            return []
        procs: list[dict] = []
        for line in (out.stdout or "").splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) < 3:
                continue
            try:
                pid, ppid = int(parts[0]), int(parts[1])
            except ValueError:
                continue
            cmdline = parts[2]
            lower = cmdline.lower()
            if any(tok in lower for tok in ("chrome", "chromium", "msedge", "microsoft edge", "microsoft-edge", "python", "node", "cnki")):
                procs.append(
                    {
                        "ProcessId": pid,
                        "ParentProcessId": ppid,
                        "Name": Path(cmdline.split()[0]).name,
                        "CreationDate": "",
                        "CommandLine": cmdline,
                    }
                )
        return procs
    except Exception:  # noqa: BLE001
        return []


def load_processes() -> list[dict]:
    if sys.platform != "win32":
        return _load_posix_processes()
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_LIST],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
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
    home_marker = str(_get_cnki_home()).lower()

    def cmd(p: dict) -> str:
        return (p.get("CommandLine") or "").lower()

    def _is_unified_server(cmdline: str) -> bool:
        return ("cnki-search-dl-mcp" in cmdline or "cnki_search_dl_mcp" in cmdline) and bool(
            re.search(r"\bserve\b", cmdline)
        )

    def _is_legacy_server(cmdline: str) -> bool:
        if _is_unified_server(cmdline):
            return False
        return ("cnki-mcp" in cmdline or "cnki_mcp" in cmdline) and bool(re.search(r"\bserve\b", cmdline))

    # 严格按服务家族分离统计：不把 cnki-mcp 与 cnki-search-dl-mcp 混为一类，避免 --fix 跨服务误杀
    servers = {pid for pid, p in by_pid.items() if _is_legacy_server(cmd(p))}
    unified_servers = {pid for pid, p in by_pid.items() if _is_unified_server(cmd(p))}
    drivers = {pid for pid, p in by_pid.items() if "node" in cmd(p) and "run-driver" in cmd(p)}
    chrome_main = {
        pid
        for pid, p in by_pid.items()
        if any(b in cmd(p) for b in ("chrome", "chromium", "msedge", "microsoft edge", "microsoft-edge"))
        and bool(home_marker and home_marker in cmd(p))
        and "--type=" not in cmd(p)
    }

    def belongs_to_live_chain(pid: int) -> bool:
        seen: set[int] = set()
        cur = pid
        while cur and cur not in seen:
            seen.add(cur)
            if cur in servers or cur in unified_servers or cur in drivers:
                return True
            parent = by_pid.get(cur, {}).get("ParentProcessId")
            cur = int(parent) if parent else 0
        return False

    orphans = [pid for pid in chrome_main if not belongs_to_live_chain(pid)]
    live_chrome = [pid for pid in chrome_main if belongs_to_live_chain(pid)]

    dl_servers = [
        pid
        for pid, p in by_pid.items()
        if "server.py" in cmd(p) and ("cnki-downloader" in cmd(p) or "cnki_downloader" in cmd(p))
    ]
    dl_sorted = sorted(dl_servers, key=lambda pid: (wmi_sort_key(str(by_pid[pid].get("CreationDate") or "")), pid))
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
    inst.sort(key=lambda d: (wmi_sort_key(d["created_raw"]), d["root"]))
    mcp_dup = [d["root"] for d in inst[:-1]] if len(inst) > 1 else []

    return {
        "by_pid": by_pid,
        "servers": sorted(servers),
        "unified_servers": sorted(unified_servers),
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
            uncommented = "\n".join(ln for ln in login_body.splitlines() if not ln.lstrip().startswith("#"))
            if "ensure_login" in uncommented:
                return f"未打补丁（{tr} 仍含 ensure_login 无头预检；请运行 python scripts/setup_cnki_mcp.py --patch 一键修复）"
            if "state.profile" in uncommented:
                return f"补丁有变量笔误（{tr} 仍返回 state.profile；请运行 python scripts/setup_cnki_mcp.py --patch 一键修复）"
            rt = tr.parent.parent / "core" / "runtime.py"
            has_desk_patch = rt.is_file() and "[law-lit-workflow]" in rt.read_text(encoding="utf-8", errors="replace")
            desk_note = "；已支持桌面 Edge/Chrome 回退" if has_desk_patch else "（可运行 setup_cnki_mcp.py --patch 附加桌面 Edge/Chrome 回退）"
            return f"已打补丁（{tr.parent.name}/tool_registry.py 已移除 login 无头预检{desk_note}）"
    return "未定位到 cnki_mcp 源码路径（可运行 setup_cnki_mcp.py --install --register-mcp 或使用独立 cnki-search-dl-mcp）"


def detect_desktop_browsers_safe() -> dict[str, Path]:
    dl = _load_dl_module()
    if dl is None:
        return {}
    try:
        return dl.detect_desktop_browsers()
    except Exception:  # noqa: BLE001
        return {}


def is_lockfile_held(profile_dir: Path | None = None) -> bool:
    dl = _load_dl_module()
    target = profile_dir or _get_profile_dir()
    if dl is not None and hasattr(dl, "is_profile_in_use"):
        return bool(dl.is_profile_in_use(target))
    lockfile = target / "lockfile"
    if not lockfile.exists():
        return False
    try:
        with open(lockfile, "r+b"):
            return False
    except OSError:
        return True


def kill(pid: int) -> bool:
    try:
        if sys.platform == "win32":
            res = subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, text=True, timeout=30)
            return res.returncode == 0
        os.kill(pid, 15)
        return True
    except Exception:  # noqa: BLE001
        return False


def temp_residue() -> list[Path]:
    try:
        return [p for p in Path(tempfile.gettempdir()).glob(TEMP_PREFIX + "*") if p.is_dir()]
    except OSError:
        return []


def pick_browser_dir() -> Path | None:
    dl = _load_dl_module()
    if dl is not None:
        try:
            return dl.ensure_browser_path()
        except Exception:  # noqa: BLE001
            pass
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="知网工具链体检与复位")
    ap.add_argument("--fix", action="store_true", help="清僵尸：孤儿浏览器、重复的检索/下载实例、临时目录")
    ap.add_argument("--restart-mcp", action="store_true", help="额外结束活着的 cnki-mcp 服务链（随后须在客户端重载）")
    args = ap.parse_args()

    cdp_url = (os.environ.get("CNKI_CDP_URL") or "").strip()
    profile_dir = _get_profile_dir()
    cookies = profile_dir / "Default" / "Network" / "Cookies"
    info = classify(load_processes())
    unfixable_issues = 0
    fixable_issues = 0

    print("== 1. 档案与单例锁 ==")
    if cdp_url:
        print(f"  ✓ 已配置 CDP 直连模式：CNKI_CDP_URL={cdp_url}（复用现有浏览器会话，不依赖本地档案 Cookies）")
    if profile_dir.exists():
        print(f"  档案目录：{profile_dir}")
    else:
        print(f"  {'ℹ' if cdp_url else '✗'} 缺失：{profile_dir}（尚未执行过首次 login）")
        if not cdp_url:
            unfixable_issues += 1
    if cookies.exists():
        mt = datetime.datetime.fromtimestamp(cookies.stat().st_mtime)
        print(f"  Cookies 最后写入：{mt:%Y-%m-%d %H:%M:%S}")
    elif not cdp_url:
        print("  ✗ Cookies 未找到，登录态可能缺失")
        unfixable_issues += 1
    locked = is_lockfile_held(profile_dir)
    print(f"  Chromium 档案锁（lockfile）：{'占用中（检索浏览器运行中，下载前须先 logout）' if locked else '空闲（可直接原档案下载）'}")

    print("== 2. 检索服务（cnki-mcp / cnki-search-dl-mcp）==")
    print(f"  补丁状态：{check_cnki_mcp_patch()}")
    if info["servers"]:
        insts = info["instances"]
        print(f"  实例 {len(insts)} 个；Playwright 驱动进程：{info['drivers'] or '无'}")
        for d in insts:
            print(f"    root={d['root']} 进程={d['members']} 启动时间={d['created']}")
        if len(insts) > 1:
            fixable_issues += 1
            print(f"  ⚠ 存在 {len(insts)} 个并存实例（多余 {len(info['mcp_dup'])} 个）：多实例互抢档案单例锁会导致连续超时")
        if info["live_chrome"]:
            print(f"  活链浏览器主进程：{info['live_chrome']}（--fix 不会误杀）")
        else:
            print("  ℹ 当前无活跃检索浏览器（刚启动待命或已 logout 释放档案；若刚调 login 却超时，请检查上方补丁与多实例）")
    else:
        print("  ℹ 当前未检测到运行中的检索服务进程（按需懒加载或尚未调用）")

    if info["unified_servers"]:
        print(
            f"  ℹ 检测到独立一体化 cnki-search-dl-mcp 进程 {info['unified_servers']}（--fix 不会终止它；"
            "注意客户端配置里建议在「cnki-search-dl」与「cnki-mcp + cnki-dl」间二选一，只留一套入口）"
        )

    print("== 3. 孤儿浏览器 ==")
    if not info["orphans"]:
        print("  无")
    else:
        fixable_issues += 1
        print(f"  ⚠ {len(info['orphans'])} 个：{info['orphans']}（不属于任何活服务链，可由 --fix 清理）")

    print("== 4. 重复的 cnki-dl 服务 ==")
    if not info["dl_servers"]:
        print("  当前无运行中的 server.py")
    else:
        print(f"  共 {len(info['dl_servers'])} 个 server.py；保留最新 1 个，多余 {len(info['dl_dup'])} 个")
    if info["dl_dup"]:
        fixable_issues += 1
        print(f"  多余 PID：{info['dl_dup']}")

    print("== 5. 下载与检索用浏览器 ==")
    browser = pick_browser_dir()
    desktop_b = detect_desktop_browsers_safe()
    has_desk_chromium = ("msedge" in desktop_b) or ("chrome" in desktop_b)
    dl_mod = _load_dl_module()
    if browser:
        print(f"  ✓ Playwright 内置：{browser}")
    elif dl_mod is not None and hasattr(dl_mod, "diagnose_playwright_browsers"):
        pw_diag = dl_mod.diagnose_playwright_browsers()
        if pw_diag.get("mismatched_caches"):
            exp = pw_diag.get("expected_revision") or "未知"
            mis_desc = "; ".join(f"{p} 仅有 {', '.join(revs)}" for p, revs in pw_diag["mismatched_caches"])
            print(
                f"  ⚠ Playwright 缓存版本错位：当前包期望 chromium-{exp}，但 {mis_desc}；"
                "无需按 Playwright 提示重装内核，可直接设 PLAYWRIGHT_BROWSERS_PATH 指向匹配缓存或复用桌面 Edge/Chrome"
            )
    if desktop_b:
        print(f"  ✓ 桌面现有浏览器：{', '.join(desktop_b)}")
    if not browser and not has_desk_chromium and not cdp_url:
        print("  ✗ 未找到 Playwright Chromium 或桌面 Edge/Chrome，请安装浏览器或运行 playwright install chromium")
        unfixable_issues += 1

    print("== 6. 下载临时目录与日频计数 ==")
    res = temp_residue()
    print(f"  {'无残留' if not res else f'ℹ 检测到 {len(res)} 个历史临时目录（不影响主档案运行，可由 --fix 尝试清理）'}")
    dl = _load_dl_module()
    if dl is not None and hasattr(dl, "get_today_quota_usage"):
        today_date, today_used, warn_th, hard_lim = dl.get_today_quota_usage()
        batch_lim = dl.resolve_batch_limit() if hasattr(dl, "resolve_batch_limit") else 500
        print(
            f"  今日（{today_date}）本地下载尝试：{today_used} 次"
            f"（软提醒阈值 {warn_th} 次；单批硬上限 {batch_lim} 篇；单日硬上限 {hard_lim} 次）"
        )

    if args.fix or args.restart_mcp:
        print("\n== 执行清理 ==")
        if args.fix:
            targets = info["orphans"] + info["dl_dup"] + info["mcp_dup"]
            n = sum(1 for pid in targets if kill(pid))
            print(f"  已清僵尸进程 {n}/{len(targets)} 个（孤儿浏览器／重复下载服务／多余检索实例）")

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
            if n == len(targets):
                fixable_issues = 0
        if args.restart_mcp:
            targets = info["servers"] + info["drivers"] + info["live_chrome"]
            n = sum(1 for pid in targets if kill(pid))
            print(f"  已结束检索服务链 {n} 个进程")
            print("  下一步：在客户端重载知网 MCP 服务器，再按需探路或 login。")
            fixable_issues = 0

    total_issues = unfixable_issues + fixable_issues
    print()
    if total_issues == 0:
        print("结论：链路正常。")
    elif fixable_issues > 0:
        print("结论：发现上述可清理项或缺失项。可运行 `--fix` 清理僵尸进程与临时目录。")
    else:
        print("结论：存在上述配置/环境缺失项（--fix 无法自动修复），请按提示完成浏览器安装或首次登录。")
    return 0 if total_issues == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
