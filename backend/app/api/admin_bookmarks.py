"""Admin bookmark management endpoints."""
from __future__ import annotations

import logging
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf
from app.config import DATA_DIR
from app.database import get_db
from app.models.bookmark import Bookmark
from app.models.category import Category
from app.schemas.bookmark import AdminBookmarkOut, BookmarkCreate, BookmarkUpdate
from app.schemas.response import ok
from app.services import ai_service, tag_service
from app.services import bookmark_service as svc

logger = logging.getLogger("navnext.bookmarks")

router = APIRouter(prefix="/admin/bookmarks", tags=["admin-bookmarks"])


@router.get("")
def list_bookmarks(
    category_id: int | None = Query(None),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    items = svc.list_bookmarks(db, category_id=category_id, include_private=True)
    return ok([AdminBookmarkOut.model_validate(i).model_dump() for i in items])


@router.get("/{bookmark_id}")
def get_bookmark(
    bookmark_id: int,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    obj = svc.get_bookmark(db, bookmark_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="书签不存在")
    return ok(AdminBookmarkOut.model_validate(obj).model_dump())


@router.post("", dependencies=[Depends(verify_csrf)])
def create_bookmark(
    payload: BookmarkCreate,
    allow_duplicate: bool = Query(False, description="发现重复时仍创建"),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        obj = svc.create_bookmark(db, payload, allow_duplicate=allow_duplicate)
    except svc.BookmarkError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return ok(AdminBookmarkOut.model_validate(obj).model_dump())


@router.put("/{bookmark_id}", dependencies=[Depends(verify_csrf)])
def update_bookmark(
    bookmark_id: int,
    payload: BookmarkUpdate,
    allow_duplicate: bool = Query(False),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        obj = svc.update_bookmark(db, bookmark_id, payload, allow_duplicate=allow_duplicate)
    except svc.BookmarkError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if obj is None:
        raise HTTPException(status_code=404, detail="书签不存在")
    return ok(AdminBookmarkOut.model_validate(obj).model_dump())


@router.delete("/{bookmark_id}", dependencies=[Depends(verify_csrf)])
def delete_bookmark(
    bookmark_id: int,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    if not svc.delete_bookmark(db, bookmark_id):
        raise HTTPException(status_code=404, detail="书签不存在")
    return ok(message="书签已删除")


ALLOWED_ICON_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"}
ICON_DIR = DATA_DIR / "icons"
MAX_ICON_BYTES = 512 * 1024


@router.post("/icon", dependencies=[Depends(verify_csrf)])
async def upload_icon(
    file: UploadFile = File(...),
    _user=Depends(get_current_user),
) -> dict:
    """Upload a custom bookmark icon into data/icons/."""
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
def delete_icon(
    filename: str = Query(..., description="图标文件名（不含路径）"),
    _user=Depends(get_current_user),
) -> dict:
    """Delete a custom icon from data/icons/ (path traversal protected)."""
    name = Path(filename).name
    target = ICON_DIR / name
    if target.exists() and target.is_file():
        target.unlink()
    return ok(message="图标已删除")


# --- Batch reorder -------------------------------------------------------
class ReorderItem(BaseModel):
    id: int
    category_id: int
    sort_order: int


class ReorderRequest(BaseModel):
    items: list[ReorderItem]


@router.post("/reorder", dependencies=[Depends(verify_csrf)])
def reorder_bookmarks(
    payload: ReorderRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """Persist a batch of (category_id, sort_order) changes in one commit."""
    # Validate first so a bad item cannot leave a half-applied update behind.
    objs: list[tuple[Bookmark, ReorderItem]] = []
    for item in payload.items:
        obj = svc.get_bookmark(db, item.id)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"书签不存在: {item.id}")
        if db.get(Category, item.category_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"分类不存在: {item.category_id}")
        objs.append((obj, item))

    for obj, item in objs:
        obj.category_id = item.category_id
        obj.sort_order = item.sort_order
    db.commit()
    return ok(message="排序已保存")


# --- Batch operations ----------------------------------------------------
class BatchIdsRequest(BaseModel):
    ids: list[int]


class BatchMoveBookmarksRequest(BaseModel):
    ids: list[int]
    category_id: int


class BatchUpdateBookmarksRequest(BaseModel):
    ids: list[int]
    is_private: bool | None = None
    sort_order: int | None = None
    public_description: str | None = None
    add_tag_ids: list[int] = []
    remove_tag_ids: list[int] = []


def _unique_ids(ids: list[int]) -> list[int]:
    return list(dict.fromkeys(ids))


@router.post("/batch/delete", dependencies=[Depends(verify_csrf)])
def batch_delete_bookmarks(
    payload: BatchIdsRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择书签")
    objs = [svc.get_bookmark(db, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"书签不存在: {missing}")
    for o in objs:
        db.delete(o)
    db.commit()
    return ok(message=f"已删除 {len(objs)} 个书签")


@router.post("/batch/move", dependencies=[Depends(verify_csrf)])
def batch_move_bookmarks(
    payload: BatchMoveBookmarksRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择书签")
    if db.get(Category, payload.category_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="目标分类不存在")
    objs = [svc.get_bookmark(db, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"书签不存在: {missing}")
    for o in objs:
        o.category_id = payload.category_id
    db.commit()
    return ok(message=f"已将 {len(objs)} 个书签移动到目标分类")


@router.post("/batch/update", dependencies=[Depends(verify_csrf)])
def batch_update_bookmarks(
    payload: BatchUpdateBookmarksRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择书签")
    objs = [svc.get_bookmark(db, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"书签不存在: {missing}")

    add_tags = svc._resolve_tags(db, payload.add_tag_ids)
    remove_ids = set(_unique_ids(payload.remove_tag_ids))
    for o in objs:
        if payload.is_private is not None:
            o.is_private = payload.is_private
        if payload.sort_order is not None:
            o.sort_order = payload.sort_order
        if payload.public_description is not None:
            o.public_description = payload.public_description
        if add_tags or remove_ids:
            current = {t.id: t for t in o.tags}
            for rid in remove_ids:
                current.pop(rid, None)
            for t in add_tags:
                current[t.id] = t
            o.tags = list(current.values())
    db.commit()
    return ok(message=f"已修改 {len(objs)} 个书签")


class BatchIdentifyBookmarksRequest(BatchIdsRequest):
    replace_existing: bool = False
    overwrite_description: bool = False


def _apply_identify_result(
    obj: Bookmark,
    res,
    *,
    replace_existing: bool = False,
    overwrite_description: bool = False,
) -> bool:
    """用识别结果补全书签字段。

    书签名称（title）始终由用户自己填写，识别绝不写入或覆盖它。
    默认（replace_existing=False）：已有值不替换（有效的公开描述、手动上传的
    icon_path、已有的 icon_url 都保留），只补全空白字段；
    若已有公开描述为网页代码样内容，则替换为清洗后的识别结果。
    replace_existing=True：用识别结果覆盖已有的公开描述 / icon_url，
    但手动上传的 icon_path 始终优先，不会被替换。
    """
    from app.services import identify_service as ident

    changed = False

    current_desc = (obj.public_description or "").strip()
    if res.description and (
        not current_desc
        or ident.looks_like_code(current_desc)
        or replace_existing
        or overwrite_description
    ):
        if (obj.public_description or "") != res.description:
            obj.public_description = res.description
            changed = True

    # 手动上传的图标始终优先；已有 icon_url 默认视为“已有值”不替换。
    if not (obj.icon_path or "").strip() and res.icon_url:
        current_icon = (obj.icon_url or "").strip()
        if not current_icon or (replace_existing and obj.icon_url != res.icon_url):
            obj.icon_url = res.icon_url
            changed = True
    return changed


def _apply_ai_tags(db: Session, obj: Bookmark, names: list[str]) -> list[str]:
    """Append AI-suggested tags according to the configured auto-tag mode.

    - existing_only (default): only reuse tags already in tag management;
      suggested names that do not exist there are ignored.
    - auto_create: reuse existing tags and create missing ones in tag management.
    """
    if not names:
        return []
    if ai_service.load_auto_tag_mode(db) == ai_service.AUTO_TAG_MODE_CREATE:
        candidates = svc.resolve_or_create_tags(db, names)
    else:
        candidates = tag_service.find_existing_tags(db, names)
    current = list(obj.tags)
    current_ids = {t.id for t in current if t.id is not None}
    current_names = {t.name.lower() for t in current}
    added: list[str] = []
    for tag in candidates:
        key = tag.name.lower()
        if key in current_names:
            continue
        if tag.id is not None and tag.id in current_ids:
            continue
        current.append(tag)
        current_names.add(key)
        if tag.id is not None:
            current_ids.add(tag.id)
        added.append(tag.name)
    if added:
        obj.tags = current
    return added


@router.post("/batch/identify", dependencies=[Depends(verify_csrf)])
def batch_identify_bookmarks(
    payload: BatchIdentifyBookmarksRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """识别选中书签的网址，用识别结果补全描述/图标（名称始终由用户自己填写）。"""
    from app.services import ai_service
    from app.services import identify_service as ident

    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择书签")
    ai_config = ai_service.load_feature_ai_config(db)
    tag_config = ai_service.load_feature_ai_config(db, ai_service.FEATURE_AUTO_TAG)
    success = 0
    failed = 0
    protected = 0
    tags_added = 0
    for i in ids:
        obj = svc.get_bookmark(db, i)
        if obj is None:
            failed += 1
            continue
        try:
            res = ident.identify(obj.url, ai_config=ai_config, tag_config=tag_config)
            changed = _apply_identify_result(
                obj,
                res,
                replace_existing=payload.replace_existing,
                overwrite_description=payload.overwrite_description,
            )
            added = _apply_ai_tags(db, obj, res.tags)
            tags_added += len(added)
            changed = changed or bool(added)
            if res.notice:
                protected += 1
            elif changed:
                success += 1
        except Exception as exc:
            logger.warning("batch identify failed for bookmark %s: %s", i, exc)
            failed += 1
    db.commit()
    return ok({
        "success": success,
        "failed": failed,
        "protected": protected,
        "tags_added": tags_added,
    })


class IdentifyBookmarkRequest(BaseModel):
    replace_existing: bool = False
    overwrite_description: bool = False


@router.post("/{bookmark_id}/identify", dependencies=[Depends(verify_csrf)])
def identify_bookmark(
    bookmark_id: int,
    payload: IdentifyBookmarkRequest | None = None,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """识别单个书签并回写空白字段，返回更新后的书签（供列表逐条显示识别状态）。"""
    from app.services import ai_service
    from app.services import identify_service as ident

    obj = svc.get_bookmark(db, bookmark_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="书签不存在")
    try:
        res = ident.identify(
            obj.url,
            ai_config=ai_service.load_feature_ai_config(db),
            tag_config=ai_service.load_feature_ai_config(db, ai_service.FEATURE_AUTO_TAG),
        )
    except ident.IdentifyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.warning("identify failed for bookmark %s: %s", bookmark_id, exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="识别失败，请检查网址或稍后重试")
    replace_existing = bool(payload.replace_existing) if payload else False
    overwrite = bool(payload.overwrite_description) if payload else False
    changed = _apply_identify_result(
        obj,
        res,
        replace_existing=replace_existing,
        overwrite_description=overwrite,
    )
    added_tags = _apply_ai_tags(db, obj, res.tags)
    changed = changed or bool(added_tags)
    if changed:
        db.commit()
        db.refresh(obj)
    return ok({
        "bookmark": AdminBookmarkOut.model_validate(obj).model_dump(),
        "changed": changed,
        "description_source": res.description_source,
        "notice": res.notice,
        "added_tags": added_tags,
    })

