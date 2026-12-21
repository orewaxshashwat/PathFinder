# PathFinder Web Frontend (`apps/web`)

This directory is reserved for the **Next.js (App Router + TypeScript + Tailwind CSS)** frontend.

## Quick Start for Frontend Development

1. Ensure the FastAPI backend (`apps/api`) is running locally at `http://localhost:8000`:
   ```bash
   cd apps/api
   uvicorn app.main:app --reload --port 8000
   ```
2. Read the frozen REST & SSE contract in [`docs/API_CONTRACT.md`](../../docs/API_CONTRACT.md).
3. You can also auto-generate TypeScript interfaces directly from FastAPI's OpenAPI schema:
   ```bash
   npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts
   ```
4. Pass user BYOK keys and private GitHub PATs via request headers (`X-LLM-Api-Key`, `X-GitHub-Token`)—never persist them to backend storage or URL query strings.
