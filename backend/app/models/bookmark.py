"""Bookmark model: URL, icons, dual descriptions, privacy flag."""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.tag import Tag


class Bookmark(TimestampMixin, Base):
    __tablename__ = "bookmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    backup_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    icon_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    public_description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    private_description: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)

    category: Mapped["Category"] = relationship("Category", back_populates="bookmarks")
    tags: Mapped[list["Tag"]] = relationship(
        "Tag", secondary="bookmark_tags", back_populates="bookmarks"
    )

    @property
    def urls(self) -> list[str]:
        """All URLs in order; the first is also stored in ``url``."""
        from app.utils.url import unpack_urls

        return unpack_urls(self.url, self.backup_url)

    def __repr__(self) -> str:
        return f"<Bookmark(id={self.id}, title={self.title!r}, is_private={self.is_private})>"
