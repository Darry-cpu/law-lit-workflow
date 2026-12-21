# -*- coding: utf-8 -*-
"""知网 MCP（cnki-mcp 检索 + cnki-dl 下载）小白一键安装、自动打补丁与客户端注册器。

解决新电脑从零开通「知网自动检索 + 自动下载」的全部 6 个卡点：
1. 无需提前安装 uv：使用 Python 标准库 venv 建立独立隔离环境（默认 ~/.law-lit-workflow/cnki-venv），
   一套环境同时支撑 cnki-mcp（检索）与随附 scripts/cnki_downloader/server.py（cnki-dl 下载）；
2. 自动兼容国内网络：pip 默认源失败时自动回退清华镜像源（也可通过 --index-url 指定）；
3. 自动打登录防自锁补丁：幂等修补 cnki_mcp/server/tool_registry.py（同时兼容 0.2.0 与 0.2.1），
   移除会抢占 Chromium 单例锁导致 30 秒超时的无头 auth.ensure_login() 预检，并修复 state.profile 笔误；
4. 自动解绑 139 MB 内置 Chromium：幂等修补 cnki_mcp/core/runtime.py 与 auth.py，支持通过
   CNKI_BROWSER_CHANNEL 或自动回退复用本机桌面 Edge / Chrome（Windows 零额外下载内核），
   并让 cnki-mcp 与 cnki-dl 保持同款浏览器引擎以确保 Cookies 会话共享；
5. 自动初始化默认档案目录：在 ~/.cnki-mcp/profiles/default 尚未建立时自动创建并写入 config.json，
   防止 cnki-mcp serve --transport stdio 首次启动因缺少档案而直接退出；
6. 自动写入常见 AI 客户端 MCP 配置（Antigravity / WorkBuddy / MiMoCode / Cursor / Claude Code / Windsurf），
   写入前自动备份 .bak，不覆盖已有自定义配置，同时打印通用可复制 JSON 供任意客户端粘贴。

用法::

    python scripts/setup_cnki_mcp.py                         # 只读体检（不改动任何文件）
    python scripts/setup_cnki_mcp.py --install --register-mcp # 一键安装 + 自动打补丁 + 注册 MCP
    python scripts/setup_cnki_mcp.py --patch                 # 仅给本机已装的 cnki-mcp 自动打补丁
    python scripts/setup_cnki_mcp.py --print-config          # 打印可粘贴的 mcpServers JSON
    python scripts/setup_cnki_mcp.py --login                 # 弹出知网浏览器完成一次性机构登录
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
DL_DIR = SKILL_ROOT / "scripts" / "cnki_downloader"
DL_SERVER = DL_DIR / "server.py"
DEFAULT_VENV = Path(os.environ.get("CNKI_MCP_VENV") or (Path.home() / ".law-lit-workflow" / "cnki-venv"))
TSINGHUA_PYPI = "https://pypi.tuna.tsinghua.edu.cn/simple"

CHANNEL_PATCH_MARKER = "# [law-lit-workflow] multi-browser channel fallback"
LOGIN_PATCH_MARKER = "# [law-lit-workflow] skip headless ensure_login lock contention"

CHANNEL_HELPER_SNIPPET = f'''
def _launch_cnki_context(chromium_type, **kwargs):  {CHANNEL_PATCH_MARKER}
    """Launch persistent context with optional desktop Edge/Chrome fallback."""
    import os as _os
    from pathlib import Path as _Path

    pref = (_os.environ.get("CNKI_BROWSER_CHANNEL") or "auto").strip().lower()
    if pref in ("msedge", "chrome"):
        try:
            return chromium_type.launch_persistent_context(channel=pref, **kwargs)
        except Exception:
            return chromium_type.launch_persistent_context(**kwargs)
    if pref == "playwright":
        return chromium_type.launch_persistent_context(**kwargs)
    exe = getattr(chromium_type, "executable_path", "") or ""
    if exe and _Path(exe).is_file():
        return chromium_type.launch_persistent_context(**kwargs)
    last_exc = None
    for ch in ("msedge", "chrome"):
        try:
            return chromium_type.launch_persistent_context(channel=ch, **kwargs)
        except Exception as _exc:
            last_exc = _exc
    try:
        return chromium_type.launch_persistent_context(**kwargs)
    except Exception:
        if last_exc is not None:
            raise last_exc
        raise
'''


def _load_dl_module() -> Any | None:
    if str(DL_DIR) not in sys.path:
        sys.path.insert(0, str(DL_DIR))
    try:
        import download as dl  # type: ignore

        return dl
    except Exception:  # noqa: BLE001
        return None


def detect_desktop_browsers() -> dict[str, Path]:
    dl = _load_dl_module()
    if dl is None:
        return {}
    try:
        return dl.detect_desktop_browsers()
    except Exception:  # noqa: BLE001
        return {}


def detect_playwright_browser_dir() -> Path | None:
    dl = _load_dl_module()
    if dl is None:
        return None
    try:
        return dl.ensure_browser_path()
    except Exception:  # noqa: BLE001
        return None


def venv_executables(venv_dir: Path) -> tuple[Path, Path]:
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe", venv_dir / "Scripts" / "cnki-mcp.exe"
    return venv_dir / "bin" / "python", venv_dir / "bin" / "cnki-mcp"


def _probe_python_version(cmd: list[str]) -> tuple[str, tuple[int, int, int]] | None:
    try:
        r = subprocess.run(
            [*cmd, "-c", "import sys; print(sys.executable); print(f'{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}')"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        if r.returncode != 0:
            return None
        lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
        if len(lines) < 2:
            return None
        exe = lines[0]
        parts = [int(x) for x in lines[1].split(".")[:3]]
        return exe, (parts[0], parts[1], parts[2])
    except Exception:  # noqa: BLE001
        return None


def find_python_311() -> tuple[str | None, str]:
    """返回满足 cnki-mcp 要求的 Python >= 3.11 解释器路径及版本字符串。"""
    ver = sys.version_info
    if (ver.major, ver.minor) >= (3, 11):
        return sys.executable, f"{ver.major}.{ver.minor}.{ver.micro}"

    candidates: list[list[str]] = []
    if sys.platform == "win32" and shutil.which("py"):
        for minor in ("3.13", "3.12", "3.11"):
            candidates.append(["py", f"-{minor}"])
    for name in ("python3.13", "python3.12", "python3.11", "python3", "python"):
        path = shutil.which(name)
        if path:
            candidates.append([path])

    for cmd in candidates:
        probed = _probe_python_version(cmd)
        if probed and probed[1][:2] >= (3, 11):
            exe, v = probed
            return exe, f"{v[0]}.{v[1]}.{v[2]}"
    return None, f"{ver.major}.{ver.minor}.{ver.micro}"


def find_cnki_mcp_package_dirs(extra_venv: Path | None = None) -> list[Path]:
    """收集本机所有已安装的 cnki_mcp 包根目录（去重保序）。"""
    roots: list[Path] = []
    if extra_venv is not None:
        roots.append(extra_venv)
    roots.append(DEFAULT_VENV)

    appdata = os.environ.get("APPDATA")
    if appdata:
        roots.append(Path(appdata) / "uv" / "tools" / "cnki-mcp")
    roots.append(Path.home() / ".local" / "share" / "uv" / "tools" / "cnki-mcp")

    which_exe = shutil.which("cnki-mcp")
    if which_exe:
        exe_p = Path(which_exe).resolve()
        if exe_p.parent.name.lower() in ("scripts", "bin"):
            roots.append(exe_p.parent.parent)

    found: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        if not p.is_dir() or not (p / "server" / "tool_registry.py").is_file():
            return
        key = str(p.resolve()).lower()
        if key not in seen:
            seen.add(key)
            found.append(p.resolve())

    for root in roots:
        _add(root / "Lib" / "site-packages" / "cnki_mcp")
        lib_dir = root / "lib"
        if lib_dir.is_dir():
            for cand in lib_dir.glob("python*/site-packages/cnki_mcp"):
                _add(cand)

    # 兼容 MiMoCode 源码克隆安装路径
    _add(Path.home() / ".local" / "share" / "mimocode" / "mcp-servers" / "cnki-mcp" / "src" / "cnki_mcp")
    return found


def _backup_once(path: Path) -> Path:
    bak = path.with_suffix(path.suffix + ".bak")
    if not bak.exists():
        shutil.copy2(path, bak)
    return bak


def patch_tool_registry(path: Path) -> tuple[str, str]:
    """幂等修补 cnki_mcp/server/tool_registry.py（兼容 0.2.0 与 0.2.1）。

    1. 移除 login() 中会触发 Chromium 单例锁自锁的无头 auth.ensure_login() 调用；
    2. 统一将 state.profile 替换为 resolved_profile；
    3. 启动后导航至知网首页并置前可见窗口；若存在 _restore_browser_window()，同步兼容桌面 Edge/Chrome 标题。
    """
    if not path.is_file():
        return "missing", f"未找到 {path}"

    src = path.read_text(encoding="utf-8", errors="replace")
    m_login = re.search(
        r"(?m)^(?P<indent>[ \t]+)def login\(self,\s*profile:\s*str \| None = None\) -> dict\[str, Any\]:\n"
        r"(?P<body>.*?)(?=^(?P=indent)def |\Z)",
        src,
        re.S,
    )
    if not m_login:
        return "warn", f"未匹配到标准 def login(...) 结构（上游可能已重构）：{path}"

    login_block = m_login.group(0)
    uncommented = "\n".join(
        ln for ln in login_block.splitlines() if not ln.lstrip().startswith("#")
    )
    need_login_patch = ("ensure_login" in uncommented) or ("state.profile" in uncommented)
    need_win_patch = (
        'if "Google Chrome for Testing" in buf.value:' in src
        and '"Microsoft Edge"' not in src
    )

    if not need_login_patch and not need_win_patch:
        return "already_patched", f"已打补丁（{path}）"

    new_src = src
    if need_login_patch:
        ind = m_login.group("indent")
        body_ind = ind + "    "
        has_restore_fn = "def _restore_browser_window(" in src
        restore_line = f"{body_ind}_restore_browser_window()\n" if has_restore_fn else ""
        replacement = (
            f"{ind}def login(self, profile: str | None = None) -> dict[str, Any]:\n"
            f'{body_ind}"""Log in or select a profile, then start its persistent browser."""\n'
            f"{body_ind}resolved_profile = auth.require_profile(profile)\n"
            f"{body_ind}if (\n"
            f"{body_ind}    self.worker.is_running\n"
            f"{body_ind}    and self.worker.current_profile == resolved_profile\n"
            f"{body_ind}):\n"
            f'{body_ind}    return {{"success": True, "profile": resolved_profile}}\n'
            f"{body_ind}{LOGIN_PATCH_MARKER}\n"
            f"{body_ind}self.worker.start(profile=resolved_profile)\n"
            f"{body_ind}self.worker.call(\n"
            f"{body_ind}    lambda page: page.goto(\n"
            f'{body_ind}        "https://www.cnki.net/",\n'
            f'{body_ind}        wait_until="domcontentloaded",\n'
            f"{body_ind}        timeout=30 * 1000,\n"
            f"{body_ind}    )\n"
            f"{body_ind})\n"
            f"{body_ind}self.worker.call(lambda page: page.bring_to_front())\n"
            f"{restore_line}"
            f'{body_ind}return {{"success": True, "profile": resolved_profile}}\n\n'
        )
        new_src = new_src[: m_login.start()] + replacement + new_src[m_login.end() :]

    if need_win_patch:
        new_src = new_src.replace(
            'if "Google Chrome for Testing" in buf.value:',
            'if any(k in buf.value for k in ("Google Chrome for Testing", "中国知网", "CNKI", "Microsoft Edge", "Google Chrome")):',
            1,
        )

    # 写盘前先做 Python 语法编译校验，防止意外破坏包文件
    compile(new_src, str(path), "exec")
    _backup_once(path)
    path.write_text(new_src, encoding="utf-8")
    return "patched", f"已自动打补丁（已备份 .bak）：{path}"


def _patch_launch_file(path: Path, target_call: str, replacement_call: str) -> tuple[str, str]:
    if not path.is_file():
        return "missing", f"未找到 {path}"
    src = path.read_text(encoding="utf-8", errors="replace")
    if CHANNEL_PATCH_MARKER in src:
        return "already_patched", f"已支持多浏览器通道回退（{path.name}）"
    if target_call not in src:
        return "warn", f"未匹配到 {target_call}（跳过 {path.name}）"

    # 把辅助函数插入到模块首个顶级 class/def 之前
    m_first = re.search(r"(?m)^(class |def )", src)
    if not m_first:
        return "warn", f"未找到函数插入点（跳过 {path.name}）"
    new_src = src[: m_first.start()] + CHANNEL_HELPER_SNIPPET + "\n\n" + src[m_first.start() :]
    new_src = new_src.replace(target_call, replacement_call)

    compile(new_src, str(path), "exec")
    _backup_once(path)
    path.write_text(new_src, encoding="utf-8")
    return "patched", f"已注入桌面 Edge/Chrome 通道回退（已备份 .bak）：{path}"


def patch_cnki_mcp_package(pkg_dir: Path) -> dict[str, tuple[str, str]]:
    """对单个 cnki_mcp 包目录应用全套补丁（登录锁 + 多浏览器通道回退）。"""
    return {
        "tool_registry": patch_tool_registry(pkg_dir / "server" / "tool_registry.py"),
        "runtime": _patch_launch_file(
            pkg_dir / "core" / "runtime.py",
            "self._playwright.chromium.launch_persistent_context(",
            "_launch_cnki_context(self._playwright.chromium, ",
        ),
        "auth": _patch_launch_file(
            pkg_dir / "core" / "auth.py",
            "p.chromium.launch_persistent_context(",
            "_launch_cnki_context(p.chromium, ",
        ),
    }


def ensure_cnki_default_profile(
    cnki_home: Path | None = None,
    profile_name: str = "default",
) -> tuple[str, Path]:
    """确保 ~/.cnki-mcp/profiles/<default> 与 config.json 已初始化，避免首次启动 MCP 即报错退出。"""
    home_dir = cnki_home or Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))
    profiles_dir = home_dir / "profiles"
    cfg_path = profiles_dir / "config.json"

    if profiles_dir.is_dir():
        existing_dirs = [p for p in profiles_dir.iterdir() if p.is_dir()]
        if existing_dirs:
            if not cfg_path.is_file():
                default_name = profile_name if (profiles_dir / profile_name).is_dir() else sorted(p.name for p in existing_dirs)[0]
                cfg_path.write_text(json.dumps({"default_profile": default_name}, indent=2, ensure_ascii=False), encoding="utf-8")
                return "repaired_config", profiles_dir / default_name
            return "existing", profiles_dir

    target = profiles_dir / profile_name
    target.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps({"default_profile": profile_name}, indent=2, ensure_ascii=False), encoding="utf-8")
    return "created", target


def choose_default_browser_channel(
    preferred: str,
    *,
    desktop_browsers: dict[str, Path],
    playwright_browsers_path: Path | None,
) -> str:
    """为 cnki-mcp 与 cnki-dl 选定一致的首选浏览器通道，保证 Windows Cookies 同引擎共享。"""
    pref = (preferred or "auto").strip().lower()
    if pref in ("msedge", "chrome", "playwright"):
        return pref
    # auto 策略：若已存在现成 Playwright Chromium，优先 auto（兼容既有用户）；否则直接绑定桌面 Edge/Chrome
    if playwright_browsers_path is not None:
        return "auto"
    if "msedge" in desktop_browsers:
        return "msedge"
    if "chrome" in desktop_browsers:
        return "chrome"
    return "auto"


def build_mcp_servers_config(
    venv_dir: Path,
    skill_root: Path = SKILL_ROOT,
    *,
    browser_channel: str = "auto",
    playwright_browsers_path: Path | None = None,
    cnki_mcp_command: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """生成可直接写入 mcp_config.json / mcp.json 的 cnki-mcp 与 cnki-dl 标准配置。"""
    venv_py, venv_cnki_exe = venv_executables(venv_dir)
    mcp_cmd = cnki_mcp_command or venv_cnki_exe
    dl_script = skill_root / "scripts" / "cnki_downloader" / "server.py"

    mcp_env: dict[str, str] = {"PYTHONUTF8": "1"}
    dl_env: dict[str, str] = {"PYTHONUTF8": "1"}

    if browser_channel and browser_channel != "auto":
        mcp_env["CNKI_BROWSER_CHANNEL"] = browser_channel
        dl_env["CNKI_DL_BROWSER"] = browser_channel
    if playwright_browsers_path is not None:
        mcp_env["PLAYWRIGHT_BROWSERS_PATH"] = str(playwright_browsers_path)
        dl_env["PLAYWRIGHT_BROWSERS_PATH"] = str(playwright_browsers_path)

    return {
        "cnki-mcp": {
            "command": str(mcp_cmd),
            "args": ["serve", "--transport", "stdio"],
            "env": mcp_env,
        },
        "cnki-dl": {
            "command": str(venv_py),
            "args": [str(dl_script)],
            "env": dl_env,
        },
    }


def detect_client_mcp_configs(home: Path | None = None) -> list[tuple[str, Path]]:
    """探测本机已安装 AI 客户端对应的全局 MCP 配置文件路径。"""
    h = home or Path.home()
    found: list[tuple[str, Path]] = []

    # 1. Antigravity
    if (h / ".gemini" / "config").is_dir():
        found.append(("Antigravity", h / ".gemini" / "config" / "mcp_config.json"))
    # 2. WorkBuddy
    if (h / ".workbuddy").is_dir():
        wb_alt = h / ".workbuddy" / "mcp_config.json"
        wb_main = h / ".workbuddy" / "mcp.json"
        found.append(("WorkBuddy", wb_alt if wb_alt.is_file() else wb_main))
    # 3. MiMoCode / MiMo Desktop
    if (h / ".config" / "mimocode").is_dir():
        found.append(("MiMoCode", h / ".config" / "mimocode" / "mcp.json"))
    elif (h / ".mimocode").is_dir():
        found.append(("MiMoCode", h / ".mimocode" / "mcp.json"))
    # 4. Cursor
    if (h / ".cursor").is_dir():
        found.append(("Cursor", h / ".cursor" / "mcp.json"))
    # 5. Claude Code（仅在配置文件已存在时自动纳入）
    if (h / ".claude.json").is_file():
        found.append(("Claude Code", h / ".claude.json"))
    # 6. Windsurf
    if (h / ".codeium" / "windsurf").is_dir():
        found.append(("Windsurf", h / ".codeium" / "windsurf" / "mcp_config.json"))

    return found


def find_existing_cnki_registrations(home: Path | None = None) -> dict[str, list[Path]]:
    """查找本机客户端配置及 Antigravity 插件中已经登记的 cnki-mcp / cnki-dl 配置。"""
    h = home or Path.home()
    hits: dict[str, list[Path]] = {"cnki-mcp": [], "cnki-dl": []}

    scan_files: list[Path] = [p for _, p in detect_client_mcp_configs(h) if p.is_file()]
    plugins_root = h / ".gemini" / "config" / "plugins"
    if plugins_root.is_dir():
        scan_files.extend(plugins_root.glob("*/mcp_config.json"))

    for cfg in scan_files:
        try:
            data = json.loads(cfg.read_text(encoding="utf-8", errors="replace"))
        except Exception:  # noqa: BLE001
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            continue
        for key in ("cnki-mcp", "cnki-dl"):
            if key in servers:
                hits[key].append(cfg)
    return hits


def merge_mcp_config(
    config_path: Path,
    servers: dict[str, dict[str, Any]],
    *,
    overwrite: bool = False,
) -> tuple[str, list[str]]:
    """安全地将 cnki-mcp / cnki-dl 合并写入客户端 JSON 配置文件（先备份 .bak，保留其他服务）。"""
    existed = config_path.is_file()
    if existed:
        raw = config_path.read_text(encoding="utf-8", errors="replace").strip()
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            return "error", [f"JSON 格式无效，已跳过防损毁：{config_path}（{exc}）"]
        if not isinstance(data, dict):
            return "error", [f"顶层非 JSON 对象，已跳过：{config_path}"]
    else:
        data = {}

    mcp_servers = data.get("mcpServers")
    if mcp_servers is None:
        mcp_servers = {}
        data["mcpServers"] = mcp_servers
    elif not isinstance(mcp_servers, dict):
        return "error", [f"mcpServers 字段非对象类型，已跳过：{config_path}"]

    added: list[str] = []
    skipped: list[str] = []
    for name, spec in servers.items():
        if name in mcp_servers and not overwrite:
            skipped.append(name)
            continue
        mcp_servers[name] = spec
        added.append(name)

    if not added:
        return "skipped", [f"已存在 {', '.join(skipped)}，保留原配置（如需替换请加 --force-overwrite-mcp）"]

    config_path.parent.mkdir(parents=True, exist_ok=True)
    if existed:
        _backup_once(config_path)
    config_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    notes = [f"已写入：{', '.join(added)}"]
    if skipped:
        notes.append(f"已保留原有：{', '.join(skipped)}")
    return "updated", notes


def _run_cmd(cmd: list[str]) -> int:
    print(f"  $ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd).returncode


def install_cnki_venv(
    venv_dir: Path,
    py311: str,
    *,
    index_url: str | None = None,
    install_chromium: bool = False,
    desktop_browsers: dict[str, Path],
) -> bool:
    """在独立 venv 中安装 cnki-mcp（自带 mcp 与 playwright，同时支撑 cnki-dl）。"""
    venv_py, venv_cnki_exe = venv_executables(venv_dir)
    if not venv_py.is_file():
        print(f"\n[1/4] 创建独立隔离环境（无需 uv）：{venv_dir}")
        venv_dir.parent.mkdir(parents=True, exist_ok=True)
        if _run_cmd([py311, "-m", "venv", str(venv_dir)]) != 0:
            print("  ✗ 创建 venv 失败。", file=sys.stderr)
            return False
    else:
        print(f"\n[1/4] 复用已有独立环境：{venv_dir}")

    print("\n[2/4] 安装 cnki-mcp（同时提供 mcp 与 playwright，一套环境支撑检索 + 下载）...")
    base_pip = [str(venv_py), "-m", "pip", "install", "--upgrade", "cnki-mcp>=0.2.0"]
    if index_url:
        rc = _run_cmd([*base_pip, "-i", index_url])
    else:
        rc = _run_cmd(base_pip)
        if rc != 0:
            print(f"  ℹ 默认 PyPI 源安装受阻，自动切换国内镜像重试：{TSINGHUA_PYPI}")
            rc = _run_cmd([*base_pip, "-i", TSINGHUA_PYPI])
    if rc != 0 or not venv_cnki_exe.is_file():
        print("  ✗ cnki-mcp 安装失败，请检查网络或指定 --index-url。", file=sys.stderr)
        return False

    # 仅在用户明确要求 --install-chromium，或本机无桌面 Edge/Chrome 时才下载 139 MB 内置 Chromium
    has_desktop_chromium = ("msedge" in desktop_browsers) or ("chrome" in desktop_browsers)
    if install_chromium or not has_desktop_chromium:
        reason = "已指定 --install-chromium" if install_chromium else "未检测到本机桌面 Edge/Chrome"
        print(f"\n[3/4] {reason}，为 Playwright 安装 Chromium 内核...")
        _run_cmd([str(venv_py), "-m", "playwright", "install", "chromium"])
    else:
        names = " / ".join(k for k in ("msedge", "chrome") if k in desktop_browsers)
        print(f"\n[3/4] 已探测到本机桌面浏览器（{names}），自动跳过 139 MB Playwright Chromium 下载！")

    return True


def run_check(venv_dir: Path, preferred_browser: str) -> int:
    print("=" * 72)
    print("知网 MCP（cnki-mcp 检索 + cnki-dl 下载）开箱状态体检")
    print("=" * 72)

    py311, py_ver = find_python_311()
    print(f"[{'PASS' if py311 else 'WARN'}] Python >= 3.11 探测：{py_ver}" + (f" ({py311})" if py311 else "（cnki-mcp 需 Python 3.11+，推荐 3.12）"))

    desktop = detect_desktop_browsers()
    pw_dir = detect_playwright_browser_dir()
    print(f"[{'PASS' if desktop else 'INFO'}] 本机桌面浏览器：{', '.join(desktop) if desktop else '未探测到 Edge/Chrome'}")
    print(f"[{'PASS' if pw_dir else 'INFO'}] Playwright 内置目录：{pw_dir or '未安装（有桌面 Edge/Chrome 时无需安装）'}")

    pkgs = find_cnki_mcp_package_dirs(venv_dir)
    if pkgs:
        print(f"[PASS] 已检测到 {len(pkgs)} 处 cnki-mcp 安装：")
        for pkg in pkgs:
            tr = pkg / "server" / "tool_registry.py"
            rt = pkg / "core" / "runtime.py"
            tr_txt = tr.read_text(encoding="utf-8", errors="replace") if tr.is_file() else ""
            m_login = re.search(r"def\s+login\b.*?(?=\n\s*(?:@|def\s)|\Z)", tr_txt, re.S)
            uncommented = "\n".join(ln for ln in (m_login.group(0) if m_login else "").splitlines() if not ln.lstrip().startswith("#"))
            login_ok = ("ensure_login" not in uncommented) and ("state.profile" not in uncommented)
            rt_ok = rt.is_file() and (CHANNEL_PATCH_MARKER in rt.read_text(encoding="utf-8", errors="replace"))
            print(f"       - {pkg}")
            print(f"         登录防自锁补丁：{'已打' if login_ok else '未打（建议执行 --patch）'} | 桌面浏览器通道补丁：{'已打' if rt_ok else '未打（建议执行 --patch）'}")
    else:
        print(f"[MISS] 尚未安装 cnki-mcp（目标隔离环境：{venv_dir}）")

    cnki_home = Path(os.environ.get("CNKI_MCP_HOME") or (Path.home() / ".cnki-mcp"))
    profiles_dir = cnki_home / "profiles"
    has_profile = profiles_dir.is_dir() and any(p.is_dir() for p in profiles_dir.iterdir())
    cookies = cnki_home / "profiles" / "default" / "Default" / "Network" / "Cookies"
    print(f"[{'PASS' if has_profile else 'INFO'}] 知网浏览器档案：{'已初始化' if has_profile else '未初始化（--install 时自动创建）'}")
    print(f"[{'PASS' if cookies.is_file() else 'INFO'}] 机构登录 Cookies：{'已存在' if cookies.is_file() else '尚未登录（注册后运行 --login 或在对话中触发一次即可）'}")

    regs = find_existing_cnki_registrations()
    clients = detect_client_mcp_configs()
    print(f"[INFO] 探测到的 AI 客户端：{', '.join(name for name, _ in clients) if clients else '未检测到常见客户端目录'}")
    for key in ("cnki-mcp", "cnki-dl"):
        if regs[key]:
            print(f"[PASS] {key} 已注册于：{', '.join(str(p) for p in regs[key])}")
        else:
            print(f"[INFO] {key} 尚未在客户端 MCP 配置中登记（可运行 --install --register-mcp 自动写入）")

    channel = choose_default_browser_channel(preferred_browser, desktop_browsers=desktop, playwright_browsers_path=pw_dir)
    print(f"[INFO] 推荐浏览器通道：{channel}")

    if not pkgs:
        print("\n一键开通命令（零基础免 uv，自动打补丁并写入客户端配置）：")
        print(f'  "{sys.executable}" "{Path(__file__).resolve()}" --install --register-mcp')
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="知网 MCP（cnki-mcp + cnki-dl）一键安装、自动打补丁与客户端配置工具")
    ap.add_argument("--install", action="store_true", help="创建独立 venv 安装 cnki-mcp + cnki-dl、自动打全套补丁并初始化档案")
    ap.add_argument("--patch", action="store_true", help="为本机所有已检测到的 cnki-mcp 安装应用防自锁与桌面浏览器回退补丁")
    ap.add_argument("--register-mcp", action="store_true", help="自动将 cnki-mcp 与 cnki-dl 合并写入本机 AI 客户端的 MCP 配置文件")
    ap.add_argument("--force-overwrite-mcp", action="store_true", help="配合 --register-mcp，覆盖客户端已有的 cnki-mcp / cnki-dl 条目")
    ap.add_argument("--config-file", type=Path, default=None, help="手动指定要合并写入的 MCP 配置文件路径")
    ap.add_argument("--print-config", action="store_true", help="打印标准 mcpServers JSON 片段供手工粘贴到任意客户端")
    ap.add_argument("--login", action="store_true", help="弹出知网浏览器窗口完成一次性机构登录并保存会话")
    ap.add_argument("--venv", type=Path, default=DEFAULT_VENV, help=f"独立虚拟环境目录（默认：{DEFAULT_VENV}）")
    ap.add_argument("--index-url", default=None, help="自定义 pip 镜像源（默认先官方源，失败自动回退清华镜像）")
    ap.add_argument("--browser", choices=["auto", "msedge", "chrome", "playwright"], default="auto", help="首选浏览器通道（默认 auto）")
    ap.add_argument("--install-chromium", action="store_true", help="强制额外下载 Playwright 内置 Chromium 内核（约 139 MB）")
    ap.add_argument("--check", action="store_true", help="仅做只读状态体检")
    args = ap.parse_args(argv)

    has_action = any((args.install, args.patch, args.register_mcp, args.print_config, args.login, args.config_file))
    if args.check or not has_action:
        return run_check(args.venv, args.browser)

    desktop = detect_desktop_browsers()
    pw_dir = detect_playwright_browser_dir()

    # 1) 一键安装独立 venv
    if args.install:
        py311, py_ver = find_python_311()
        if not py311:
            print(
                f"✗ 当前探测最高 Python 版本为 {py_ver}，而知网检索组件 cnki-mcp 要求 Python >= 3.11（推荐安装 Python 3.12）。\n"
                "  提示：可先用免 MCP 标准模式（浏览器导出知网 TXT/CSV + journal_filter.py）完成 P1–P9.5 全流程，\n"
                "  装好 Python 3.12 后再运行本脚本一键开通全自动知网 MCP。",
                file=sys.stderr,
            )
            return 2
        if not install_cnki_venv(
            args.venv,
            py311,
            index_url=args.index_url,
            install_chromium=args.install_chromium,
            desktop_browsers=desktop,
        ):
            return 1
        pw_dir = detect_playwright_browser_dir()
        prof_status, prof_path = ensure_cnki_default_profile()
        print(f"  [档案] {prof_status} -> {prof_path}")

    # 2) 自动打补丁（--install 时默认自动执行）
    if args.install or args.patch:
        print("\n[4/4] 应用知网防自锁 + 桌面浏览器通道补丁...")
        pkgs = find_cnki_mcp_package_dirs(args.venv)
        if not pkgs:
            print("  ✗ 未找到任何已安装的 cnki_mcp 包，请先运行 --install。", file=sys.stderr)
            return 1
        for pkg in pkgs:
            res = patch_cnki_mcp_package(pkg)
            print(f"  目标包：{pkg}")
            for k, (st, msg) in res.items():
                print(f"    - {k:<14} [{st}] {msg}")

    # 构建标准 MCP 配置对象
    channel = choose_default_browser_channel(args.browser, desktop_browsers=desktop, playwright_browsers_path=pw_dir)
    _, venv_cnki_exe = venv_executables(args.venv)
    which_cnki = shutil.which("cnki-mcp")
    mcp_exe = venv_cnki_exe if venv_cnki_exe.is_file() else (Path(which_cnki) if which_cnki else venv_cnki_exe)
    servers_cfg = build_mcp_servers_config(
        args.venv,
        SKILL_ROOT,
        browser_channel=channel,
        playwright_browsers_path=pw_dir,
        cnki_mcp_command=mcp_exe,
    )

    # 3) 自动注册到客户端 MCP 配置文件
    if args.register_mcp or args.config_file:
        print("\n== 写入 AI 客户端 MCP 配置 ==")
        if args.config_file:
            st, notes = merge_mcp_config(args.config_file, servers_cfg, overwrite=args.force_overwrite_mcp)
            print(f"  [{st}] {args.config_file} -> {'; '.join(notes)}")
        else:
            clients = detect_client_mcp_configs()
            existing_regs = find_existing_cnki_registrations()
            if not clients:
                print("  ℹ 未探测到常见客户端配置目录，请直接复制下方 JSON 粘贴到你的 MCP 设置中。")
                args.print_config = True
            for cname, cpath in clients:
                # 若 Antigravity 已在某个插件里注册了 cnki-mcp，默认不重复往全局写入以防多实例抢锁
                if cname == "Antigravity" and not args.force_overwrite_mcp:
                    plugin_hits = [p for p in existing_regs["cnki-mcp"] if "plugins" in p.parts]
                    if plugin_hits:
                        print(
                            f"  [skipped] {cname}：检测到插件已注册 cnki-mcp（{plugin_hits[0]}），"
                            "自动跳过重复写入以防多实例抢锁（如需强行写入全局请加 --force-overwrite-mcp）"
                        )
                        continue
                st, notes = merge_mcp_config(cpath, servers_cfg, overwrite=args.force_overwrite_mcp)
                print(f"  [{st}] {cname} ({cpath}) -> {'; '.join(notes)}")

    # 4) 打印可粘贴 JSON
    if args.print_config or args.install or args.register_mcp:
        print("\n== 通用 MCP 客户端配置片段（可直接粘贴到任意支持 MCP 的助手）==")
        print(json.dumps({"mcpServers": servers_cfg}, indent=2, ensure_ascii=False))
        print("\n== 下一步（首次使用仅需一次）==")
        print("  1. 重启或重载你的 AI 客户端，使 cnki-mcp 与 cnki-dl 生效；")
        print("  2. 在终端运行一次下面命令（或在 AI 对话里说“先登录知网”），在弹出的浏览器窗口完成学校/机构登录一次即可持久化保存：")
        print(f'     "{sys.executable}" "{Path(__file__).resolve()}" --login')

    # 5) 可选交互式首次机构登录
    if args.login:
        ensure_cnki_default_profile()
        if not mcp_exe.is_file():
            print("✗ 未找到 cnki-mcp 可执行文件，请先运行 --install。", file=sys.stderr)
            return 1
        env = os.environ.copy()
        if channel and channel != "auto":
            env["CNKI_BROWSER_CHANNEL"] = channel
        if pw_dir is not None:
            env["PLAYWRIGHT_BROWSERS_PATH"] = str(pw_dir)
        print("\n即将弹出知网浏览器窗口，请完成学校/机构登录（完成后登录态将自动保存到 ~/.cnki-mcp/profiles/default）...")
        return subprocess.run([str(mcp_exe), "login"], env=env).returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
