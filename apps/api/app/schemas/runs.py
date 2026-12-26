"""Frozen REST and SSE contracts shared between FastAPI and Next.js."""

from typing import Any, Literal

from pydantic import BaseModel, Field

RunMode = Literal["codebase", "literature"]
RunStatus = Literal["queued", "running", "completed", "degraded", "failed"]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    checks: dict[str, bool]
    providers: dict[str, bool]


MAX_REPOS_PER_RUN = 3


class RunCreateRequest(BaseModel):
    """JSON payload for creating a codebase, multi-repo, or URL-only literature run."""

    mode: RunMode = "codebase"
    query: str = Field(min_length=3, max_length=10_000)
    repo_url: str | None = Field(default=None, max_length=2048)
    repo_urls: list[str] = Field(default_factory=list, max_length=MAX_REPOS_PER_RUN)
    doc_url: str | None = Field(default=None, max_length=2048)
    is_private_repo: bool = False
    force_refresh: bool = False
    response_language: str = Field(default="English", min_length=2, max_length=64)


class RunCreatedResponse(BaseModel):
    run_id: str
    status: RunStatus
    mode: RunMode
    events_url: str
    run_url: str


class TraceEventItem(BaseModel):
    run_id: str
    seq: int
    event_type: str
    node_name: str | None = None
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class SourceItem(BaseModel):
    id: str
    source_type: str
    title: str
    uri_or_filename: str
    sha256: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ArtifactResponse(BaseModel):
    deliverable: dict[str, Any]
    markdown_report: str
    pdf_path: str | None = None
    created_at: str


class RunDetailResponse(BaseModel):
    id: str
    mode: RunMode
    status: RunStatus
    query: str
    repo_url: str | None = None
    doc_url: str | None = None
    is_private_repo: bool
    response_language: str
    provider_used: str | None = None
    grounding_score: float | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str
    sources: list[SourceItem] = Field(default_factory=list)
    events: list[TraceEventItem] = Field(default_factory=list)
    artifact: ArtifactResponse | None = None


class RunSummaryItem(BaseModel):
    id: str
    mode: RunMode
    status: RunStatus
    query: str
    repo_url: str | None = None
    doc_url: str | None = None
    is_private_repo: bool
    response_language: str
    provider_used: str | None = None
    grounding_score: float | None = None
    created_at: str
    updated_at: str


class RunListResponse(BaseModel):
    items: list[RunSummaryItem]
    limit: int
    offset: int
