"""Website metadata identification endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.services import ai_service
from app.services import identify_service as svc
from app.services import tag_service

router = APIRouter(prefix="/admin/bookmarks", tags=["admin-identify"])


class IdentifyRequest(BaseModel):
    url: str


class IdentifyResponse(BaseModel):
    title: str = ""
    description: str = ""
    icon_url: str = ""
    description_source: str = ""
    notice: str = ""
    tags: list[str] = []


@router.post("/identify", dependencies=[])
def identify(
    payload: IdentifyRequest,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
) -> dict:
    """Return suggested title/description/icon. Never writes to the database."""
    from app.schemas.response import ok

    try:
        result = svc.identify(
            payload.url,
            ai_config=ai_service.load_feature_ai_config(db),
            tag_config=ai_service.load_feature_ai_config(db, ai_service.FEATURE_AUTO_TAG),
        )
    except svc.IdentifyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        # Network failures should not crash the endpoint; allow manual entry.
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="识别失败，请手动填写")
    tags = result.tags
    if ai_service.load_auto_tag_mode(db) != ai_service.AUTO_TAG_MODE_CREATE:
        # existing_only (default): only suggest tags that already exist in tag management.
        tags = [t.name for t in tag_service.find_existing_tags(db, result.tags)]
    return ok(IdentifyResponse(
        title=result.title,
        description=result.description,
        icon_url=result.icon_url,
        description_source=result.description_source,
        notice=result.notice,
        tags=tags,
    ).model_dump())
