# -*- coding: utf-8 -*-
"""知网工具链体检与复位（cnki-mcp 检索 + cnki-dl 下载）。

两个真实故障，根因不同，处置也不同：

【故障一：明明已登录，检索却一直超时】
search/login 这类调用返回 -32001 超时。原因是上一次 login 在工具 30 秒超时上限
被掐断，服务端初始化只走了一半：浏览器起来了、页面句柄没拿到。此后所有依赖页
面的调用都在等一个永远不会出现的页面。logout 仍能秒回（它不需要页面），所以看
起来"服务是活的"。
—— 这不是清进程能解的，必须让服务端进程重建（设置里把该 MCP 服务器关掉再打开，
   或重启应用）。反复调 login 只会不断制造新的半截会话。

【故障二：下载 PDF 报 WinError 32 / 找不到浏览器】
download.py 需要复制档案里的 Cookies，而检索用浏览器正独占锁定该文件；另外
playwright 的浏览器装在本机 D:\\ms-playwright，脚本默认去 %LOCALAPPDATA% 找。
两处已在 download.py / server.py 修好。

本脚本的 --fix 只清"僵尸"，绝不碰当前活着的服务链——误杀活链会强制冷启动，反而
把可用的会话搞坏。

用法：
    & $MIMO_PYTHON cnki_preflight.py                # 只体检
    & $MIMO_PYTHON cnki_preflight.py --fix          # 清僵尸：孤儿浏览器 + 重复的 cnki-dl 服务
    & $MIMO_PYTHON cnki_preflight.py --restart-mcp  # 连活着的 cnki-mcp 服务链一起重启（需谨慎）
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CNKI_PROFILE_ROOT = Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))
CNKI_PROFILE = CNKI_PROFILE_ROOT / "profiles" / "default"
COOKIES = CNKI_PROFILE / "Default" / "Network" / "Cookies"
BROWSER_DIR_CANDIDATES = [
    Path(p)
    for p in (
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH"),
        str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ms-playwright"),
        "C:/ms-playwright",
        "D:/ms-playwright",
        "E:/ms-playwright",
    )
    if p
]
TEMP_PREFIX = "cnki_dl_"

PS_LIST = (
    "Get-CimInstance Win32_Process | "
    "Where-Object { $_.Name -match 'chrome|python|node|cnki-mcp' } | "
    "Select-Object ProcessId,ParentProcessId,Name,CreationDate,CommandLine | ConvertTo-Json -Compress"
)


def load_processes() -> list[dict]:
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
    except Exception:  # noqa: BLE001 - 体检不得因查询失败中断
        return []


def classify(procs: list[dict]) -> dict:
    by_pid = {int(p["ProcessId"]): p for p in procs if p.get("ProcessId")}

    def cmd(p: dict) -> str:
        return (p.get("CommandLine") or "").lower()

    # 活着的 cnki-mcp 服务（含 uv 启动的 shim 与真正的 serve 进程）
    servers = {pid for pid, p in by_pid.items() if "cnki-mcp" in cmd(p) and "serve" in cmd(p)}
    # node 驱动：playwright 的 run-driver
    drivers = {pid for pid, p in by_pid.items() if "node.exe" in cmd(p) and "run-driver" in cmd(p)}
    # 知网档案的浏览器主进程（无 --type=）
    chrome_main = {
        pid
        for pid, p in by_pid.items()
        if "chrome.exe" in cmd(p) and ".cnki-mcp" in cmd(p) and "--type=" not in cmd(p)
    }

    # 向上回溯父链，判断某个 chrome 是否属于活着的服务链
    def belongs_to_live_chain(pid: int) -> bool:
        seen = set()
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

    # cnki-dl 的 server.py 重复实例
    dl_servers = [
        pid
        for pid, p in by_pid.items()
        if "server.py" in cmd(p) and "cnki-downloader" in cmd(p).replace("/", "\\")
    ]
    # 只保留最新启动的一个
    dl_sorted = sorted(dl_servers, key=lambda pid: str(by_pid[pid].get("CreationDate") or ""))
    dl_dup = dl_sorted[:-1] if len(dl_sorted) > 1 else []

    # cnki-mcp 的重复实例：每个实例 = 一个 serve 根进程 + 其子孙。
    # 桌面端每次新建会话/重载都会新起一个，旧的从不退出；多实例会互相抢同一份浏览器档案
    # （Chromium 单例锁），导致"明明已登录却全部超时"。
    def root_of(pid: int) -> int:
        cur = pid
        seen = set()
        while cur and cur not in seen:
            seen.add(cur)
            parent = by_pid.get(cur, {}).get("ParentProcessId")
            parent = int(parent) if parent else 0
            # 只有当父进程也是 serve 链上的进程时才继续上溯
            if parent in servers:
                cur = parent
                continue
            break
        return cur

    roots = {}
    for pid in servers:
        roots.setdefault(root_of(pid), []).append(pid)
    inst = [
        {
            "root": r,
            "members": sorted(m),
            "created": str(by_pid[r].get("CreationDate") or ""),
        }
        for r, m in roots.items()
    ]
    inst.sort(key=lambda d: d["created"])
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
    for base in BROWSER_DIR_CANDIDATES:
        try:
            if base.is_dir() and any(base.glob("chromium-*")):
                return base
        except OSError:
            continue
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="知网工具链体检与复位")
    ap.add_argument("--fix", action="store_true", help="清僵尸：孤儿浏览器、重复的 cnki-dl 服务、临时目录")
    ap.add_argument("--restart-mcp", action="store_true", help="额外结束活着的 cnki-mcp 服务链（会中断检索，需重新 login）")
    args = ap.parse_args()

    info = classify(load_processes())
    issues = 0

    print("== 1. 档案 ==")
    if CNKI_PROFILE.exists():
        print(f"  档案目录：{CNKI_PROFILE}")
    else:
        print(f"  ✗ 缺失：{CNKI_PROFILE}（从未 login 过）")
        issues += 1
    if COOKIES.exists():
        import datetime

        mt = datetime.datetime.fromtimestamp(COOKIES.stat().st_mtime)
        print(f"  Cookies 最后写入：{mt:%Y-%m-%d %H:%M:%S}")
    else:
        print("  ✗ Cookies 未找到，登录态可能缺失")
        issues += 1

    print("== 2. 检索服务（cnki-mcp）==")
    if info["servers"]:
        insts = info["instances"]
        print(f"  实例 {len(insts)} 个（每个实例由 .exe + uv 启动器若干层组成）；驱动：{info['drivers'] or '无'}")
        for d in insts:
            print(f"    root={d['root']} 进程={d['members']} 创建={d['created']}")
        if len(insts) > 1:
            issues += 1
            print(f"  ⚠ 存在 {len(insts)} 个并存实例（多余 {len(info['mcp_dup'])} 个）："
                  "多实例会互抢同一份浏览器档案，表现为「明明已登录却全部超时」")
            print("     处置：--fix 会保留最新实例、结束其余实例；之后不要反复重载")
        if info["live_chrome"]:
            print(f"  活链浏览器主进程：{info['live_chrome']}（属于某个实例，--fix 不会误杀）")
        else:
            print("  ⚠ 有实例但没有浏览器：可能卡在 auth.ensure_login 的无头预检（抢档案单例锁）")
            issues += 1
    else:
        print("  ⚠ 没有活着的 cnki-mcp 服务（桌面端未启动或已停止）")
        issues += 1

    print("== 3. 孤儿浏览器 ==")
    if not info["orphans"]:
        print("  无")
    else:
        issues += 1
        print(f"  {len(info['orphans'])} 个：{info['orphans']}（不属于任何活服务链，可安全清理）")

    print("== 4. 重复的 cnki-dl 服务 ==")
    print(f"  共 {len(info['dl_servers'])} 个 server.py；保留最新 1 个，多余 {len(info['dl_dup'])} 个")
    if info["dl_dup"]:
        issues += 1
        print(f"  多余：{info['dl_dup']}")

    print("== 5. 下载用浏览器 ==")
    browser = pick_browser_dir()
    print(f"  {'✓ ' + str(browser) if browser else '✗ 未找到 chromium，需 playwright install chromium'}")
    if not browser:
        issues += 1

    print("== 6. 下载临时目录 ==")
    res = temp_residue()
    print(f"  {'无残留' if not res else f'{len(res)} 个残留'}")
    if res:
        issues += 1

    if args.fix or args.restart_mcp:
        print("\n== 执行清理 ==")
        if args.fix:
            n = sum(1 for pid in info["orphans"] + info["dl_dup"] + info["mcp_dup"] if kill(pid))
            print(f"  已清僵尸进程 {n} 个（孤儿浏览器／重复下载服务／多余检索实例）")
            for p in res:
                shutil.rmtree(p, ignore_errors=True)
            if res:
                print(f"  已清临时目录 {len(res)} 个")
        if args.restart_mcp:
            targets = info["servers"] + info["drivers"] + info["live_chrome"]
            n = sum(1 for pid in targets if kill(pid))
            print(f"  已结束检索服务链 {n} 个进程")
            print("  下一步：在桌面端设置里把 cnki-mcp 服务器关掉再打开（或重启应用），然后 login 一次")

    print()
    if issues == 0:
        print("结论：链路正常。")
    elif args.restart_mcp:
        print("结论：服务链已结束。请到设置里重开该 MCP 服务器，再 login 一次。")
    elif args.fix:
        print("结论：已清理。若检索仍超时，检查是否又长出新实例（本脚本可重复跑），"
              "或确认补丁版 tool_registry 已装进 venv。")
    else:
        print("结论：发现上述问题。先 --fix；若检索仍超时，再 --restart-mcp。")
    return 0 if issues == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
