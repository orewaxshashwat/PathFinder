# PathFinder Web Frontend (`apps/web`)

Next.js 15.5 (App Router, React 19, TypeScript `strict: true`, Tailwind CSS v4) frontend for **PathFinder 2.0**, pairing a WebGL/GLSL editorial showcase (`/`) with the interactive verifiable research-to-code studio (`/workbench`).

## Routes & Architecture

- **`/` — Editorial Showcase (`src/components/landing/`)**
  - Three.js GPU GLSL shader scenes (`HeroField3D`, `MosaicShowcase3D`, `GalleryRibbon3D`) with rounded-box SDF Fresnel glass optics and velocity-coupled chromatic aberration.
  - Lenis zero-rerender `motionBus`, pinned scroll-stepped `CapabilityShowcase` (`01 Read First` → `06 Knowledge Cache`), live `BenchmarksBand`, optical frosted glass slabs (`.glass-slab-light` / `.glass-slab-dark`), and custom dark scrollbars.
  - **Light (`#f4f4f5`) ↔ Matte Charcoal Dark (`#18191c`)** theme switch persisted in `ThemeProvider` (non-sensitive UI preference only).
- **`/workbench` — Interactive Studio (`src/components/workbench/`)**
  - **Top Bar & Security:** Live `/health` status pill, provider readiness indicators (`gemini`, `groq`, `openrouter`, `ollama`, `tinyfish`), and `SecretsModal` wired to RAM-only `SecretsProvider` (`X-LLM-Api-Key`, `X-LLM-Provider`, `X-GitHub-Token` — never stored in `localStorage`, cookies, or URLs).
  - **Composer & History:** `Codebase` / `Literature` modes, up to 3 GitHub repo URLs (`MAX_REPOS_PER_RUN = 3`), optional HTTPS `doc_url`, `is_private_repo` cache bypass, `force_refresh`, `.pdf`/`.txt`/`.pptx` drag-and-drop (**20 MB** total limit), auto-routing JSON `POST /api/v1/runs` vs multipart `POST /api/v1/runs/upload`.
  - **Live SSE & Proof Views:** Custom `fetch` SSE reader (`src/lib/sse.ts`, `?after_seq=` + `Last-Event-ID` replay, deduped by `seq`, `Resume Checkpoint`), Grounding Score gauge (`>= 0.75` cache gate) + `Export PDF` / `Export BibTeX (.bib)`, `Gap Matrix` heatmap + Bridge Path + safe TinySearch links, structured `SoftwarePlan` / `LiteratureReport`, `@xyflow/react` **Blast-Radius Graph** (deterministic BFS hop-depth layout), XSS-safe `react-markdown` + `remark-gfm`, and slide-over **Click-to-Proof Evidence Drawer** for `EvidenceChunk` excerpts and AST `FileProfile` symbols.

## Quick Start

1. Start the FastAPI backend (`apps/api`) on `http://localhost:8000`:
   ```bash
   cd apps/api
   uvicorn app.main:app --reload --port 8000
   ```
2. Install dependencies, configure the API URL, and start Next.js:
   ```bash
   cd apps/web
   npm install
   cp .env.example .env.local   # Sets NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
   npm run dev
   ```
3. Open `http://localhost:3000` (showcase) or `http://localhost:3000/workbench` (studio).

## Checks & Production Build

```bash
cd apps/web
npm run typecheck
npm run build
npm run start
```

> **API Contract:** Mirrors [`docs/API_CONTRACT.md`](../../docs/API_CONTRACT.md) inside `src/types/api.ts`.
> **Deployment Note:** On Vercel, set **Root Directory = `apps/web`** and configure `NEXT_PUBLIC_API_BASE_URL` to your deployed FastAPI backend URL. Never expose provider keys or GitHub PATs via `NEXT_PUBLIC_*`.
