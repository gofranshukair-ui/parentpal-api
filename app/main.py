from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import get_settings
from app.db.database import SessionLocal
from app.db.types import detect_embedding_storage
from app.services.auth_service import bootstrap_initial_admin
from app.routers import admin_knowledge, admin_ui, auth, children, guidance, health, rag, sos

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    db = SessionLocal()
    try:
        detect_embedding_storage(db)
        if settings.initial_admin_email:
            bootstrap_initial_admin(db, settings.initial_admin_email)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.is_development else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.jwt_secret_key,
        session_cookie="parentpal_admin_session",
        max_age=3600,
        same_site="lax",
    )

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    app.include_router(health.router)
    app.include_router(health.router, prefix=settings.api_v1_prefix)
    app.include_router(auth.router, prefix=settings.api_v1_prefix)
    app.include_router(children.router, prefix=settings.api_v1_prefix)
    app.include_router(guidance.router, prefix=settings.api_v1_prefix)
    app.include_router(rag.router, prefix=settings.api_v1_prefix)
    app.include_router(sos.router, prefix=settings.api_v1_prefix)
    app.include_router(admin_knowledge.router, prefix=settings.api_v1_prefix)
    app.include_router(admin_ui.router)

    return app


app = create_app()
