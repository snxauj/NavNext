"""Verify FTS5 sync triggers keep the index consistent with bookmarks."""
from __future__ import annotations

import sqlite3

from app.config import settings

conn = sqlite3.connect(settings.database_path)
conn.execute("PRAGMA foreign_keys=ON")

# Insert a temporary category + bookmark with a private description.
conn.execute("INSERT INTO categories (name, is_public) VALUES ('_fts_test_cat', 1)")
cat_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
conn.execute(
    "INSERT INTO bookmarks (title, url, public_description, private_description, category_id) "
    "VALUES ('GitHub代码托管测试', 'https://github.com', 'public words', 'SECRET_PRIVATE_TOKEN_ABC', ?)",
    (cat_id,),
)
bm_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

# FTS should find it by public fields (trigram tokenizer needs >=3 chars).
rows = conn.execute(
    "SELECT rowid FROM bookmark_fts WHERE bookmark_fts MATCH ?", ('GitHub',)
).fetchall()
assert (bm_id,) in rows, f"insert trigger failed: {rows}"

# Private description must NOT be searchable via the FTS index.
rows_private = conn.execute(
    "SELECT rowid FROM bookmark_fts WHERE bookmark_fts MATCH ?", ('SECRET_PRIVATE_TOKEN_ABC',)
).fetchall()
assert (bm_id,) not in rows_private, "private_description leaked into FTS index!"

# Update title -> trigger should refresh index. Search terms that appear only
# in title (not in URL) to avoid false positives from the URL column.
conn.execute("UPDATE bookmarks SET title='GitLab私有仓库测试' WHERE id=?", (bm_id,))
rows = conn.execute(
    "SELECT rowid FROM bookmark_fts WHERE bookmark_fts MATCH ?", ('私有仓库',)
).fetchall()
assert (bm_id,) in rows, f"update trigger failed: {rows}"
rows_old = conn.execute(
    "SELECT rowid FROM bookmark_fts WHERE bookmark_fts MATCH ?", ('代码托管',)
).fetchall()
assert (bm_id,) not in rows_old, "stale title remained in FTS index!"

# Delete -> trigger should remove from index.
conn.execute("DELETE FROM bookmarks WHERE id=?", (bm_id,))
rows = conn.execute(
    "SELECT rowid FROM bookmark_fts WHERE bookmark_fts MATCH ?", ('私有仓库',)
).fetchall()
assert (bm_id,) not in rows, f"delete trigger failed: {rows}"

conn.execute("DELETE FROM categories WHERE id=?", (cat_id,))
conn.commit()
conn.close()
print("FTS TRIGGER VERIFICATION: OK")
