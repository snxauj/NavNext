"""Critical permission test: anonymous API must not leak private data."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import SessionLocal
from app.main import app
from app.models.bookmark import Bookmark
from app.models.category import Category
from app.models.user import User

admin_client = TestClient(app)
anon_client = TestClient(app)
USERNAME = "_perm_test_admin"
PASSWORD = "PermPassw0rd!x"

db = SessionLocal()
try:
    u = db.query(User).filter(User.username == USERNAME).first()
    if u is None:
        db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    else:
        u.password_hash = hash_password(PASSWORD)
        u.is_active = True
    db.query(Bookmark).filter(Bookmark.title.like("_test_%")).delete()
    db.query(Category).filter(Category.name.like("_perm_%")).delete()
    db.commit()

    pub = Category(name="_perm_pub", is_public=True)
    priv = Category(name="_perm_priv", is_public=False)
    db.add_all([pub, priv])
    db.commit()
    pub_id, priv_id = pub.id, priv.id

    b_pub = Bookmark(title="_test_public", url="https://pub.example", category_id=pub_id,
                     public_description="pub desc", private_description="SECRET_PUB")
    b_priv = Bookmark(title="_test_private", url="https://priv.example", category_id=pub_id,
                      is_private=True, private_description="SECRET_PRIVATE")
    b_cat = Bookmark(title="_test_inprivcat", url="https://cat.example", category_id=priv_id,
                     is_private=False, private_description="SECRET_CAT")
    db.add_all([b_pub, b_priv, b_cat])
    db.commit()
    # Capture real ids (the DB may already contain seed bookmarks with small ids).
    pub_bm_id, priv_bm_id = b_pub.id, b_priv.id
finally:
    db.close()

try:
    # --- Anonymous list ---
    r = anon_client.get("/api/public/bookmarks")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    titles = {b["title"] for b in data}
    assert "_test_public" in titles
    assert "_test_private" not in titles, "private bookmark leaked!"
    assert "_test_inprivcat" not in titles, "bookmark in private category leaked!"
    for b in data:
        assert "private_description" not in b, "private_description field present in public response!"

    # --- Anonymous detail of private bookmark -> 404 ---
    r = anon_client.get(f"/api/public/bookmarks/{priv_bm_id}")
    assert r.status_code == 404 or r.json()["code"] == 404, r.text

    # --- Anonymous detail of public bookmark has no private field ---
    r = anon_client.get(f"/api/public/bookmarks/{pub_bm_id}")
    assert r.status_code == 200, r.text
    assert "private_description" not in r.json()["data"]

    # --- Admin sees everything incl. private_description ---
    r = admin_client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
    assert r.status_code == 200, r.text
    r = admin_client.get("/api/public/bookmarks")
    data = r.json()["data"]
    test_items = [b for b in data if b["title"].startswith("_test_")]
    assert len(test_items) == 3, len(test_items)
    assert any(b.get("private_description") == "SECRET_PRIVATE" for b in test_items)

    print("PUBLIC PERMISSION TEST: OK")
finally:
    # Cleanup (runs even if an assertion fails, so no residue is left behind).
    db = SessionLocal()
    try:
        db.query(Bookmark).filter(Bookmark.title.like("_test_%")).delete()
        db.query(Category).filter(Category.name.like("_perm_%")).delete()
        db.query(User).filter(User.username == USERNAME).delete()
        db.commit()
    finally:
        db.close()
