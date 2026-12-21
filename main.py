"""NavNext（下一站导航）一键启动脚本。

运行方式：
    python main.py

同时启动：
  - 后端 FastAPI  -> 仅 127.0.0.1:8000（内部代理用，不对外暴露、无 API 文档）
  - 前端 Vite     -> http://127.0.0.1:5173/navnext/

按 Ctrl+C 同时关闭前后端。

设计要点：
  - 使用运行本脚本的 Python 解释器（sys.executable），并兼容 Windows Store 别名。
  - 优先使用项目 .tools/ 下的便携版 Node.js，找不到时回退到系统 PATH。
  - 首次运行时执行 Alembic 迁移创建数据库；已存在则不重复迁移、不重置数据。
"""
from __future__ import annotations

import os
import shutil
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
    """Locate the portable Node.js installation under .tools/."""
    tools = ROOT / ".tools"
    if tools.exists():
        candidates = sorted(tools.glob("node-v*-win-x64"), reverse=True)
        for d in candidates:
            if (d / "node.exe").exists() and (d / "npm.cmd").exists():
                return d
    return None


def build_env(node_dir: Path | None) -> dict[str, str]:
    env = os.environ.copy()
    if node_dir is not None:
        env["PATH"] = str(node_dir) + os.pathsep + env.get("PATH", "")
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


def cleanup_stale_ports() -> None:
    """Kill leftover NavNext dev processes still holding ports 8000/5173.

    This prevents the exact failure mode where a stale Vite on 5173 proxies to
    a dead backend and returns HTTP 500 on login.
    """
    for port in (8000, 5173):
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue "
                 "| Select-Object -ExpandProperty OwningProcess -Unique"],
                capture_output=True, timeout=15,
            )
            out = (result.stdout or b"").decode("utf-8", errors="replace").strip()
        except Exception:
            continue
        for pid in out.split():
            pid = pid.strip()
            if not pid or pid == "0":
                continue
            try:
                result = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     f'(Get-CimInstance Win32_Process -Filter "ProcessId={pid}").CommandLine'],
                    capture_output=True, timeout=15,
                )
                # Windows console output may be GBK; decode defensively.
                cmd = (result.stdout or b"").decode("utf-8", errors="replace").strip()
            except Exception:
                cmd = ""
            low = cmd.lower()
            # Our backend: uvicorn running our app; our frontend: vite under this project.
            is_ours = (
                ("uvicorn" in low and "app.main" in low)
                or ("vite" in low and "NavNext" in low)
            )
            if is_ours:
                print(f"[main] 清理残留进程 PID={pid} (端口 {port})")
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", f"Stop-Process -Id {pid} -Force"],
                    capture_output=True, timeout=15,
                )
            else:
                print(f"[main] 警告：端口 {port} 被其他程序占用 (PID={pid})，启动可能失败。")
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


def main() -> None:
    print("=" * 56)
    print(" NavNext（下一站导航）— 个人网址收藏与导航管理平台")
    print(" 收藏所需，直达所想 · Your Web, Your Way.")
    print("=" * 56)

    python = find_python()
    node_dir = find_node_dir()
    if node_dir is None and shutil.which("npm") is None:
        raise SystemExit(
            "[main] 未找到 Node.js/npm。请确认 .tools/ 下存在便携版 Node，"
            "或将 Node.js 加入系统 PATH。"
        )
    print(f"[main] Python : {python}")
    print(f"[main] Node   : {node_dir if node_dir else '系统 PATH'}")

    env = build_env(node_dir)
    cleanup_stale_ports()
    ensure_database(python, env)
    procs = start_processes(python, env)

    print("\n[main] 前后端已启动。")
    print(f"[main] 访问前台：{FRONTEND_URL}（必须带 /navnext/ 前缀）")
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
    try:
        webbrowser.open(FRONTEND_URL)
    except Exception:
        pass

    # Forward Ctrl+C on Windows: children are in the same process group by
    # default, so a KeyboardInterrupt here means we should clean up ourselves.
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
