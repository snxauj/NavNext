"""Integration test for tag CRUD and bookmark-tag association."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.bookmark import Bookmark
from app.models.category import Category
from app.models.tag import Tag
from app.models.user import User

client = TestClient(app)
USERNAME = "_tag_test_admin"
PASSWORD = "TagPassw0rd!x"

db = SessionLocal()
try:
    u = db.query(User).filter(User.username == USERNAME).first()
    if u is None:
        db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    else:
        u.password_hash = hash_password(PASSWORD)
        u.is_active = True
    db.query(Bookmark).filter(Bookmark.title.like("_test_%")).delete()
    db.query(Tag).filter(Tag.name.like("_test_%")).delete()
    db.query(Category).filter(Category.name == "_tag_test_cat").delete()
    db.commit()
    cat = Category(name="_tag_test_cat", is_public=True)
    db.add(cat)
    db.commit()
    cat_id = cat.id
finally:
    db.close()

r = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
assert r.status_code == 200, r.text
H = {"X-CSRF-Token": r.cookies["navnext_csrf"]}

# Create two tags.
ids = []
for name in ("_test_AI", "_test_dev"):
    r = client.post("/api/admin/tags", headers=H, json={"name": name, "color": "#fff"})
    assert r.status_code == 200, r.text
    ids.append(r.json()["data"]["id"])

# Duplicate tag rejected.
r = client.post("/api/admin/tags", headers=H, json={"name": "_test_AI"})
assert r.status_code == 409, r.text

# Create a bookmark linked to both tags.
r = client.post(
    "/api/admin/bookmarks",
    headers=H,
    json={
        "title": "_test_Tagged",
        "url": "https://example.org/tagged",
        "category_id": cat_id,
        "tag_ids": ids,
    },
)
assert r.status_code == 200, r.text
bm = r.json()["data"]
assert {t["id"] for t in bm["tags"]} == set(ids)

# Association survives update without tag_ids.
bm_id = bm["id"]
r = client.put(f"/api/admin/bookmarks/{bm_id}", headers=H, json={"title": "_test_Tagged2"})
assert r.status_code == 200, r.text
assert len(r.json()["data"]["tags"]) == 2

# Deleting a tag removes the association but not the bookmark.
r = client.delete(f"/api/admin/tags/{ids[0]}", headers=H)
assert r.status_code == 200, r.text
r = client.get(f"/api/admin/bookmarks/{bm_id}")  # still logged in
assert r.status_code == 200, r.text
assert len(r.json()["data"]["tags"]) == 1

# Cleanup.
db = SessionLocal()
try:
    db.query(Bookmark).filter(Bookmark.title.like("_test_%")).delete()
    db.query(Tag).filter(Tag.name.like("_test_%")).delete()
    db.query(Category).filter(Category.name == "_tag_test_cat").delete()
    db.query(User).filter(User.username == USERNAME).delete()
    db.commit()
finally:
    db.close()

print("TAG INTEGRATION TEST: OK")
