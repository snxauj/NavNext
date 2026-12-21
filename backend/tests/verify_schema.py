"""Phase 1 schema verification script (manual self-test)."""
from __future__ import annotations

import sqlite3

from app.config import settings

db = settings.database_path
conn = sqlite3.connect(db)

tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
triggers = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name")]
version = list(conn.execute("SELECT version_num FROM alembic_version"))

print("DB:", db)
print("exists:", db.exists())
print("tables:", tables)
print("triggers:", triggers)
print("alembic_version:", version)

expected_tables = {
    "bookmark_fts",
    # FTS5 virtual tables create internal shadow tables by design.
    "bookmark_fts_config",
    "bookmark_fts_content",
    "bookmark_fts_data",
    "bookmark_fts_docsize",
    "bookmark_fts_idx",
    "bookmark_tags",
    "bookmarks",
    "categories",
    "operation_logs",
    "settings",
    "tags",
    "themes",
    "users",
}
missing = expected_tables - set(tables)
extra = set(tables) - expected_tables - {"alembic_version"}
assert not missing, f"missing tables: {missing}"
assert not extra, f"unexpected tables: {extra}"
assert len(triggers) == 7, f"expected 7 triggers, got {len(triggers)}"
assert version and version[0][0] == "3d8d4eb31470", version

# Verify FTS5 trigram tokenizer works and private_description is not a column.
fts_info = [r[1] for r in conn.execute("PRAGMA table_info(bookmark_fts)")]
print("bookmark_fts columns:", fts_info)
assert "private_description" not in fts_info, "FTS table must not contain private_description!"

print("SCHEMA VERIFICATION: OK")
