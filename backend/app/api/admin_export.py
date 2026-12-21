"""Admin export endpoints.

Exports categories and bookmarks in the same OneNav JSON shape accepted by
``/admin/import/onenav`` so an export can be re-imported without changes.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models.category import Category
from app.schemas.response import ok
from app.services import bookmark_service as bookmark_svc
from app.services import category_service as category_svc
from app.utils.url import unpack_urls

router = APIRouter(prefix="/admin/export", tags=["admin-export"])


def _parse_ids(raw: str | None) -> set[int]:
    """Parse a comma separated bookmark id list, ignoring invalid parts."""
    if not raw:
        return set()
    ids: set[int] = set()
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError:
            continue
    return ids


@router.get("/onenav")
def export_onenav(
    ids: str | None = Query(None, description="仅导出指定书签 ID，逗号分隔"),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """Export categories and bookmarks as a nested OneNav JSON document."""
    selected = _parse_ids(ids)
    only_selected = bool(selected)

    categories = category_svc.list_categories(db, include_private=True)
    bookmarks = bookmark_svc.list_bookmarks(db, include_private=True)
    if only_selected:
        bookmarks = [bm for bm in bookmarks if bm.id in selected]

    links_by_cat: dict[int, list[dict]] = {}
    for bm in bookmarks:
        extras = unpack_urls(bm.url, bm.backup_url)[1:]
        links_by_cat.setdefault(bm.category_id, []).append(
            {
                "title": bm.title,
                "url": bm.url,
                "description": bm.private_description or bm.public_description or "",
                "backup_url": extras[0] if extras else "",
                "sort_order": bm.sort_order,
            }
        )

    known_ids = {c.id for c in categories}
    by_parent: dict[int | None, list[Category]] = {}
    for cat in categories:
        parent = cat.parent_id if cat.parent_id in known_ids else None
        by_parent.setdefault(parent, []).append(cat)

    visited: set[int] = set()

    def build(cat: Category) -> dict | None:
        if cat.id in visited:
            return None
        visited.add(cat.id)

        children: list[dict] = []
        for child in by_parent.get(cat.id, []):
            node = build(child)
            if node is not None:
                children.append(node)

        links = links_by_cat.get(cat.id, [])
        if only_selected and not links and not children:
            return None
        return {
            "name": cat.name,
            "description": cat.description or "",
            "links": links,
            "children": children,
        }

    tree: list[dict] = []
    for root in by_parent.get(None, []):
        node = build(root)
        if node is not None:
            tree.append(node)

    return ok({"type": "onenav", "version": 1, "categories": tree})
