"""Run creation, history, detail retrieval, and SSE streaming routes."""

import asyncio
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from app.core.config import Settings, get_settings
from app.core.context import RequestSecrets, extract_request_secrets
from app.core.security import validate_external_url, validate_github_repo_url, validate_uploads
from app.dependencies import get_event_bus, get_orchestrator, get_sqlite_store
from app.schemas.runs import (
    ArtifactResponse,
    RunCreatedResponse,
    RunCreateRequest,
    RunDetailResponse,
    RunListResponse,
    RunMode,
)
from app.services.runner import RunEventBus, RunOrchestrator
from app.storage.sqlite import SQLiteStore

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


def _validate_run_inputs(
    *,
    mode: RunMode,
    query: str,
    repo_url: str | None,
    doc_url: str | None,
    allow_http: bool,
) -> tuple[str, str | None, str | None]:
    clean_query = query.strip()
    if len(clean_query) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Query must contain at least 3 non-whitespace characters.",
        )

    normalized_repo: str | None = None
    if repo_url and repo_url.strip():
        normalized_repo, _, _ = validate_github_repo_url(repo_url)

    normalized_doc: str | None = None
    if doc_url and doc_url.strip():
        normalized_doc = validate_external_url(doc_url, allow_http=allow_http)

    if mode == "codebase" and doc_url and not normalized_repo:
        # Codebase mode may still receive an optional doc URL alongside a query, which is fine.
        pass

    return clean_query, normalized_repo, normalized_doc


@router.post("", response_model=RunCreatedResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_run_json(
    payload: RunCreateRequest,
    settings: Settings = Depends(get_settings),
    secrets: RequestSecrets = Depends(extract_request_secrets),
    orchestrator: RunOrchestrator = Depends(get_orchestrator),
) -> RunCreatedResponse:
    """Create a new codebase or URL-only literature run via JSON."""
    clean_query, normalized_repo, normalized_doc = _validate_run_inputs(
        mode=payload.mode,
        query=payload.query,
        repo_url=payload.repo_url,
        doc_url=payload.doc_url,
        allow_http=settings.allow_insecure_http_urls,
    )
    run = await orchestrator.start_run(
        mode=payload.mode,
        query=clean_query,
        repo_url=normalized_repo,
        doc_url=normalized_doc,
        is_private_repo=payload.is_private_repo,
        response_language=payload.response_language.strip() or "English",
        uploads=[],
        secrets=secrets,
    )
    run_id = run["id"]
    return RunCreatedResponse(
        run_id=run_id,
        status=run["status"],
        mode=run["mode"],
        events_url=f"/api/v1/runs/{run_id}/events",
        run_url=f"/api/v1/runs/{run_id}",
    )


@router.post("/upload", response_model=RunCreatedResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_run_multipart(
    query: str = Form(..., min_length=3, max_length=10_000),
    mode: RunMode = Form("literature"),
    response_language: str = Form("English"),
    repo_url: Optional[str] = Form(default=None),
    doc_url: Optional[str] = Form(default=None),
    is_private_repo: bool = Form(default=False),
    files: Optional[list[UploadFile]] = File(default=None),
    settings: Settings = Depends(get_settings),
    secrets: RequestSecrets = Depends(extract_request_secrets),
    orchestrator: RunOrchestrator = Depends(get_orchestrator),
) -> RunCreatedResponse:
    """Create a run with uploaded PDF/TXT/PPTX reference files."""
    clean_query, normalized_repo, normalized_doc = _validate_run_inputs(
        mode=mode,
        query=query,
        repo_url=repo_url,
        doc_url=doc_url,
        allow_http=settings.allow_insecure_http_urls,
    )
    validated_uploads = await validate_uploads(files, max_total_bytes=settings.max_upload_bytes)
    run = await orchestrator.start_run(
        mode=mode,
        query=clean_query,
        repo_url=normalized_repo,
        doc_url=normalized_doc,
        is_private_repo=is_private_repo,
        response_language=response_language.strip() or "English",
        uploads=validated_uploads,
        secrets=secrets,
    )
    run_id = run["id"]
    return RunCreatedResponse(
        run_id=run_id,
        status=run["status"],
        mode=run["mode"],
        events_url=f"/api/v1/runs/{run_id}/events",
        run_url=f"/api/v1/runs/{run_id}",
    )


@router.get("", response_model=RunListResponse)
async def list_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sqlite: SQLiteStore = Depends(get_sqlite_store),
) -> RunListResponse:
    items = await asyncio.to_thread(sqlite.list_runs, limit=limit, offset=offset)
    return RunListResponse(items=items, limit=limit, offset=offset)


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run_detail(
    run_id: str,
    sqlite: SQLiteStore = Depends(get_sqlite_store),
) -> RunDetailResponse:
    run = await asyncio.to_thread(sqlite.get_run, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found.")

    sources, events, artifact = await asyncio.gather(
        asyncio.to_thread(sqlite.list_sources, run_id),
        asyncio.to_thread(sqlite.list_events, run_id, after_seq=0),
        asyncio.to_thread(sqlite.get_artifact, run_id),
    )
    return RunDetailResponse(
        **run,
        sources=sources,
        events=events,
        artifact=ArtifactResponse(**artifact) if artifact else None,
    )


@router.get("/{run_id}/events")
async def stream_run_events(
    run_id: str,
    after_seq: int = Query(default=0, ge=0),
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    sqlite: SQLiteStore = Depends(get_sqlite_store),
    event_bus: RunEventBus = Depends(get_event_bus),
) -> StreamingResponse:
    run = await asyncio.to_thread(sqlite.get_run, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found.")

    effective_after = after_seq
    if last_event_id and last_event_id.isdigit():
        effective_after = max(effective_after, int(last_event_id))

    return StreamingResponse(
        event_bus.stream(sqlite, run_id, after_seq=effective_after),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{run_id}/resume", response_model=RunCreatedResponse, status_code=status.HTTP_202_ACCEPTED)
async def resume_checkpointed_run(
    run_id: str,
    secrets: RequestSecrets = Depends(extract_request_secrets),
    orchestrator: RunOrchestrator = Depends(get_orchestrator),
) -> RunCreatedResponse:
    """Resume a degraded or interrupted run from its last LangGraph SQLite checkpoint."""
    try:
        run = await orchestrator.resume_run(run_id=run_id, secrets=secrets)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return RunCreatedResponse(
        run_id=run["id"],
        status=run["status"],
        mode=run["mode"],
        events_url=f"/api/v1/runs/{run['id']}/events",
        run_url=f"/api/v1/runs/{run['id']}",
    )
