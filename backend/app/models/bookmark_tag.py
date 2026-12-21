"""bookmark_tags association table (many-to-many: bookmarks <-> tags)."""
from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Table
from sqlalchemy.types import Integer

from app.database import Base

bookmark_tags = Table(
    "bookmark_tags",
    Base.metadata,
    Column("bookmark_id", Integer, ForeignKey("bookmarks.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)
