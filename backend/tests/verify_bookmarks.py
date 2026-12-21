"""Integration test for bookmark CRUD and URL dedup."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.bookmark import Bookmark
from app.models.category import Category
from app.models.user import User
from app.utils.url import normalize_url

# --- URL normalization unit checks ---
assert normalize_url("  HTTPS://Example.COM:443/Path  ") == "https://example.com/Path"
assert normalize_url("http://EXAMPLE.com:80") == "http://example.com/"
# query params and path case must be preserved
assert normalize_url("https://a.com/A?X=1&y=2") == "https://a.com/A?X=1&y=2"
assert normalize_url("https://a.com/A?x=1") != normalize_url("https://a.com/A?X=1")

client = TestClient(app)
USERNAME = "_bm_test_admin"
PASSWORD = "BmPassw0rd!x"

db = SessionLocal()
try:
    u = db.query(User).filter(User.username == USERNAME).first()
    if u is None:
        db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    else:
        u.password_hash = hash_password(PASSWORD)
        u.is_active = True
    db.query(Bookmark).filter(Bookmark.title.like("_test_%")).delete()
    db.query(Category).filter(Category.name == "_bm_test_cat").delete()
    db.commit()
    cat = Category(name="_bm_test_cat", is_public=True)
    db.add(cat)
    db.commit()
    cat_id = cat.id
finally:
    db.close()

r = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
assert r.status_code == 200, r.text
H = {"X-CSRF-Token": r.cookies["navnext_csrf"]}

def create(title, url, **extra):
    return client.post(
        "/api/admin/bookmarks",
        headers=H,
        json={"title": title, "url": url, "category_id": cat_id, **extra},
    )

# Create a bookmark with all dual-description fields.
r = create(
    "_test_GitHub",
    "https://bm-test-github.example",
    backup_url="https://gitee.com",
    icon_path="data/icons/_test_icon.png",
    public_description="public info",
    private_description="SECRET token",
    is_private=True,
)
assert r.status_code == 200, r.text
bm = r.json()["data"]
assert bm["private_description"] == "SECRET token"
assert bm["icon_path"] == "data/icons/_test_icon.png", "create-time icon_path was dropped"
assert "private_description" in bm  # admin sees it
bm_id = bm["id"]

# Duplicate detection: host case + default port + whitespace should be caught.
r = create("_test_Duplicate", "  HTTPS://BM-TEST-GITHUB.EXAMPLE:443/  ")
assert r.status_code == 409, r.text

# Query params difference is NOT a duplicate.
r = create("_test_WithQuery", "https://bm-test-github.example/?ref=nav")
assert r.status_code == 200, r.text

# Update preserves private description when not touched.
r = client.put(
    f"/api/admin/bookmarks/{bm_id}",
    headers=H,
    json={"title": "_test_GitHub_renamed"},
)
assert r.status_code == 200, r.text
assert r.json()["data"]["private_description"] == "SECRET token"

# FTS index should have been updated by the trigger.
from sqlalchemy import text as sql_text

db = SessionLocal()
try:
    rows = db.execute(
        sql_text("SELECT rowid FROM bookmark_fts WHERE bookmark_fts MATCH 'renamed'")
    ).all()
    assert (bm_id,) in rows, f"FTS not synced on bookmark update: {rows}"
finally:
    db.close()

# Delete.
r = client.delete(f"/api/admin/bookmarks/{bm_id}", headers=H)
assert r.status_code == 200, r.text
anon = TestClient(app)
r = anon.get(f"/api/admin/bookmarks/{bm_id}")
assert r.status_code == 401, r.text  # needs auth

# Cleanup.
db = SessionLocal()
try:
    db.query(Bookmark).filter(Bookmark.title.like("_test_%")).delete()
    db.query(Category).filter(Category.name == "_bm_test_cat").delete()
    db.query(User).filter(User.username == USERNAME).delete()
    db.commit()
finally:
    db.close()

print("BOOKMARK INTEGRATION TEST: OK")
