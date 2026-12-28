# PathFinder 2.0 — Frontend / Backend API Contract (`v2.0.0-m4`)

This document defines the REST and Server-Sent Events (SSE) contract between `apps/api` (FastAPI) and `apps/web` (Next.js).

> **Auto-generated TypeScript types:** Whenever the FastAPI server is running on port `8000`, generate exact TS interfaces directly from OpenAPI:
> ```bash
> npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts
> ```

---

## 1. Base URL, CORS & RAM-Only Secret Headers

- **Local Backend:** `http://localhost:8000`
- **CORS Allowed Origins (default):** `http://localhost:3000`, `http://127.0.0.1:3000`
- **Allowed Custom Request Headers:**
  - `X-LLM-Api-Key` *(optional)* — User-supplied BYOK key. Held strictly in RAM (`ContextVar`); never persisted to SQLite, checkpoints, or logs.
  - `X-LLM-Provider` *(optional)* — Hint such as `gemini`, `groq`, `openrouter`, `openai`, or `ollama`.
  - `X-GitHub-Token` *(optional)* — GitHub PAT for private repos. Held strictly in RAM; never persisted.

---

## 2. REST Endpoints

### `GET /health`
Returns service readiness and non-sensitive boolean provider availability flags.

### `POST /api/v1/runs` (`application/json`)
Starts an asynchronous **Codebase**, **Multi-Repo (up to 3)**, or **URL-only Literature** run. Returns `202 Accepted`.

```json
{
  "mode": "codebase",
  "query": "Compare testing and rate limiting gaps",
  "repo_url": null,
  "repo_urls": [
    "https://github.com/owner/repo-a",
    "https://github.com/owner/repo-b"
  ],
  "doc_url": "https://arxiv.org/abs/2303.18223",
  "is_private_repo": false,
  "force_refresh": false,
  "response_language": "English"
}
```
- `repo_url` (single) remains supported for backward compatibility and merges with `repo_urls` (deduplicated, max 3 repos; returns `422` if > 3).
- `force_refresh: true` bypasses the Verified-Only Public Knowledge Cache for this run.

### `POST /api/v1/runs/upload` (`multipart/form-data`)
Accepts PDF, TXT, and PPTX uploads (20 MB total cap, binary magic signature check) alongside form fields:
- `query`, `mode`, `response_language`, `repo_url`, `repo_urls` (comma-separated), `doc_url`, `is_private_repo`, `force_refresh`, `files`.

### `GET /api/v1/runs` & `GET /api/v1/runs/{run_id}`
List runs and fetch full detail (`sources`, `events`, `artifact.deliverable`, `artifact.markdown_report`).

### `POST /api/v1/runs/{run_id}/resume`
Resumes a degraded or interrupted run directly at synthesis using its saved LangGraph SQLite checkpoint (accepts updated `X-LLM-Api-Key`).

### `GET /api/v1/runs/{run_id}/export/pdf`
Downloads a generated PDF report (`application/pdf`) containing the Grounding Score, Gap Matrix, Bridge Path, and synthesis.

### `GET /api/v1/runs/{run_id}/export/bibtex`
Downloads verified citations & TinySearch bridge links as a `.bib` file (`application/x-bibtex`).

---

## 3. SSE Stream (`GET /api/v1/runs/{run_id}/events`)

Supports reliable reconnect replay via `Last-Event-ID` header or `?after_seq=<n>`.

Key event types:
- `run_queued`, `stage_started`, `stage_warning`, `stage_completed`
- `repo_profiled` *(includes `commit_sha`, `tree_sha`, `cache_hit`, `is_private`, `languages`)*
- `cache_checked` *(`HIT_EXACT` | `HIT_REFINE` | `MISS` | `BYPASSED_PRIVATE` | `BYPASSED_FORCE_REFRESH`)*
- `urls_fetched`, `web_searched`
- `rag_indexed`, `rag_retrieved`
- `gap_matrix_built` *(includes `compared_sources`, `matrix_rows`, `gaps_found`, `bridge_steps`)*
- `provider_fallback`, `llm_completed`
- `deep_gaps_merged` *(includes `proposed`, `added_verified`, `dropped_ungrounded` for LLM semantic gaps merged into `gap_report`)*
- `bridge_links_found` *(bounded TinySearch bridge links for top 1–2 gaps)*
- `grounding_verified` *(real `grounding_score`, verified/unverified counts, `passed_cache_gate`)*
- `knowledge_cached` *(only emitted for verified, non-degraded public runs scoring >= 0.75)*
- Terminal: `run_completed`, `run_degraded` (0-Token Offline Evidence Workbench), or `run_failed`.

---

## 4. `artifact.deliverable` Shape (`2.0.0-m4`)

- `milestone_stage`: `"M4_AGENT_VERIFIER_GAP_PIPELINE"`
- `repo_blueprint` *(first repo)* & `repo_blueprints` *(array of up to 3, including `file_shas`, `import_graph`, `reverse_import_graph`)*
- `gap_report`: `{ compared_sources, concept_matrix, gaps (each with origin: "deterministic" | "llm_verified"), bridge_path, summary }`
- `software_plan` *(codebase runs)* or `literature_report` *(research runs)*
- `grounding_report`: `{ grounding_score, verified_paths, unverified_paths, verified_symbols, unverified_symbols, verified_urls, unverified_urls, verified_docs, unverified_docs, passed_cache_gate, notes }`
- `knowledge_cache`: `{ status, cache_key, similarity_score, repo_deltas, reason }`
- `web_sources`, `evidence`, `uploads`, `provider_used`, `model_used`, `fallback_used`, `degraded`, `provider_attempts`
