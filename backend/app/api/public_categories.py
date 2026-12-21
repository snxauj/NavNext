"""Public category endpoints (no authentication required)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user
from app.database import get_db
from app.models.user import User
from app.schemas.category import CategoryOut
from app.schemas.response import ok
from app.services import category_service as svc
from app.services.tree import build_tree

router = APIRouter(prefix="/public/categories", tags=["public-categories"])


@router.get("")
def list_public_categories(
    tree: bool = Query(True, description="以树形结构返回"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> dict:
    if user is not None:
        # Logged-in admin: show the full tree, including private branches.
        items = svc.list_categories(db, include_private=True)
    else:
        allowed = svc.public_category_ids(db)
        items = [c for c in svc.list_categories(db, include_private=False) if c.id in allowed]
    data = [CategoryOut.model_validate(i).model_dump() for i in items]
    if tree:
        data = build_tree(data)
    return ok(data)
