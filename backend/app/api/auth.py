"""Authentication endpoints: login, logout, current user."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CSRF_COOKIE, get_current_user, verify_csrf
from app.config import settings
from app.core.auth import create_session
from app.core.security import hash_password, verify_password
from app.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, UserOut
from app.schemas.response import ok

router = APIRouter(prefix="/auth", tags=["auth"])

MIN_PASSWORD_LENGTH = 8


class ChangePasswordRequest(BaseModel):
    new_password: str = Field(min_length=1, max_length=256)


def _set_session_cookies(response: JSONResponse, session_token: str, csrf_token: str) -> None:
    auth = settings.auth
    response.set_cookie(
        key=auth.session_cookie_name,
        value=session_token,
        max_age=auth.session_max_age,
        httponly=True,
        samesite="lax",
        secure=auth.cookie_secure,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=csrf_token,
        max_age=auth.session_max_age,
        httponly=False,  # readable by JS so it can echo the header
        samesite="lax",
        secure=auth.cookie_secure,
        path="/",
    )


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> JSONResponse:
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")

    session_token, csrf_token = create_session(user.id, user.username)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    response = JSONResponse(content=ok(UserOut.model_validate(user).model_dump(), "登录成功"))
    _set_session_cookies(response, session_token, csrf_token)
    return response


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def logout() -> JSONResponse:
    response = JSONResponse(content=ok(message="已退出登录"))
    response.delete_cookie(settings.auth.session_cookie_name, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return ok(UserOut.model_validate(user).model_dump())


@router.put("/password", dependencies=[Depends(verify_csrf)])
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Change the signed-in user's own password (login session is the auth proof)."""
    if len(payload.new_password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"密码长度至少 {MIN_PASSWORD_LENGTH} 位",
        )
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return ok(message="密码已修改")
