"""Bookmark business logic: CRUD and URL duplicate detection."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.bookmark import Bookmark
from app.models.tag import Tag
from app.schemas.bookmark import BookmarkCreate, BookmarkUpdate
from app.services.tag_service import resolve_or_create_tags
from app.utils.url import normalize_url, pack_urls


class BookmarkError(ValueError):
    pass


def get_bookmark(db: Session, bookmark_id: int) -> Bookmark | None:
    return db.get(Bookmark, bookmark_id)


def list_bookmarks(
    db: Session,
    category_id: int | None = None,
    include_private: bool = True,
    visible_category_ids: set[int] | None = None,
) -> list[Bookmark]:
    stmt = select(Bookmark).options(selectinload(Bookmark.tags))
    if not include_private:
        stmt = stmt.where(Bookmark.is_private.is_(False))
    if category_id is not None:
        stmt = stmt.where(Bookmark.category_id == category_id)
    if visible_category_ids is not None:
        if not visible_category_ids:
            return []
        stmt = stmt.where(Bookmark.category_id.in_(visible_category_ids))
    return list(
        db.execute(stmt.order_by(Bookmark.category_id, Bookmark.sort_order, Bookmark.id))
        .scalars()
        .unique()
        .all()
    )


def find_duplicate(db: Session, url: str, exclude_id: int | None = None) -> Bookmark | None:
    """Find a bookmark with the same normalized URL (query params preserved)."""
    target = normalize_url(url)
    stmt = select(Bookmark)
    if exclude_id is not None:
        stmt = stmt.where(Bookmark.id != exclude_id)
    for bm in db.execute(stmt).scalars().all():
        if normalize_url(bm.url) == target:
            return bm
    return None


def get_bookmark_by_url(db: Session, url: str) -> Bookmark | None:
    """Return an existing bookmark for ``url`` (URL-normalized dedup lookup)."""
    return find_duplicate(db, url)


def _resolve_tags(db: Session, tag_ids: list[int]) -> list[Tag]:
    if not tag_ids:
        return []
    tags = list(db.execute(select(Tag).where(Tag.id.in_(tag_ids))).scalars().all())
    found = {t.id for t in tags}
    missing = set(tag_ids) - found
    if missing:
        raise BookmarkError(f"标签不存在: {sorted(missing)}")
    return tags


def _combined_tags(
    db: Session,
    tag_ids: list[int] | None,
    tag_names: list[str] | None,
    base: list[Tag] | None = None,
) -> list[Tag]:
    tags = _resolve_tags(db, tag_ids) if tag_ids is not None else list(base or [])
    if tag_names:
        for tag in resolve_or_create_tags(db, tag_names):
            if tag.id is not None:
                if any(t.id == tag.id for t in tags):
                    continue
            elif any(t.name.lower() == tag.name.lower() for t in tags):
                continue
            tags.append(tag)
    seen: set[object] = set()
    unique: list[Tag] = []
    for tag in tags:
        key: object = tag.id if tag.id is not None else tag.name.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(tag)
    return unique


def create_bookmark(db: Session, data: BookmarkCreate, allow_duplicate: bool = False) -> Bookmark:
    if not _category_exists(db, data.category_id):
        raise BookmarkError("所属分类不存在")

    payload = data.model_dump(exclude={"tag_ids", "tag_names", "urls"})
    primary, extras = pack_urls(data.urls, payload["url"], payload.get("backup_url"))
    payload["url"] = primary
    payload["backup_url"] = extras

    dup = find_duplicate(db, primary)
    if dup is not None and not allow_duplicate:
        raise BookmarkError(f"URL 已存在：#{dup.id} {dup.title}")

    tags = _combined_tags(db, data.tag_ids, data.tag_names)
    obj = Bookmark(**payload, tags=tags)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def _category_exists(db: Session, category_id: int) -> bool:
    from app.models.category import Category

    return db.get(Category, category_id) is not None


def update_bookmark(db: Session, bookmark_id: int, data: BookmarkUpdate, allow_duplicate: bool = False) -> Bookmark | None:
    obj = db.get(Bookmark, bookmark_id)
    if obj is None:
        return None

    payload = data.model_dump(exclude_unset=True, exclude={"tag_ids", "tag_names", "urls"})
    if data.urls is not None:
        primary, extras = pack_urls(
            data.urls,
            payload.get("url", obj.url),
            payload.get("backup_url", obj.backup_url),
        )
        payload["url"] = primary
        payload["backup_url"] = extras

    if "url" in payload:
        dup = find_duplicate(db, payload["url"], exclude_id=bookmark_id)
        if dup is not None and not allow_duplicate:
            raise BookmarkError(f"URL 已存在：#{dup.id} {dup.title}")
    if "category_id" in payload and not _category_exists(db, payload["category_id"]):
        raise BookmarkError("所属分类不存在")

    for key, value in payload.items():
        setattr(obj, key, value)
    if data.tag_ids is not None or data.tag_names is not None:
        obj.tags = _combined_tags(db, data.tag_ids, data.tag_names, base=list(obj.tags))

    db.commit()
    db.refresh(obj)
    return obj


def delete_bookmark(db: Session, bookmark_id: int) -> bool:
    obj = db.get(Bookmark, bookmark_id)
    if obj is None:
        return False
    db.delete(obj)
    db.commit()
    return True
