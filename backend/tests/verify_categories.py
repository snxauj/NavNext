"""Integration test for category CRUD, tree, cycle prevention, public visibility."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.category import Category
from app.models.user import User

client = TestClient(app)
USERNAME = "_cat_test_admin"
PASSWORD = "CatPassw0rd!x"

# Bootstrap admin + clean slate for test categories.
db = SessionLocal()
try:
    u = db.query(User).filter(User.username == USERNAME).first()
    if u is None:
        db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    else:
        u.password_hash = hash_password(PASSWORD)
        u.is_active = True
    db.query(Category).filter(Category.name.like("_test_%")).delete()
    db.commit()
finally:
    db.close()

r = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
assert r.status_code == 200, r.text
csrf = r.cookies["navnext_csrf"]
H = {"X-CSRF-Token": csrf}

# Create a 3-level tree: root -> child -> grandchild, plus a private branch.
def create(name, parent_id=None, is_public=True):
    return client.post(
        "/api/admin/categories",
        headers=H,
        json={"name": name, "parent_id": parent_id, "is_public": is_public},
    )

r = create("_test_root")
assert r.status_code == 200, r.text
root = r.json()["data"]["id"]
r = create("_test_child", root)
assert r.status_code == 200, r.text
child = r.json()["data"]["id"]
r = create("_test_grand", child)
assert r.status_code == 200, r.text
grand = r.json()["data"]["id"]
r = create("_test_private", root, is_public=False)
assert r.status_code == 200, r.text
private = r.json()["data"]["id"]
r = create("_test_private_child", private, is_public=True)
assert r.status_code == 200, r.text
private_child = r.json()["data"]["id"]

# Tree endpoint returns nesting.
r = client.get("/api/admin/categories?tree=true")
assert r.status_code == 200, r.text
tree = r.json()["data"]
root_node = next(n for n in tree if n["id"] == root)
assert any(c["id"] == child for c in root_node["children"])

# Cycle prevention: root cannot be moved under its own grandchild.
r = client.put(f"/api/admin/categories/{root}", headers=H, json={"parent_id": grand})
assert r.status_code == 400, r.text

# Self-parent prevented.
r = client.put(f"/api/admin/categories/{root}", headers=H, json={"parent_id": root})
assert r.status_code == 400, r.text

# Anonymous public view must NOT include private category or its public child.
anon = TestClient(app)
r = anon.get("/api/public/categories?tree=false")
assert r.status_code == 200, r.text
public_ids = {c["id"] for c in r.json()["data"]}
assert private not in public_ids, "private category leaked"
assert private_child not in public_ids, "child of private category leaked"
assert root in public_ids and child in public_ids

# Logged-in public view DOES include private categories (private content is
# visible to the admin after login).
r = client.get("/api/public/categories?tree=false")
assert r.status_code == 200, r.text
logged_in_ids = {c["id"] for c in r.json()["data"]}
assert private in logged_in_ids, "logged-in user cannot see private category"
assert private_child in logged_in_ids, "logged-in user cannot see child of private category"

# Anonymous cannot use admin endpoints (fresh client with no cookies).
r = anon.get("/api/admin/categories")
assert r.status_code == 401, r.text

# Cleanup.
db = SessionLocal()
try:
    db.query(Category).filter(Category.name.like("_test_%")).delete()
    db.query(User).filter(User.username == USERNAME).delete()
    db.commit()
finally:
    db.close()

print("CATEGORY INTEGRATION TEST: OK")
