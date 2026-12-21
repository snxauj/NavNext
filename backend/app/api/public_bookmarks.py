"""Public bookmark endpoints with strict permission filtering."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user
from app.database import get_db
from app.schemas.bookmark import AdminBookmarkOut, BookmarkOut
from app.schemas.response import fail, ok
from app.services import bookmark_service as svc
from app.services import category_service as cat_svc
from app.models.user import User

router = APIRouter(prefix="/public/bookmarks", tags=["public-bookmarks"])


@router.get("")
def list_public_bookmarks(
    category_id: int | None = Query(None),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> dict:
    if user is not None:
        # Admin sees everything, including private descriptions.
        items = svc.list_bookmarks(db, category_id=category_id, include_private=True)
        return ok([AdminBookmarkOut.model_validate(i).model_dump() for i in items])

    # Anonymous: only bookmarks in public categories that are themselves public.
    allowed = cat_svc.public_category_ids(db)
    items = svc.list_bookmarks(
        db, category_id=category_id, include_private=False, visible_category_ids=allowed
    )
    # BookmarkOut has no private_description field -> cannot leak by construction.
    return ok([BookmarkOut.model_validate(i).model_dump() for i in items])


@router.get("/{bookmark_id}")
def get_public_bookmark(
    bookmark_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> dict:
    obj = svc.get_bookmark(db, bookmark_id)
    if obj is None:
        return fail(404, "书签不存在")

    if user is not None:
        return ok(AdminBookmarkOut.model_validate(obj).model_dump())

    # Anonymous: reject private bookmarks and bookmarks in non-public categories.
    allowed = cat_svc.public_category_ids(db)
    if obj.is_private or obj.category_id not in allowed:
        return fail(404, "书签不存在")
    return ok(BookmarkOut.model_validate(obj).model_dump())
