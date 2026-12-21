"""Admin tag management endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, verify_csrf
from app.database import get_db
from app.models.tag import Tag
from app.schemas.response import ok
from app.schemas.tag import TagCreate, TagOut, TagUpdate
from app.services import tag_service as svc

router = APIRouter(prefix="/admin/tags", tags=["admin-tags"])


@router.get("")
def list_tags(db: Session = Depends(get_db), _user=Depends(get_current_user)) -> dict:
    return ok([TagOut.model_validate(t).model_dump() for t in svc.list_tags(db)])


@router.post("", dependencies=[Depends(verify_csrf)])
def create_tag(
    payload: TagCreate,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        obj = svc.create_tag(db, payload)
    except svc.TagError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return ok(TagOut.model_validate(obj).model_dump())


class BatchTagIdsRequest(BaseModel):
    ids: list[int]


@router.post("/batch/delete", dependencies=[Depends(verify_csrf)])
def batch_delete_tags(
    payload: BatchTagIdsRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    ids = list(dict.fromkeys(payload.ids))
    if not ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="未选择标签")
    objs = [db.get(Tag, i) for i in ids]
    missing = [i for i, o in zip(ids, objs) if o is None]
    if missing:
        raise HTTPException(status_code=404, detail=f"标签不存在: {missing}")
    for o in objs:
        db.delete(o)  # association rows cascade via FK ondelete=CASCADE
    db.commit()
    return ok(message=f"已删除 {len(objs)} 个标签")


@router.put("/{tag_id}", dependencies=[Depends(verify_csrf)])
def update_tag(
    tag_id: int,
    payload: TagUpdate,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    try:
        obj = svc.update_tag(db, tag_id, payload)
    except svc.TagError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if obj is None:
        raise HTTPException(status_code=404, detail="标签不存在")
    return ok(TagOut.model_validate(obj).model_dump())


@router.delete("/{tag_id}", dependencies=[Depends(verify_csrf)])
def delete_tag(
    tag_id: int,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    if not svc.delete_tag(db, tag_id):
        raise HTTPException(status_code=404, detail="标签不存在")
    return ok(message="标签已删除")
