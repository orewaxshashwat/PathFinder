# PathFinder 2.0 — Frontend / Backend API Contract (`v2.0.0`)

This document defines the REST and Server-Sent Events (SSE) contract between `apps/api` (FastAPI) and `apps/web` (Next.js).

> **Auto-generated TypeScript types:** Whenever the FastAPI server is running on port `8000`, generate exact TS interfaces directly from OpenAPI:
> ```bash
> npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts
> ```

---

## 1. Base URL & CORS

- **Local Backend:** `http://localhost:8000`
- **CORS Allowed Origins (default):** `http://localhost:3000`, `http://127.0.0.1:3000`
- **Allowed Custom Request Headers:**
  - `X-LLM-Api-Key` *(optional)* — User-supplied BYOK key. Held strictly in RAM for the run; never stored in SQLite or logs.
  - `X-LLM-Provider` *(optional)* — Hint such as `gemini`, `groq`, `openrouter`, or `ollama`.
  - `X-GitHub-Token` *(optional)* — Fine-grained GitHub PAT for private repos. Held strictly in RAM; never persisted.

---

## 2. Endpoints

### `GET /health`
Returns service readiness and boolean provider configuration flags (never secret values).

```json
{
  "status": "ok",
  "service": "PATHFINDER API",
  "version": "2.0.0",
  "checks": { "sqlite": true, "chroma": true },
  "providers": {
    "gemini": true,
    "groq": false,
    "openrouter": false,
    "ollama": true,
    "tinyfish": true
  }
}
```

### `POST /api/v1/runs` (`application/json`)
Starts an asynchronous **Codebase** run or **URL-only Literature** run. Returns `202 Accepted` immediately.

**Request Body:**
```json
{
  "mode": "codebase",
  "query": "Add hybrid BM25 + dense vector retrieval with RRF",
  "repo_url": "https://github.com/owner/repository",
  "doc_url": null,
  "is_private_repo": false,
  "response_language": "English"
}
```

**Response (`202 Accepted`):**
```json
{
  "run_id": "9f2a1d...",
  "status": "queued",
  "mode": "codebase",
  "events_url": "/api/v1/runs/9f2a1d.../events",
  "run_url": "/api/v1/runs/9f2a1d..."
}
```

### `POST /api/v1/runs/upload` (`multipart/form-data`)
Starts a run with uploaded `.pdf`, `.txt`, or `.pptx` files (20 MB total limit).

**Form Fields:**
- `query` *(required string)*
- `mode` *(`"literature"` or `"codebase"`, default `"literature"`)*
- `response_language` *(default `"English"`)*
- `repo_url` *(optional string)*
- `doc_url` *(optional `https://` URL)*
- `is_private_repo` *(boolean, default `false`)*
- `files` *(zero or more `File` entries)*

Returns `202 Accepted` with the same `RunCreatedResponse` shape.

### `GET /api/v1/runs`
Paginated run history (`?limit=20&offset=0`).

### `GET /api/v1/runs/{run_id}`
Full run status, registered sources, persisted trace events, and generated artifact (`deliverable`, `markdown_report`, `pdf_path`).

### `POST /api/v1/runs/{run_id}/resume`
Resumes a `degraded` or interrupted run directly at the synthesis node from its persisted LangGraph SQLite checkpoint—without re-indexing uploaded documents—using any newly supplied `X-LLM-Api-Key` / `X-LLM-Provider` headers (`202 Accepted`, returns `RunCreatedResponse`).

### `GET /api/v1/runs/{run_id}/events` (SSE `text/event-stream`)
Streams live run progress frames (`run_queued`, `stage_started`, `rag_indexed`, `rag_retrieved`, `provider_fallback`, `stage_completed`, `llm_completed`, and terminal events `run_completed` / `run_degraded` / `run_failed`) and automatically replays missed events on reconnect (via `?after_seq=N` or `Last-Event-ID` header).

**SSE Frame Example:**
```text
id: 1
event: run_queued
data: {"run_id":"9f2a1d...","seq":1,"event_type":"run_queued","node_name":"intake","message":"Run accepted and persisted; awaiting worker execution.","payload":{"mode":"codebase","uploads_count":0},"created_at":"2026-12-21T11:00:00+00:00"}

id: 4
event: run_completed
data: {"run_id":"9f2a1d...","seq":4,"event_type":"run_completed","node_name":"verifier","message":"Run completed cleanly and artifact persisted.","payload":{"status":"completed","grounding_score":1.0},"created_at":"2026-12-21T11:00:01+00:00"}
```

> **Next.js Note:** Because browsers' native `EventSource` cannot send custom headers (`X-LLM-Api-Key`), pass those headers on `POST /api/v1/runs` (which starts the run) and connect `EventSource` cleanly to `GET /api/v1/runs/{run_id}/events` (which requires no secret headers).
