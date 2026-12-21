#!/usr/bin/env python3
"""统一升级 NavNext 版本号（单一来源：根目录 VERSION 文件）。

用法：
    python bump_version.py 0.2.0        # 升到 0.2.0
    python bump_version.py              # 不带参数时，把各文件同步为 VERSION 的当前值

会同步：
    VERSION                       规范版本（唯一需要手动改的地方）
    frontend/package.json         npm 元数据
    frontend/package-lock.json    npm 锁文件里的两处版本字段

后端 __version__ 与前端 import.meta.env.NAVNEXT_VERSION 都在运行时/构建时
读取 VERSION，无需手动修改。改完记得同步更新 CHANGELOG.md 并打 git tag。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "VERSION"
PKG = ROOT / "frontend" / "package.json"
LOCK = ROOT / "frontend" / "package-lock.json"
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


def write_json(path: Path, data: dict) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> int:
    if len(sys.argv) > 2:
        print("用法: python bump_version.py [版本号]")
        return 2

    if len(sys.argv) == 2:
        new_version = sys.argv[1].strip()
        if not SEMVER.match(new_version):
            print(f"版本号格式不合法（需 x.y.z）: {new_version}")
            return 2
        VERSION_FILE.write_text(new_version + "\n", encoding="utf-8")
        print(f"VERSION -> {new_version}")
    else:
        new_version = VERSION_FILE.read_text(encoding="utf-8").strip()
        print(f"按 VERSION 当前值同步: {new_version}")

    if PKG.is_file():
        pkg = json.loads(PKG.read_text(encoding="utf-8"))
        pkg["version"] = new_version
        write_json(PKG, pkg)
        print(f"已同步 {PKG.relative_to(ROOT)}")

    if LOCK.is_file():
        lock = json.loads(LOCK.read_text(encoding="utf-8"))
        lock["version"] = new_version
        if isinstance(lock.get("packages"), dict) and "" in lock["packages"]:
            lock["packages"][""]["version"] = new_version
        write_json(LOCK, lock)
        print(f"已同步 {LOCK.relative_to(ROOT)}")

    print("完成。下一步：更新 CHANGELOG.md，然后 git tag v" + new_version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
