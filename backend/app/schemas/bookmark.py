"""Bookmark Pydantic schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl

from app.schemas.tag import TagOut


class BookmarkBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    url: str = Field(min_length=1)
    urls: list[str] = []
    backup_url: str | None = None
    icon_path: str | None = None
    category_id: int
    sort_order: int = 0
    is_private: bool = False
    public_description: str = ""
    private_description: str = ""
    icon_url: str | None = None
    tag_ids: list[int] = []
    tag_names: list[str] = []


class BookmarkCreate(BookmarkBase):
    pass


class BookmarkUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    url: str | None = None
    urls: list[str] | None = None
    backup_url: str | None = None
    category_id: int | None = None
    sort_order: int | None = None
    is_private: bool | None = None
    public_description: str | None = None
    private_description: str | None = None
    icon_url: str | None = None
    icon_path: str | None = None
    tag_ids: list[int] | None = None
    tag_names: list[str] | None = None


class BookmarkOut(BaseModel):
    """Public-safe output: never includes private_description."""

    id: int
    title: str
    url: str
    urls: list[str] = []
    backup_url: str | None
    icon_path: str | None
    icon_url: str | None
    category_id: int
    sort_order: int
    is_private: bool
    public_description: str
    created_at: datetime
    updated_at: datetime
    tags: list[TagOut] = []

    model_config = {"from_attributes": True}


class AdminBookmarkOut(BookmarkOut):
    """Admin output: adds private fields."""

    private_description: str = ""
