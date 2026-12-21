"""Auth-related Pydantic schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: int
    username: str

    model_config = {"from_attributes": True}


class UserDetailOut(UserOut):
    is_active: bool = True
    last_login_at: datetime | None = None
    created_at: datetime | None = None
