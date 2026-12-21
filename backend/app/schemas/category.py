"""Category Pydantic schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CategoryBase(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    parent_id: int | None = None
    sort_order: int = 0
    is_public: bool = True
    icon: str | None = None


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    parent_id: int | None = None
    sort_order: int | None = None
    is_public: bool | None = None
    icon: str | None = None


class CategoryOut(BaseModel):
    id: int
    name: str
    description: str
    parent_id: int | None
    sort_order: int
    is_public: bool
    icon: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CategoryTreeNode(CategoryOut):
    children: list["CategoryTreeNode"] = []
