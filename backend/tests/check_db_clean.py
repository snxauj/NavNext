"""Report row counts to confirm tests left no residue."""
from __future__ import annotations

from app.config import settings
from app.database import SessionLocal
from app.models.bookmark import Bookmark
from app.models.category import Category
from app.models.tag import Tag
from app.models.user import User

db = SessionLocal()
try:
    for name, model in (("categories", Category), ("bookmarks", Bookmark), ("tags", Tag), ("users", User)):
        count = db.query(model).count()
        print(f"{name}: {count}")
    residue = (
        db.query(Category).filter(Category.name.like("_%")).count()
        + db.query(User).filter(User.username.like("_%")).count()
    )
    print("residue:", residue)
finally:
    db.close()
