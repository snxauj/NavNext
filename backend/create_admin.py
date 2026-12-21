"""Create or reset the administrator account (single-admin mode).

Usage:
    python create_admin.py --username admin --password 'your-strong-password'

If the username exists, its password is updated. This is the only supported
way to bootstrap/repair the admin account; there is no public registration.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.database import SessionLocal
from app.models.user import User


def main() -> None:
    parser = argparse.ArgumentParser(description="创建或重置 NavNext 管理员账户")
    parser.add_argument("--username", required=True, help="管理员用户名")
    parser.add_argument("--password", required=True, help="管理员密码")
    args = parser.parse_args()

    if len(args.password) < 8:
        sys.exit("密码长度至少 8 位。")

    db = SessionLocal()
    try:
        user = db.execute(select(User).where(User.username == args.username)).scalar_one_or_none()
        if user is None:
            user = User(username=args.username, password_hash=hash_password(args.password))
            db.add(user)
            action = "已创建"
        else:
            user.password_hash = hash_password(args.password)
            user.is_active = True
            action = "已更新密码"
        db.commit()
        print(f"管理员账户 {args.username!r} {action}。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
