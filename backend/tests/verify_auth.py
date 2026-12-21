"""Integration test for auth: login / me / logout / CSRF."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

USERNAME = "_auth_test_admin"
PASSWORD = "TestPassw0rd!x"

# Bootstrap the account directly through the ORM.
from app.core.security import hash_password
from app.database import SessionLocal
from app.models.user import User

db = SessionLocal()
try:
    u = db.query(User).filter(User.username == USERNAME).first()
    if u is None:
        db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    else:
        u.password_hash = hash_password(PASSWORD)
        u.is_active = True
    db.commit()
finally:
    db.close()

# Wrong password must fail.
r = client.post("/api/auth/login", json={"username": USERNAME, "password": "wrong"})
assert r.status_code == 401, r.text

# Correct login sets two cookies and returns unified envelope.
r = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
assert r.status_code == 200, r.text
body = r.json()
assert body["code"] == 0 and body["data"]["username"] == USERNAME
assert "navnext_session" in r.cookies and "navnext_csrf" in r.cookies
csrf = r.cookies["navnext_csrf"]

# /me works with session.
r = client.get("/api/auth/me")
assert r.status_code == 200 and r.json()["data"]["username"] == USERNAME

# logout without CSRF header must be rejected.
r = client.post("/api/auth/logout")
assert r.status_code == 403, r.text

# logout with CSRF header succeeds and clears cookies.
r = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
assert r.status_code == 200, r.text

# After logout, /me is unauthorized.
r = client.get("/api/auth/me")
assert r.status_code == 401, r.text

# Cleanup test user.
db = SessionLocal()
try:
    db.query(User).filter(User.username == USERNAME).delete()
    db.commit()
finally:
    db.close()

print("AUTH INTEGRATION TEST: OK")
