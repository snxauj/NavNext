"""NavNext FastAPI application entry point."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api import (
    admin_bookmarks,
    admin_categories,
    admin_categories_icon,
    admin_export,
    admin_identify,
    admin_import,
    admin_settings,
    admin_tags,
    admin_users,
    auth,
    health,
    public_bookmarks,
    public_categories,
    public_settings,
)
from app.config import CONFIG_DIR, DATA_DIR, settings
from app.schemas.response import fail

logging.basicConfig(
    level=logging.DEBUG if settings.app.debug else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("navnext")

app = FastAPI(
    title=settings.app.name,
    version=__version__,
    description=(
        "NavNext（下一站导航）— 个人网址收藏与导航管理平台 REST API。"
        "收藏所需，直达所想 · Your Web, Your Way."
    ),
    # No interactive API docs / schema: the backend is an internal-only service
    # reached through the reverse proxy. Exposing the full route map only helps
    # attackers enumerate endpoints, so it is disabled entirely.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=fail(exc.status_code, str(exc.detail)),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=fail(422, "请求参数校验失败", exc.errors()),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=fail(500, "服务器内部错误"),
    )


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
# The icon router must be registered before admin_categories: its literal
# DELETE /admin/categories/icon would otherwise be swallowed by the dynamic
# DELETE /admin/categories/{category_id} route (int validation -> 422).
app.include_router(admin_categories_icon.router, prefix="/api")
app.include_router(admin_categories.router, prefix="/api")
app.include_router(admin_bookmarks.router, prefix="/api")
app.include_router(admin_identify.router, prefix="/api")
app.include_router(admin_settings.router, prefix="/api")
app.include_router(admin_users.router, prefix="/api")
app.include_router(admin_import.router, prefix="/api")
app.include_router(admin_export.router, prefix="/api")
app.include_router(admin_tags.router, prefix="/api")
app.include_router(public_categories.router, prefix="/api")
app.include_router(public_bookmarks.router, prefix="/api")
app.include_router(public_settings.router, prefix="/api")

# Only public assets are served statically. Config (which may hold secrets) and
# the SQLite database live under data/ too, so mount only the specific public
# sub-directories instead of the whole data/ tree.
# StaticFiles requires each directory to exist at mount time.
DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "icons").mkdir(parents=True, exist_ok=True)
(DATA_DIR / "favicon").mkdir(parents=True, exist_ok=True)
app.mount("/data/icons", StaticFiles(directory=str(DATA_DIR / "icons")), name="data-icons")
app.mount("/data/favicon", StaticFiles(directory=str(DATA_DIR / "favicon")), name="data-favicon")


@app.get("/")
def root() -> Response:
    # Do not expose any landing page or hint on the bare host/port.
    return Response(status_code=404)
