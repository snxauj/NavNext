"""Shared FastAPI dependencies for authentication and CSRF."""
from __future__ import annotations

from hmac import compare_digest
from typing import Generator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.auth import read_session
from app.database import get_db
from app.models.user import User

CSRF_HEADER = "X-CSRF-Token"
CSRF_COOKIE = "navnext_csrf"


def get_current_user(
    request: Request,
    db: Generator[Session, None, None] = Depends(get_db),
) -> User:
    """Require a valid session; return the active admin user."""
    token = request.cookies.get(settings.auth.session_cookie_name)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录")

    session = read_session(token)
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="会话无效或已过期")

    user = db.get(User, int(session["uid"]))
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账户不可用")
    return user


def get_optional_user(
    request: Request,
    db: Generator[Session, None, None] = Depends(get_db),
) -> User | None:
    """Return the logged-in admin or None. Never raises for anonymous users."""
    token = request.cookies.get(settings.auth.session_cookie_name)
    if not token:
        return None
    session = read_session(token)
    if session is None:
        return None
    user = db.get(User, int(session["uid"]))
    if user is None or not user.is_active:
        return None
    return user


def verify_csrf(request: Request) -> None:
    """Double-submit CSRF check for state-changing admin requests."""
    cookie_token = request.cookies.get(CSRF_COOKIE)
    header_token = request.headers.get(CSRF_HEADER)
    if not cookie_token or not header_token or not compare_digest(cookie_token, header_token):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF 校验失败")
    # Additionally bind the CSRF cookie to the session when logged in.
    session_token = request.cookies.get(settings.auth.session_cookie_name)
    if session_token:
        session = read_session(session_token)
        if session and not compare_digest(str(session["csrf"]), cookie_token):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF 校验失败")
