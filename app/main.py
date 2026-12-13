from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.database import get_connection, init_db
from app.db.seed import seed_demo_data
from app.routers import (
    admin,
    auth,
    campaigns,
    claims,
    exports,
    health,
    screen,
    web,
    webhooks,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_db()
    os.makedirs(settings.export_dir, exist_ok=True)
    if settings.auto_seed:
        conn = get_connection()
        try:
            seed_demo_data(conn)
        finally:
            conn.close()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title="Santa Revolver",
        version="2.0.0",
        lifespan=lifespan,
    )

    @application.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "detail": exc.message},
        )

    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static",
    )

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(campaigns.router)
    application.include_router(screen.router)
    application.include_router(claims.router)
    application.include_router(admin.router)
    application.include_router(webhooks.router)
    application.include_router(exports.router)
    application.include_router(web.router)

    return application


app = create_app()
