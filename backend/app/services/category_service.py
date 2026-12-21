"""Category business logic: CRUD, tree building, cycle prevention."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryUpdate


class CategoryError(ValueError):
    """Raised for invalid category operations (e.g. cycles)."""


def get_category(db: Session, category_id: int) -> Category | None:
    return db.get(Category, category_id)


def list_categories(db: Session, include_private: bool = True) -> list[Category]:
    stmt = select(Category)
    if not include_private:
        stmt = stmt.where(Category.is_public.is_(True))
    return list(
        db.execute(stmt.order_by(Category.sort_order, Category.id)).scalars().all()
    )


def public_category_ids(db: Session) -> set[int]:
    """Ids of categories visible to anonymous users.

    A category is public-visible only if it — and every ancestor — is public.
    This prevents children of a private parent from leaking as orphan roots.
    """
    all_cats = list(db.execute(select(Category)).scalars().all())
    by_id = {c.id: c for c in all_cats}
    visible: set[int] = set()

    def is_visible(cat: Category, visiting: set[int]) -> bool:
        if cat.id in visible:
            return True
        if not cat.is_public or cat.id in visiting:
            return False
        if cat.parent_id is None:
            visible.add(cat.id)
            return True
        parent = by_id.get(cat.parent_id)
        if parent is not None and is_visible(parent, visiting | {cat.id}):
            visible.add(cat.id)
            return True
        # Parent missing (orphan): treat as root-level public.
        if parent is None and cat.is_public:
            visible.add(cat.id)
            return True
        return False

    for cat in all_cats:
        is_visible(cat, set())
    return visible


def _descendant_ids(db: Session, category_id: int) -> set[int]:
    """Collect all descendant ids of a category using a recursive CTE."""
    from sqlalchemy import text

    rows = db.execute(
        text(
            "WITH RECURSIVE sub(id) AS ("
            "  SELECT id FROM categories WHERE parent_id = :root"
            "  UNION ALL"
            "  SELECT c.id FROM categories c JOIN sub ON c.parent_id = sub.id"
            ") SELECT id FROM sub"
        ),
        {"root": category_id},
    ).scalars().all()
    return set(rows)


def _validate_parent(db: Session, category_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    if parent_id == category_id:
        raise CategoryError("分类不能将自身作为父级")
    if not db.get(Category, parent_id):
        raise CategoryError("父级分类不存在")
    if category_id is not None and parent_id in _descendant_ids(db, category_id):
        raise CategoryError("不能将分类移动到自己的子孙分类下")


def create_category(db: Session, data: CategoryCreate) -> Category:
    _validate_parent(db, None, data.parent_id)
    obj = Category(**data.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update_category(db: Session, category_id: int, data: CategoryUpdate) -> Category | None:
    obj = db.get(Category, category_id)
    if obj is None:
        return None
    payload = data.model_dump(exclude_unset=True)
    if "parent_id" in payload:
        _validate_parent(db, category_id, payload["parent_id"])
    for key, value in payload.items():
        setattr(obj, key, value)
    db.commit()
    db.refresh(obj)
    return obj


def delete_category(db: Session, category_id: int, mode: str = "move", target_id: int | None = None) -> bool:
    """Delete a category.

    mode='move'  : children/bookmarks are reassigned to ``target_id`` (or root).
    mode='cascade': delete the category and all descendants (requires confirmation).
    """
    obj = db.get(Category, category_id)
    if obj is None:
        return False

    if mode == "move":
        # Reparent direct children to the target (or to this category's parent / root).
        fallback = target_id if target_id is not None else obj.parent_id
        for child in list(obj.children):
            child.parent_id = fallback
        # Move bookmarks to target category; if no target, use parent or delete
        # is not safe -> require explicit target when bookmarks exist.
        if obj.bookmarks:
            if fallback is None:
                raise CategoryError("该分类含有书签，删除时必须指定接收书签的目标分类")
            from app.models.bookmark import Bookmark

            db.query(Bookmark).filter(Bookmark.category_id == category_id).update(
                {Bookmark.category_id: fallback}, synchronize_session=False
            )
        db.delete(obj)
    elif mode == "cascade":
        # ORM relationship uses cascade="all, delete-orphan", so deleting the
        # root removes all descendants and their bookmarks automatically.
        db.delete(obj)
    else:
        raise CategoryError(f"未知的删除方式: {mode}")

    db.commit()
    return True
