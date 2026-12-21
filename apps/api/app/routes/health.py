"""Health and service readiness endpoints."""

import asyncio

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.dependencies import get_chroma_store, get_sqlite_store
from app.schemas.runs import HealthResponse
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore

router = APIRouter(tags=["health"])


@router.get("/")
async def root(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    return {
        "status": "online",
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
    }


@router.get("/health", response_model=HealthResponse)
async def health_check(
    response: Response,
    settings: Settings = Depends(get_settings),
    sqlite: SQLiteStore = Depends(get_sqlite_store),
    chroma: ChromaStore = Depends(get_chroma_store),
) -> HealthResponse:
    sqlite_ok = False
    chroma_ok = False
    try:
        sqlite_ok = await asyncio.to_thread(sqlite.health_check)
    except Exception:
        sqlite_ok = False

    try:
        chroma_ok = await asyncio.to_thread(chroma.health_check)
    except Exception:
        chroma_ok = False

    overall_ok = sqlite_ok and chroma_ok
    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        checks={"sqlite": sqlite_ok, "chroma": chroma_ok},
        providers=settings.provider_readiness(),
    )
