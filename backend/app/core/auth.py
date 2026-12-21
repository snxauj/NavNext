"""Session token signing and CSRF helpers.

Authentication uses a signed cookie (itsdangerous) rather than storing server
state, which keeps the single-admin deployment simple. CSRF is mitigated with
the double-submit cookie pattern: a non-HttpOnly CSRF cookie must be echoed in
the X-CSRF-Token header on all state-changing requests.
"""
from __future__ import annotations

import secrets
from typing import Any

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import settings


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.app.secret_key, salt="navnext-session")


def create_session(user_id: int, username: str) -> tuple[str, str]:
    """Return (session_token, csrf_token)."""
    csrf = secrets.token_urlsafe(32)
    payload: dict[str, Any] = {"uid": user_id, "u": username, "csrf": csrf}
    return _serializer().dumps(payload), csrf


def read_session(token: str) -> dict[str, Any] | None:
    """Decode and verify a session token; None if invalid or expired."""
    try:
        data = _serializer().loads(token, max_age=settings.auth.session_max_age)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict) or "uid" not in data or "csrf" not in data:
        return None
    return data


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)
