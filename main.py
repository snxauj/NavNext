"""NavNext（下一站导航）跨平台一键启动脚本。

运行方式：
    python main.py                 # Windows
    python3 main.py                # macOS / Linux
    python3 main.py --no-browser   # 无桌面环境（如 NAS）不自动打开浏览器

同时启动：
  - 后端 FastAPI  -> 仅 127.0.0.1:8000（内部代理用，不对外暴露、无 API 文档）
  - 前端 Vite     -> http://127.0.0.1:5173/navnext/

按 Ctrl+C 同时关闭前后端。

设计要点：
  - 使用运行本脚本的 Python 解释器（sys.executable），并兼容 Windows Store 别名。
  - 优先使用项目 .tools/ 下的便携版 Node.js（Windows/Linux/macOS），找不到时回退系统 PATH。
  - Linux/macOS 下不依赖 PowerShell 清理端口；无桌面环境时跳过自动打开浏览器。
  - 首次运行时执行 Alembic 迁移创建数据库；已存在则不重复迁移、不重置数据。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

DEFAULT_ADMIN = "admin"
DEFAULT_PASSWORD = "admin123456"

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "navnext.db"

BACKEND_URL = "http://127.0.0.1:8000"
FRONTEND_URL = "http://127.0.0.1:5173/navnext/"


def _has_backend_deps(python: str) -> bool:
    """Whether an interpreter can import the backend's core dependencies.

    PyCharm is often configured with a bare interpreter (e.g. a fresh conda
    env) that has no backend packages installed. Starting uvicorn with such an
    interpreter fails silently here and surfaces as a Vite proxy 500 on login.
    """
    try:
        result = subprocess.run(
            [python, "-c", "import fastapi, uvicorn, sqlalchemy, alembic, pydantic, httpx"],
            cwd=BACKEND, capture_output=True, timeout=30,
        )
        return result.returncode == 0
    except Exception:
        return False


def find_python() -> str:
    """Return a CPython executable that can actually run the backend.

    Prefers the current interpreter when it has the dependencies, otherwise
    falls back to common system installs. Handles the Windows Store alias too.
    This keeps "just run main.py" working from the shell and from PyCharm,
    regardless of which interpreter launched this script.
    """
    exe = Path(sys.executable).resolve()
    candidates: list[Path] = []

    def add(p: Path) -> None:
        if p not in candidates:
            candidates.append(p)

    # Skip a Windows Store alias, which cannot run our code.
    is_store_alias = (
        exe.name.lower() in {"python.exe", "python3.exe"}
        and "WindowsApps" in str(exe)
    )
    if not is_store_alias:
        add(exe)

    base = Path.home() / "AppData" / "Local" / "Programs" / "Python"
    for d in sorted(base.glob("Python3*"), reverse=True):
        exe_candidate = d / "python.exe"
        if exe_candidate.exists():
            add(exe_candidate)

    for candidate in candidates:
        if _has_backend_deps(str(candidate)):
            print(f"[main] 选用 Python: {candidate}")
            return str(candidate)

    # No suitable interpreter found: return the current one so the subsequent
    # failure message points at dependency installation rather than being silent.
    print(f"[main] 警告：未找到已安装后端依赖的 Python，使用当前解释器 {exe}。")
    print("[main] 请在后端依赖环境中安装：pip install -r backend/requirements.txt")
    return str(exe)


def find_node_dir() -> Path | None:
    """Locate a portable Node.js installation under .tools/ on any OS.

    Windows archives usually place node.exe/npm.cmd at the root, while Linux
    and macOS archives place node/npm under bin/. System PATH is used as the
    fallback when no portable copy is present.
    """
    tools = ROOT / ".tools"
    if not tools.exists():
        return None

    patterns = (
        "node-v*-win-x64",
        "node-v*-linux-x64",
        "node-v*-linux-arm64",
        "node-v*-darwin-arm64",
        "node-v*-darwin-x64",
    )
    for pattern in patterns:
        for d in sorted(tools.glob(pattern), reverse=True):
            if os.name == "nt":
                if (d / "node.exe").exists() and (d / "npm.cmd").exists():
                    return d
            else:
                if (d / "bin" / "node").exists() and (d / "bin" / "npm").exists():
                    return d
    return None


def build_env(node_dir: Path | None) -> dict[str, str]:
    env = os.environ.copy()
    if node_dir is not None:
        bin_dir = node_dir / "bin" if (node_dir / "bin").is_dir() else node_dir
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    # Force UTF-8 output where possible to avoid garbled Chinese logs.
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def ensure_database(python: str, env: dict[str, str]) -> None:
    """Full first-run setup: migrate, create admin, seed starter bookmarks.

    Only runs when the database is missing. Existing user data is never reset.
    """
    if DB_PATH.exists():
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    def run(script: list[str], label: str) -> None:
        print(f"[main] {label}...")
        result = subprocess.run(script, cwd=BACKEND, env=env)
        if result.returncode != 0:
            raise SystemExit(f"[main] {label}失败，请检查后端依赖与日志。")

    run([python, "-m", "alembic", "upgrade", "head"], "初始化数据库")
    run(
        [python, "create_admin.py", "--username", DEFAULT_ADMIN, "--password", DEFAULT_PASSWORD],
        "创建管理员",
    )
    run([python, "seed_starter.py"], "写入初始书签")

    print("\n" + "=" * 56)
    print(f" 初始管理员：{DEFAULT_ADMIN} / {DEFAULT_PASSWORD}")
    print(" 请登录后尽快修改密码：python create_admin.py --username admin --password 新密码")
    print("=" * 56 + "\n")


def ensure_frontend_deps(npm_cmd: str, env: dict[str, str]) -> None:
    """Install frontend dependencies on first run so Linux clones just work."""
    if (FRONTEND / "node_modules").is_dir():
        return
    print("[main] 首次运行，正在安装前端依赖 npm install ...")
    result = subprocess.run([npm_cmd, "install"], cwd=FRONTEND, env=env)
    if result.returncode != 0:
        raise SystemExit("[main] 前端依赖安装失败，请检查 Node.js/npm 与网络。")


def browser_should_open(no_browser: bool) -> bool:
    """Skip auto-opening a browser on headless Linux/NAS sessions."""
    if no_browser or os.environ.get("NAVNEXT_NO_BROWSER") == "1":
        return False
    if os.name != "nt" and sys.platform != "darwin":
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


def _listening_pids(port: int) -> set[int]:
    """Return PIDs listening on a TCP port, using tools available on the OS."""
    pids: set[int] = set()
    if os.name == "nt":
        commands = [[
            "powershell", "-NoProfile", "-Command",
            f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue "
            "| Select-Object -ExpandProperty OwningProcess -Unique",
        ]]
    else:
        commands = [
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            ["fuser", "-n", "tcp", f"{port}"],
        ]

    for command in commands:
        try:
            result = subprocess.run(command, capture_output=True, timeout=15)
            out = (result.stdout or b"").decode("utf-8", errors="replace")
            found = {int(token) for token in re.findall(r"\d+", out) if int(token) > 0}
            if found:
                pids.update(found)
                break
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
            continue
    return pids


def _pid_command_line(pid: int) -> str:
    """Best-effort command line lookup for a PID."""
    try:
        if os.name == "nt":
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f'(Get-CimInstance Win32_Process -Filter "ProcessId={pid}").CommandLine'],
                capture_output=True, timeout=15,
            )
        else:
            result = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                capture_output=True, timeout=15,
            )
        return (result.stdout or b"").decode("utf-8", errors="replace").strip()
    except Exception:
        return ""


def _is_navnext_process(command_line: str) -> bool:
    low = command_line.lower()
    if not low:
        return False
    root_hint = str(ROOT).lower()
    frontend_hint = str(FRONTEND).lower()
    return (
        ("uvicorn" in low and "app.main:app" in low)
        or ("vite" in low and (
            root_hint in low
            or frontend_hint in low
            or "navnext" in low
        ))
    )


def _kill_pid(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Stop-Process -Id {pid} -Force"],
            capture_output=True, timeout=15,
        )
        return
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except PermissionError:
        print(f"[main] 警告：没有权限结束 PID={pid}，请手动处理端口占用。")


def cleanup_stale_ports() -> None:
    """Kill leftover NavNext dev processes still holding ports 8000/5173.

    This prevents a stale Vite on 5173 proxying to a dead backend and returning
    HTTP 500 on login. Works on Windows, Linux and macOS.
    """
    killed = False
    for port in (8000, 5173):
        for pid in _listening_pids(port):
            if pid == os.getpid():
                continue
            cmd = _pid_command_line(pid)
            if _is_navnext_process(cmd):
                print(f"[main] 清理残留进程 PID={pid} (端口 {port})")
                _kill_pid(pid)
                killed = True
            else:
                print(f"[main] 警告：端口 {port} 被其他程序占用 (PID={pid})，启动可能失败。")
    if killed:
        time.sleep(1)


def start_processes(python: str, env: dict[str, str]) -> list[subprocess.Popen]:
    """Launch backend and frontend as child processes."""
    procs: list[subprocess.Popen] = []

    print(f"[main] 启动后端：{BACKEND_URL}")
    backend = subprocess.Popen(
        [python, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=BACKEND,
        env=env,
    )
    procs.append(backend)

    print(f"[main] 启动前端：{FRONTEND_URL}")
    npm_cmd = shutil.which("npm", path=env.get("PATH", "")) or "npm"
    # --host 0.0.0.0 makes Vite listen on IPv4 too (default is localhost / ::1),
    # so 127.0.0.1 works as printed below.
    frontend = subprocess.Popen(
        [npm_cmd, "run", "dev", "--", "--host", "0.0.0.0"],
        cwd=FRONTEND,
        env=env,
    )
    procs.append(frontend)

    return procs


def stop_processes(procs: list[subprocess.Popen]) -> None:
    """Terminate all child processes gracefully, then force-kill if needed."""
    for proc in procs:
        if proc.poll() is None:
            print(f"[main] 正在关闭进程 PID={proc.pid} ...")
            proc.terminate()
    for proc in procs:
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="启动 NavNext 前后端开发环境")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="不自动打开浏览器（SSH/无桌面环境默认也会跳过）",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    print("=" * 56)
    print(" NavNext（下一站导航）— 个人网址收藏与导航管理平台")
    print(" 收藏所需，直达所想 · Your Web, Your Way.")
    print("=" * 56)

    python = find_python()
    node_dir = find_node_dir()
    env = build_env(node_dir)
    npm_cmd = shutil.which("npm", path=env.get("PATH", ""))

    if npm_cmd is None:
        raise SystemExit(
            "[main] 未找到 Node.js/npm。请在 PATH 中安装 Node.js 20+，"
            "或把便携版 Node 放到 .tools/，也可以使用 Docker 部署。"
        )

    print(f"[main] Python : {python}")
    print(f"[main] Node   : {node_dir if node_dir else '系统 PATH'}")
    print(f"[main] npm    : {npm_cmd}")

    cleanup_stale_ports()
    ensure_database(python, env)
    ensure_frontend_deps(npm_cmd, env)
    procs = start_processes(python, env)

    print("\n[main] 前后端已启动。")
    print(f"[main] 本机访问：{FRONTEND_URL}（必须带 /navnext/ 前缀）")
    print("[main] 其他设备访问：http://<本机IP>:5173/navnext/")
    print("[main] 后端仅监听 127.0.0.1:8000，供前端代理使用，不对外暴露。")
    print("[main] 按 Ctrl+C 关闭所有服务。\n")

    # Wait until the frontend is actually accepting connections, then open it.
    import urllib.request

    for _ in range(30):
        try:
            urllib.request.urlopen(FRONTEND_URL, timeout=1)
            break
        except Exception:
            time.sleep(0.5)

    if browser_should_open(args.no_browser):
        try:
            webbrowser.open(FRONTEND_URL)
        except Exception:
            pass
    else:
        print("[main] 未检测到桌面环境或已指定 --no-browser，跳过自动打开浏览器。")

    # Both children stay in this process group; Ctrl+C reaches all of them, and
    # the finally block below guarantees cleanup on POSIX as well as Windows.
    try:
        while True:
            alive = any(p.poll() is None for p in procs)
            if not alive:
                print("[main] 所有子进程已退出。")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[main] 收到 Ctrl+C，正在关闭服务...")
    finally:
        stop_processes(procs)
        print("[main] 已全部关闭。")


if __name__ == "__main__":
    main()
