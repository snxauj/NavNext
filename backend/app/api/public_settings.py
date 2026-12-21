"""Public site settings exposed to the front page (no authentication required)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.response import ok
from app.services import site_settings_service

router = APIRouter(prefix="/public/settings", tags=["public-settings"])


@router.get("")
def get_public_settings(db: Session = Depends(get_db)) -> dict:
    return ok({"display": site_settings_service.load_display_settings(db)})
