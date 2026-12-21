"""Password hashing and verification.

Argon2id is the default; bcrypt is available as a fallback. Hashes are stored
with the scheme prefix so they are self-describing and future-proof.
"""
from __future__ import annotations

from app.config import settings


def hash_password(password: str) -> str:
    scheme = settings.security.password_hash_scheme
    if scheme == "argon2":
        from argon2 import PasswordHasher

        return "argon2$" + PasswordHasher().hash(password)
    if scheme == "bcrypt":
        import bcrypt

        raw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        return "bcrypt$" + raw
    raise ValueError(f"不支持的密码哈希算法: {scheme}")


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("argon2$"):
        from argon2 import PasswordHasher
        from argon2.exceptions import VerifyMismatchError

        try:
            return PasswordHasher().verify(stored[len("argon2$") :], password)
        except VerifyMismatchError:
            return False
    if stored.startswith("bcrypt$"):
        import bcrypt

        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored[len("bcrypt$") :].encode("utf-8"))
        except (ValueError, TypeError):
            return False
    return False
