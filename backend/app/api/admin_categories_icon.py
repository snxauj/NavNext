"""Admin category icon upload/delete endpoints.

Mirrors the bookmark icon implementation in ``admin_bookmarks`` so that
category icons live in the same ``data/icons`` directory and are served by
the ``/data`` static mount registered in ``main.py``.
"""
from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.api.admin_bookmarks import ALLOWED_ICON_TYPES, ICON_DIR, MAX_ICON_BYTES
from app.api.deps import get_current_user, verify_csrf
from app.schemas.response import ok

router = APIRouter(prefix="/admin/categories", tags=["admin-categories"])


@router.post("/icon", dependencies=[Depends(verify_csrf)])
async def upload_category_icon(
    file: UploadFile = File(...),
    _user=Depends(get_current_user),
) -> dict:
    """Upload a custom category icon into data/icons/."""
    if file.content_type not in ALLOWED_ICON_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不支持的图标格式")
    content = await file.read(MAX_ICON_BYTES + 1)
    if len(content) > MAX_ICON_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="图标文件不能超过 512KB")
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="图标文件为空")

    ICON_DIR.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "icon").suffix.lower() or ".png"
    name = f"{secrets.token_hex(12)}{suffix}"
    target = ICON_DIR / name
    target.write_bytes(content)
    return ok({"icon_path": f"data/icons/{name}"})


@router.delete("/icon", dependencies=[Depends(verify_csrf)])
def delete_category_icon(
    filename: str = Query(..., description="图标文件名（不含路径）"),
    _user=Depends(get_current_user),
) -> dict:
    """Delete a custom category icon from data/icons/ (path traversal protected)."""
    name = Path(filename).name
    target = ICON_DIR / name
    if target.exists() and target.is_file():
        target.unlink()
    return ok(message="图标已删除")
