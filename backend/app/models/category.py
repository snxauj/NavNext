"""Category model with unlimited nesting (self-referential parent_id)."""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.bookmark import Bookmark


class Category(TimestampMixin, Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    icon: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Self-referential tree
    parent: Mapped["Category | None"] = relationship(
        "Category", remote_side=[id], back_populates="children", foreign_keys=[parent_id]
    )
    children: Mapped[list["Category"]] = relationship(
        "Category", back_populates="parent", cascade="all, delete-orphan", foreign_keys=[parent_id]
    )

    bookmarks: Mapped[list["Bookmark"]] = relationship(
        "Bookmark", back_populates="category", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Category(id={self.id}, name={self.name!r}, parent_id={self.parent_id})>"
