"""Integration test for OneNav import, batch reorder, category icons and /data serving."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import DATA_DIR
from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.bookmark import Bookmark
from app.models.category import Category
from app.models.user import User

client = TestClient(app)
USERNAME = "_import_test_admin"
PASSWORD = "ImportPassw0rd!x"

# --- Bootstrap admin and clean slate -------------------------------------
db = SessionLocal()
try:
    u = db.query(User).filter(User.username == USERNAME).first()
    if u is None:
        db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    else:
        u.password_hash = hash_password(PASSWORD)
        u.is_active = True
    db.query(Bookmark).filter(Bookmark.title.like("_imp_%")).delete()
    db.query(Category).filter(Category.name.like("_imp_%")).delete()
    db.commit()
finally:
    db.close()

r = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
assert r.status_code == 200, r.text
H = {"X-CSRF-Token": r.cookies["navnext_csrf"]}

PAYLOAD = {
    "type": "onenav",
    "version": 1,
    "categories": [
        {
            "name": "_imp_root",
            "description": "root notes",
            "links": [
                {
                    "title": "_imp_GitHub",
                    "url": "https://GitHub.example:443/login",
                    "description": "user=admin pwd=SECRET1",
                    "backup_url": "https://backup.example",
                    "sort_order": 3,
                }
            ],
            "children": [
                {
                    "name": "_imp_child",
                    "description": "child notes",
                    "links": [
                        {
                            "title": "_imp_ChildLink",
                            "url": "https://child.example",
                            "description": "SECRET2",
                        }
                    ],
                }
            ],
        }
    ],
}

# --- First import: create a 2-level tree with 2 links --------------------
r = client.post("/api/admin/import/onenav", headers=H, json=PAYLOAD)
assert r.status_code == 200, r.text
body = r.json()
assert body["code"] == 0, body
stats = body["data"]
assert stats["categories_created"] == 2, stats
assert stats["categories_reused"] == 0, stats
assert stats["bookmarks_created"] == 2, stats
assert stats["bookmarks_skipped"] == 0, stats
assert stats["errors"] == [], stats

db = SessionLocal()
try:
    root = db.query(Category).filter(Category.name == "_imp_root").one()
    child = db.query(Category).filter(Category.name == "_imp_child").one()
    assert child.parent_id == root.id, "nested category not linked to parent"
    assert child.is_public is True and root.is_public is True
    bm = db.query(Bookmark).filter(Bookmark.title == "_imp_GitHub").one()
    assert bm.private_description == "user=admin pwd=SECRET1"
    assert bm.public_description == ""
    assert bm.is_private is False, "imported link must be public on the home page"
    assert bm.backup_url == "https://backup.example"
    assert bm.sort_order == 3
    assert bm.category_id == root.id
    root_id, child_id, bm_id = root.id, child.id, bm.id
finally:
    db.close()

# --- Second import: categories reused, normalized URL dedup --------------
r = client.post("/api/admin/import/onenav", headers=H, json=PAYLOAD)
assert r.status_code == 200, r.text
stats2 = r.json()["data"]
assert stats2["categories_created"] == 0, stats2
assert stats2["categories_reused"] == 2, stats2
assert stats2["bookmarks_created"] == 0, stats2
assert stats2["bookmarks_skipped"] == 2, stats2
assert stats2["errors"] == [], stats2

# --- Public home shows the links but never the private description -------
anon = TestClient(app)
r = anon.get("/api/public/bookmarks")
assert r.status_code == 200, r.text
public_bms = {b["title"]: b for b in r.json()["data"]}
assert "_imp_GitHub" in public_bms, "imported link missing from public home"
assert all("private_description" not in b for b in public_bms.values())

r = client.get(f"/api/public/bookmarks/{bm_id}")
assert r.json()["data"]["private_description"] == "user=admin pwd=SECRET1"

r = anon.get("/api/public/categories?tree=true")
assert r.status_code == 200, r.text
root_node = next(n for n in r.json()["data"] if n["id"] == root_id)
assert any(c["id"] == child_id for c in root_node["children"]), "tree nesting lost"

# --- Bookmark reorder ----------------------------------------------------
r = client.post(
    "/api/admin/bookmarks/reorder",
    headers=H,
    json={"items": [{"id": bm_id, "category_id": child_id, "sort_order": 42}]},
)
assert r.status_code == 200, r.text
assert r.json()["message"] == "排序已保存"
db = SessionLocal()
try:
    moved = db.get(Bookmark, bm_id)
    assert moved.category_id == child_id and moved.sort_order == 42
finally:
    db.close()

r = client.post(
    "/api/admin/bookmarks/reorder",
    headers=H,
    json={"items": [{"id": 99999999, "category_id": child_id, "sort_order": 1}]},
)
assert r.status_code == 404, r.text
r = client.post(
    "/api/admin/bookmarks/reorder",
    headers=H,
    json={"items": [{"id": bm_id, "category_id": 99999999, "sort_order": 1}]},
)
assert r.status_code == 400, r.text

# --- Category reorder (cycle guard + success) ----------------------------
r = client.post(
    "/api/admin/categories/reorder",
    headers=H,
    json={"items": [{"id": root_id, "parent_id": child_id, "sort_order": 0}]},
)
assert r.status_code == 400, r.text  # would create a cycle
r = client.post(
    "/api/admin/categories/reorder",
    headers=H,
    json={"items": [{"id": root_id, "parent_id": None, "sort_order": 7}]},
)
assert r.status_code == 200, r.text
db = SessionLocal()
try:
    assert db.get(Category, root_id).sort_order == 7
finally:
    db.close()

# --- Category icon upload, static serving, delete ------------------------
png_bytes = b"\x89PNG\r\n\x1a\n" + b"_imp_test_icon_"
r = client.post(
    "/api/admin/categories/icon",
    headers=H,
    files={"file": ("cat.png", png_bytes, "image/png")},
)
assert r.status_code == 200, r.text
icon_path = r.json()["data"]["icon_path"]
assert icon_path.startswith("data/icons/"), icon_path
filename = icon_path.rsplit("/", 1)[-1]

r = anon.get(f"/data/icons/{filename}")
assert r.status_code == 200, r.text
assert r.content == png_bytes, "static mount did not serve the uploaded icon"

r = client.delete("/api/admin/categories/icon", headers=H, params={"filename": filename})
assert r.status_code == 200, r.text
assert not (DATA_DIR / "icons" / filename).exists()
assert anon.get(f"/data/icons/{filename}").status_code == 404

# --- Cleanup -------------------------------------------------------------
db = SessionLocal()
try:
    db.query(Bookmark).filter(Bookmark.title.like("_imp_%")).delete()
    db.query(Category).filter(Category.name.like("_imp_%")).delete()
    db.query(User).filter(User.username == USERNAME).delete()
    db.commit()
finally:
    db.close()

print("IMPORT / REORDER / ICON INTEGRATION TEST: OK")
