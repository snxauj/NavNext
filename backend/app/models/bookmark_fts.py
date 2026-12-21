"""FTS5 full-text search virtual table (query-side definition).

The virtual table and its sync triggers are created with raw SQL in the Alembic
migration (SQLAlchemy cannot emit ``CREATE VIRTUAL TABLE ... USING fts5(...)``).
This module exposes a lightweight Table for SELECT queries only.

Security design: the index stores only public-safe fields plus the bookmark id.
``private_description`` is deliberately NOT indexed so that the FTS index can
never leak private text. Admin search over private descriptions is performed by
querying the bookmarks table directly (with auth), not through this index.
"""
from __future__ import annotations

from sqlalchemy import Column, Integer, Table, Text

from app.database import Base

# Reflecting an FTS5 table via ORM is not fully supported; we declare a plain
# Table solely so services can build SELECT statements against it.
bookmark_fts = Table(
    "bookmark_fts",
    Base.metadata,
    Column("rowid", Integer, primary_key=True),
    Column("title", Text),
    Column("url", Text),
    Column("backup_url", Text),
    Column("public_description", Text),
    Column("category_name", Text),
    Column("tags", Text),
    extend_existing=True,
    prefixes=["VIRTUAL"],
    sqlite_autoincrement=False,
)
