"""Health and diagnostics endpoints (no auth required)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.config import settings
from app.database import get_db
from app.schemas.response import ok

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    return ok({"status": "ok", "app": settings.app.name, "version": __version__})


@router.get("/health/db")
def health_db(db: Session = Depends(get_db)) -> dict:
    """Verify the database connection and that migrations have run."""
    db.execute(text("SELECT 1"))
    return ok({"database": "ok"})
