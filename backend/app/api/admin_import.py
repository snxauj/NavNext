"""OneNav JSON export import endpoint.

Imports a nested OneNav export into NavNext. Link descriptions contain private
credentials in these exports, so they are written to ``private_description``
and never exposed publicly.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf
from app.database import get_db
from app.models.category import Category
from app.schemas.bookmark import BookmarkCreate
from app.schemas.category import CategoryCreate
from app.schemas.response import fail, ok
from app.services import bookmark_service as bookmark_svc
from app.services import category_service as category_svc

router = APIRouter(prefix="/admin/import", tags=["admin-import"])

MAX_ERRORS = 50


# --- OneNav export shape -------------------------------------------------
class LinkIn(BaseModel):
    title: str
    url: str
    description: str = ""
    backup_url: str = ""
    sort_order: int = 0


class CategoryIn(BaseModel):
    name: str
    description: str = ""
    links: list[LinkIn] = []
    children: list[CategoryIn] = []


CategoryIn.model_rebuild()


class ImportPayload(BaseModel):
    type: str = ""
    version: int = 1
    categories: list[CategoryIn] = []


@router.post("/onenav", dependencies=[Depends(verify_csrf)])
def import_onenav(
    payload: ImportPayload,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """Import categories/links, reusing categories and skipping duplicate URLs."""
    categories_created = 0
    categories_reused = 0
    bookmarks_created = 0
    bookmarks_skipped = 0
    errors: list[str] = []

    def add_error(exc: Exception) -> None:
        if len(errors) < MAX_ERRORS:
            errors.append(f"{type(exc).__name__}: {exc}"[:200])

    def walk(items: list[CategoryIn], parent_id: int | None) -> None:
        nonlocal categories_created, categories_reused, bookmarks_created, bookmarks_skipped
        for index, cat in enumerate(items):
            parent_clause = (
                Category.parent_id.is_(None)
                if parent_id is None
                else Category.parent_id == parent_id
            )
            try:
                existing = db.execute(
                    select(Category).where(Category.name == cat.name, parent_clause)
                ).scalars().first()
                if existing is not None:
                    category_id = existing.id
                    categories_reused += 1
                else:
                    created = category_svc.create_category(
                        db,
                        CategoryCreate(
                            name=cat.name,
                            description=cat.description,
                            parent_id=parent_id,
                            is_public=True,
                            sort_order=index,
                        ),
                    )
                    category_id = created.id
                    categories_created += 1
            except Exception as exc:  # keep the rest of the import alive
                add_error(exc)
                continue

            for link in cat.links:
                try:
                    if bookmark_svc.get_bookmark_by_url(db, link.url) is not None:
                        bookmarks_skipped += 1
                        continue
                    bookmark_svc.create_bookmark(
                        db,
                        BookmarkCreate(
                            title=link.title,
                            url=link.url,
                            backup_url=link.backup_url or None,
                            category_id=category_id,
                            sort_order=link.sort_order,
                            # Imported links must show on the public home page;
                            # only the credential-bearing description is hidden.
                            is_private=False,
                            public_description="",
                            private_description=link.description,
                            icon_url=None,
                            tag_ids=[],
                        ),
                    )
                    bookmarks_created += 1
                except Exception as exc:  # per-link isolation
                    add_error(exc)

            walk(cat.children, category_id)

    try:
        walk(payload.categories, None)
    except Exception as exc:
        db.rollback()
        return fail(500, f"导入失败: {exc}")
    return ok(
        {
            "categories_created": categories_created,
            "categories_reused": categories_reused,
            "bookmarks_created": bookmarks_created,
            "bookmarks_skipped": bookmarks_skipped,
            "errors": errors,
        }
    )
