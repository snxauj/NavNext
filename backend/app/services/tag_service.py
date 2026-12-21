"""Tag business logic (CRUD + sorting)."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tag import Tag
from app.schemas.tag import TagCreate, TagUpdate


class TagError(ValueError):
    pass


def list_tags(db: Session) -> list[Tag]:
    return list(db.execute(select(Tag).order_by(Tag.sort_order, Tag.id)).scalars().all())


def _clean_tag_names(names: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in names or []:
        name = re.sub(r"\s+", " ", str(raw or "").strip())[:64].strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(name)
    return cleaned


def find_existing_tags(db: Session, names: list[str]) -> list[Tag]:
    """Return existing tags matching ``names`` (case-insensitive), never creating any."""
    cleaned = _clean_tag_names(names)
    if not cleaned:
        return []
    existing = list(db.execute(select(Tag)).scalars().all())
    by_lower = {tag.name.lower(): tag for tag in existing}
    result: list[Tag] = []
    for name in cleaned:
        tag = by_lower.get(name.lower())
        if tag is not None:
            result.append(tag)
    return result


def resolve_or_create_tags(db: Session, names: list[str]) -> list[Tag]:
    """Return existing tags matching ``names`` (case-insensitive) and add new ones.

    Newly created Tag objects are added to the session but not committed here;
    the caller commits together with the bookmark change.
    """
    cleaned = _clean_tag_names(names)
    if not cleaned:
        return []

    existing = list(db.execute(select(Tag)).scalars().all())
    by_lower = {tag.name.lower(): tag for tag in existing}
    result: list[Tag] = []
    for name in cleaned:
        key = name.lower()
        tag = by_lower.get(key)
        if tag is None:
            tag = Tag(name=name)
            db.add(tag)
            by_lower[key] = tag
        result.append(tag)
    return result


def create_tag(db: Session, data: TagCreate) -> Tag:
    if db.execute(select(Tag).where(Tag.name == data.name)).scalar_one_or_none():
        raise TagError(f"标签已存在: {data.name}")
    obj = Tag(**data.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update_tag(db: Session, tag_id: int, data: TagUpdate) -> Tag | None:
    obj = db.get(Tag, tag_id)
    if obj is None:
        return None
    payload = data.model_dump(exclude_unset=True)
    if "name" in payload and payload["name"] != obj.name:
        if db.execute(select(Tag).where(Tag.name == payload["name"])).scalar_one_or_none():
            raise TagError(f"标签已存在: {payload['name']}")
    for key, value in payload.items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete_tag(db: Session, tag_id: int) -> bool:
    obj = db.get(Tag, tag_id)
    if obj is None:
        return False
    db.delete(obj)  # association rows cascade via FK ondelete=CASCADE
    db.commit()
    return True
