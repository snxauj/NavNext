"""ORM models package.

Importing this package registers all tables on Base.metadata, which Alembic
uses for autogeneration.
"""
from app.models.base import TimestampMixin
from app.models.bookmark import Bookmark
from app.models.bookmark_tag import bookmark_tags
from app.models.category import Category
from app.models.operation_log import OperationLog
from app.models.setting import Setting
from app.models.tag import Tag
from app.models.theme import Theme
from app.models.user import User

__all__ = [
    "TimestampMixin",
    "Bookmark",
    "bookmark_tags",
    "Category",
    "OperationLog",
    "Setting",
    "Tag",
    "Theme",
    "User",
]
