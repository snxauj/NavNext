"""Remove starter categories/bookmarks (cleanup helper)."""
from __future__ import annotations

from sqlalchemy import select

from app.database import SessionLocal
from app.models.bookmark import Bookmark
from app.models.category import Category
from seed_starter import STARTER

db = SessionLocal()
try:
    names = [name for name, _ in STARTER] + [f"__starter__{name}" for name, _ in STARTER]
    ids = db.execute(select(Category.id).where(Category.name.in_(names))).scalars().all()
    if ids:
        db.query(Bookmark).filter(Bookmark.category_id.in_(ids)).delete(synchronize_session=False)
        db.query(Category).filter(Category.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
    print(f"cleared {len(ids)} starter categories")
finally:
    db.close()
