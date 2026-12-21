"""Admin category management endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf
from app.database import get_db
from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryOut, CategoryUpdate
from app.schemas.response import ok
from app.services import category_service as svc
from app.services.tree import build_tree

router = APIRouter(prefix="/admin/categories", tags=["admin-categories"])


@router.get("")
def list_categories(
    tree: bool = Query(False, description="以树形结构返回"),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    items = svc.list_categories(db, include_private=True)
    data = [CategoryOut.model_validate(i).model_dump() for i in items]
    if tree:
        data = build_tree(data)
    return ok(data)


@router.post("", dependencies=[Depends(verify_csrf)])
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        obj = svc.create_category(db, payload)
    except svc.CategoryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return ok(CategoryOut.model_validate(obj).model_dump())


@router.put("/{category_id}", dependencies=[Depends(verify_csrf)])
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        obj = svc.update_category(db, category_id, payload)
    except svc.CategoryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if obj is None:
        raise HTTPException(status_code=404, detail="分类不存在")
    return ok(CategoryOut.model_validate(obj).model_dump())


@router.delete("/{category_id}", dependencies=[Depends(verify_csrf)])
def delete_category(
    category_id: int,
    mode: str = Query("move", pattern="^(move|cascade)$"),
    target_id: int | None = Query(None, description="move 模式下接收书签的分类 ID"),
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        removed = svc.delete_category(db, category_id, mode=mode, target_id=target_id)
    except svc.CategoryError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if not removed:
        raise HTTPException(status_code=404, detail="分类不存在")
    return ok(message="分类已删除")


# --- Batch reorder -------------------------------------------------------
class CategoryReorderItem(BaseModel):
    id: int
    parent_id: int | None = None
    sort_order: int = 0


class CategoryReorderRequest(BaseModel):
    items: list[CategoryReorderItem]


@router.post("/reorder", dependencies=[Depends(verify_csrf)])
def reorder_categories(
    payload: CategoryReorderRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """Persist a batch of (parent_id, sort_order) changes in one commit."""
    # Validate all items first (incl. self-parent / cycle checks) so no partial
    # update is committed when a later item is invalid.
    objs: list[tuple[Category, CategoryReorderItem]] = []
    for item in payload.items:
        obj = svc.get_category(db, item.id)
        if obj is None:
            raise HTTPException(status_code=404, detail=f"分类不存在: {item.id}")
        try:
            svc._validate_parent(db, item.id, item.parent_id)
        except svc.CategoryError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        objs.append((obj, item))

    for obj, item in objs:
        obj.parent_id = item.parent_id
        obj.sort_order = item.sort_order
    db.commit()
    return ok(message="排序已保存")


# --- Batch operations ----------------------------------------------------
class BatchCategoryIdsRequest(BaseModel):
    ids: list[int]


class BatchMoveCategoriesRequest(BaseModel):
    ids: list[int]
    parent_id: int | None = None


class BatchUpdateCategoriesRequest(BaseModel):
    ids: list[int]
    is_public: bool | None = None
    sort_order: int | None = None


class BatchDeleteCategoriesRequest(BaseModel):
    ids: list[int]
    mode: str = "move"
    target_id: int | None = None


def _unique_ids(ids: list[int]) -> list[int]:
    return list(dict.fromkeys(ids))


def _topmost_ids(db: Session, ids: list[int]) -> list[int]:
    """Remove ids that are descendants of another selected id."""
    all_desc: set[int] = set()
    for cid in ids:
        all_desc |= svc._descendant_ids(db, cid)
    return [cid for cid in ids if cid not in all_desc]


@router.post("/batch/delete", dependencies=[Depends(verify_csrf)])
def batch_delete_categories(
    payload: BatchDeleteCategoriesRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    if payload.mode not in ("move", "cascade"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未知的删除方式")
    ids = _topmost_ids(db, _unique_ids(payload.ids))
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择分类")
    objs = [svc.get_category(db, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"分类不存在: {missing}")
    if payload.mode == "move" and payload.target_id is not None:
        if db.get(Category, payload.target_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="目标分类不存在")
    removed = 0
    for obj in objs:
        try:
            if svc.delete_category(db, obj.id, mode=payload.mode, target_id=payload.target_id):
                removed += 1
        except svc.CategoryError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return ok(message=f"已删除 {removed} 个分类")


@router.post("/batch/move", dependencies=[Depends(verify_csrf)])
def batch_move_categories(
    payload: BatchMoveCategoriesRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择分类")
    target = payload.parent_id
    if target is not None and db.get(Category, target) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="目标父级分类不存在")
    objs = [svc.get_category(db, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"分类不存在: {missing}")
    # 目标不能是被移动的分类之一（否则会形成环）
    if target is not None and target in ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能将分类移动到自身或所选分类之下")
    for cid in ids:
        try:
            svc._validate_parent(db, cid, target)
        except svc.CategoryError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    for obj in objs:
        obj.parent_id = target
    db.commit()
    return ok(message=f"已将 {len(objs)} 个分类移动到目标父级")


@router.post("/batch/update", dependencies=[Depends(verify_csrf)])
def batch_update_categories(
    payload: BatchUpdateCategoriesRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择分类")
    objs = [svc.get_category(db, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"分类不存在: {missing}")
    for obj in objs:
        if payload.is_public is not None:
            obj.is_public = payload.is_public
        if payload.sort_order is not None:
            obj.sort_order = payload.sort_order
    db.commit()
    return ok(message=f"已修改 {len(objs)} 个分类")


_ICON_KEYWORDS = [
    (("github", "git", "代码", "开发", "编程", "git", "仓库"), "🔧"),
    (("ai", "智能", "模型", "gpt", "claude", "豆包", "deepseek", "助手"), "🤖"),
    (("学习", "课程", "教程", "文档", "资料", "学习资料"), "📚"),
    (("工作", "办公", "公司", "企业", "项目", "工作"), "💼"),
    (("游戏", "娱乐", "视频", "电影", "音乐"), "🎮"),
    (("工具", "常用", "实用"), "🛠"),
    (("资源", "下载", "网盘"), "⭐"),
    (("私有", "密码", "账号", "安全"), "🔒"),
]


@router.post("/batch/recognize", dependencies=[Depends(verify_csrf)])
def batch_recognize_categories(
    payload: BatchCategoryIdsRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """根据分类名称/描述关键词识别并补全空白图标。"""
    ids = _unique_ids(payload.ids)
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择分类")
    updated = 0
    for cid in ids:
        obj = svc.get_category(db, cid)
        if obj is None or (obj.icon or "").strip():
            continue
        text = f"{obj.name or ''} {obj.description or ''}".lower()
        for keywords, icon in _ICON_KEYWORDS:
            if any(k in text for k in keywords):
                obj.icon = icon
                updated += 1
                break
    db.commit()
    return ok({"updated": updated})
