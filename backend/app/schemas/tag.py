"""Tag Pydantic schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class TagBase(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    color: str | None = None
    sort_order: int = 0


class TagCreate(TagBase):
    pass


class TagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    color: str | None = None
    sort_order: int | None = None


class TagOut(BaseModel):
    id: int
    name: str
    color: str | None
    sort_order: int
    created_at: datetime

    model_config = {"from_attributes": True}
