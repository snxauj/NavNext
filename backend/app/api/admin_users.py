"""Admin account management: list accounts, create accounts, reset passwords."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf
from app.core.security import hash_password
from app.database import get_db
from app.models.user import User
from app.schemas.auth import UserDetailOut
from app.schemas.response import ok

router = APIRouter(prefix="/admin/users", tags=["admin-users"])

MIN_PASSWORD_LENGTH = 8


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class PasswordUpdateRequest(BaseModel):
    new_password: str = Field(min_length=1, max_length=256)


@router.get("")
def list_users(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    users = db.query(User).order_by(User.id.asc()).all()
    return ok([UserDetailOut.model_validate(u).model_dump(mode="json") for u in users])


@router.post("", dependencies=[Depends(verify_csrf)])
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    username = payload.username.strip()
    if len(username) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名至少 2 个字符")
    if len(payload.password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"密码长度至少 {MIN_PASSWORD_LENGTH} 位",
        )
    exists = db.query(User).filter(User.username == username).first()
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名已存在")
    user = User(username=username, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return ok(UserDetailOut.model_validate(user).model_dump(mode="json"), "账号已创建")


@router.put("/{user_id}/password", dependencies=[Depends(verify_csrf)])
def update_user_password(
    user_id: int,
    payload: PasswordUpdateRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    if len(payload.new_password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"密码长度至少 {MIN_PASSWORD_LENGTH} 位",
        )
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return ok(message="密码已重置")


@router.delete("/{user_id}", dependencies=[Depends(verify_csrf)])
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    if user.id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能删除当前登录的账号")
    db.delete(user)
    db.commit()
    return ok(message="账号已删除")
