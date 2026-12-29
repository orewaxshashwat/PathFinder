# PathFinder

**An AI research and coding assistant that checks its own facts instead of guessing.**

When you give PathFinder a GitHub repository, research paper(s), or a technical question, most AI tools just skim a summary and sometimes make things up—fake links, nonexistent files, or vague advice. PathFinder works like a careful researcher:

1. **Reads first:** Maps out real repository files, dependencies, code symbols, papers, and web sources *before* asking the AI anything.
2. **Shows its proof:** Every recommendation points to the exact file, page/slide, or URL it came from.
3. **Double-checks itself:** Verifies cited paths, symbols, and URLs deterministically and surfaces a real **Grounding Score**.
4. **Finds the gaps:** Spots missing concepts, prerequisite jumps, contradictions, and Paper ↔ Repo implementation gaps—combining canonical concept normalization, balanced per-paper retrieval, and citation-verified LLM deep gaps with an ordered bridge/reading path and real links to fill them *(M4 + M5.5)*.
5. **Remembers verified answers:** Saves high-trust, public results so future similar questions finish faster and refine intelligently over time—and keeps working in 0-Token offline mode if all AI providers hit rate limits.

> **Technical Stack:** Python 3.14 (FastAPI + Bounded LangGraph + SQLite WAL/FTS5 + ChromaDB) + Rust (`PyO3` / `maturin`) + Next.js 15.5 (React 19, TypeScript, Tailwind v4, Three.js GLSL, `@xyflow/react`)  
> **Frontend Contract:** See [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

---

## 4-Layer Anti-Hallucination Shield

| Layer | Mechanism | Goal |
| :--- | :--- | :--- |
| **1. Ground Truth Before AI** | GitHub REST API, `RepoBlueprint`, `commit_sha` / `file_shas`, static AST & import graph, TinySearch/TinyFetch | Model never guesses what files, symbols, or URLs exist |
| **2. Cited Hybrid Retrieval** | Balanced SQLite FTS5 (BM25) + SHA-256 isolated ChromaDB fused via RRF (`k=60`) with `sub_queries` expansion & per-doc guarantees | Every uploaded paper stays represented with exact `[file · p.X]` provenance |
| **3. Deterministic Grounding Audit** | Mechanical check of every cited file path, symbol, document, and URL *(M4)* | Real `grounding_score` that catches and flags unverified claims |
| **4. Verified-Only Knowledge Cache** | Only public, non-degraded, high-score runs enter cache; stale refs caught via blob-SHA delta diffing *(M4 + M5)* | Never recycles hallucinations or stale repo plans |

---

## Monorepo Layout

```text
PathFinder/
├── apps/
│   ├── api/                 # FastAPI + LangGraph + SQLite FTS5 + ChromaDB backend
│   │   └── app/
│   │       ├── core/        # Typed settings, RAM-only secret ContextVar, SSRF & upload guards
│   │       ├── profiler/    # RepoProfiler Protocol, GitHub REST client, AST & blast radius
│   │       ├── providers/   # 4-tier LLM router (BYOK -> Gemini -> Groq -> OpenRouter -> Ollama -> 0-Token)
│   │       ├── retrieval/   # PDF/PPTX/TXT loaders, chunker, Hybrid RRF RAG, TinySearch/TinyFetch
│   │       ├── agents/      # Checkpointed LangGraph workflows (AsyncSqliteSaver)
│   │       ├── storage/     # SQLite WAL + FTS5 & SHA-256 isolated ChromaDB collections
│   │       ├── routes/      # REST & SSE endpoints (/health, /api/v1/runs)
│   │       └── services/    # Async run orchestrator & live SSE event bus
│   └── web/                 # Next.js 15.5 + TypeScript showcase (/) and interactive /workbench
│       └── src/
│           ├── app/         # App Router pages (/, /workbench), globals.css, Theme/Secrets providers
│           ├── components/
│           │   ├── landing/   # WebGL GLSL scenes (HeroField3D, MosaicShowcase3D, GalleryRibbon3D), Capabilities, Benchmarks
│           │   └── workbench/ # Composer + 20 MB dropzone, SSE trace, Gap Matrix, Blast-Radius Graph, Evidence Drawer
│           ├── context/     # RAM-only SecretsProvider & dual-theme ThemeProvider
│           ├── lib/         # Typed REST client (api.ts), custom fetch SSE reader (sse.ts), scroll bus
│           └── types/       # Frozen API/SSE TypeScript contracts mirroring apps/api/app/schemas/
├── crates/                  # Rust PyO3 native extension (Milestone 5: AST, petgraph, delta diffing)
├── docs/                    # Architecture blueprint & frozen OpenAPI/SSE contract
├── evals/                   # Anti-hallucination & failover benchmark harness (Milestone 4)
├── requirements.txt
└── .env.example
```

---

## Frontend Showcase & `/workbench` (`apps/web`)

| Route | Purpose | Highlights |
| :--- | :--- | :--- |
| **`/`** | Editorial Showcase | Premotio × Jesper Landberg-inspired landing page with GPU GLSL shaders (`HeroField3D`, `MosaicShowcase3D`, `GalleryRibbon3D`), rounded-rect SDF Fresnel optical glass, pinned scroll-stepped `CapabilityShowcase` (`01` → `06`), and live **Light (`#f4f4f5`) ↔ Matte Charcoal Dark (`#18191c`)** theme switch |
| **`/workbench`** | Interactive Research & Code Studio | Live `/health` + provider readiness bar, RAM-only BYOK & GitHub PAT modal (`SecretsProvider`), searchable run history, multi-repo composer (up to 3 repos + `.pdf`/`.txt`/`.pptx` drag-and-drop with `20 MB` cap), custom `fetch` SSE timeline (`?after_seq=` replay + `Resume Checkpoint`), Grounding Score ring & `Export PDF` / `Export BibTeX (.bib)`, `Gap Matrix` heatmap + ordered Bridge Path + verified TinySearch links, structured `SoftwarePlan` / `LiteratureReport`, interactive `@xyflow/react` **Blast-Radius Graph** (deterministic BFS hop-depth layout), XSS-safe `react-markdown` + `remark-gfm` tab, and slide-over **Click-to-Proof Evidence Drawer** |

> **Bundle Split:** `/` stays lean at **`68.7 kB`** (`220 kB` First Load JS); `@xyflow/react` and Markdown rendering stay route-split inside `/workbench` (**`158 kB`**, `309 kB` First Load JS).

---

## Milestone Progress

- [x] **M1 — Foundation & Contracts:** Monorepo scaffold, SQLite WAL + FTS5 schema, SHA-256 isolated ChromaDB collections, SSRF & upload guards (20 MB cap, magic signatures), RAM-only secret context (`X-LLM-Api-Key`, `X-GitHub-Token`), async job runner + SSE streaming (`/api/v1/runs`), and `pytest` suite.
- [x] **M2 — Tiered LLM Gateway & Hybrid RAG:** Automatic failover (`BYOK -> Gemini -> Groq -> OpenRouter -> Ollama -> 0-Token Evidence Workbench`), section-aware PDF/PPTX/TXT loaders, SQLite FTS5 + Chroma RRF search (`k=60`), durable LangGraph `AsyncSqliteSaver` checkpointing, and `POST /api/v1/runs/{run_id}/resume`.
- [x] **M3 — GitHub Profiler, Static AST/Blast-Radius & TinyFish:** `RepoProfiler` Protocol, frozen `RepoBlueprint` (with `commit_sha`, `tree_sha`, and per-file Git blob `file_shas`), Python stdlib `ast` + manifest parsers (`pyproject.toml`, `requirements*.txt`, `package.json`, `Cargo.toml`, `go.mod`) + JS/TS scanner, iterative BFS blast-radius graph, GitHub REST client (commit-SHA cache + `private: true` defense-in-depth override), and SSRF-guarded TinySearch & TinyFetch clients (**33/33 tests passing** + live verified).
- [x] **M4 — Bounded Agent, Grounding Verifier, Learning Gap Engine, Knowledge Cache & Export:** Multi-repo input (`repo_urls`, up to 3 repos), strict Pydantic `SoftwarePlan` / `LiteratureReport` / `GapReport`, O(N) deterministic **Gap Analysis Engine** (`coverage`, `prerequisite`, `contradiction`, `implementation` + Bridge Path + bounded TinySearch bridge links), deterministic **Grounding Verifier** (paths, symbols, docs, URLs -> real `grounding_score`), **Verified-Only Public Knowledge Cache** (`HIT_EXACT` / `HIT_REFINE` / `MISS` with blob-SHA delta diffing behind `KnowledgeMatcher`), `fpdf2` PDF & BibTeX export, updated `docs/API_CONTRACT.md` (`v2.0.0-m4`), and `evals/run_evals.py` (**38/38 tests passing**).
- [x] **M5 — Rust `PyO3` Core & Benchmarks:** Native [`crates/pathfinder_core`](crates/pathfinder_core/Cargo.toml) (`ignore`, `petgraph`, `rayon`, `sha2`) implementing `RustHybridProfiler` (`RepoProfiler` with docstring/block-comment skipping, full monorepo import resolution, and integer-indexed `RustBlastGraph`), `RustKnowledgeMatcher` (`KnowledgeMatcher` with lazy zero-waste `PyDict` overlap pruning and versioned `RustKnowledgeIndex` wired to metadata-only SQLite scans), and automatic pure-Python fallback (**6/6 `cargo test` + 46/46 `pytest` passing**).
- [x] **M5.5 — Deep Gap Accuracy & Balanced Retrieval:** Window-function grouped SQLite scan (`list_chunks_by_run_grouped`), multi-query `retrieve_balanced()` using planner `sub_queries` with `min_per_doc=2` (prevents paper starvation), canonical concept aliases & safe stemming (`canonicalize_concept`), and grounded 2-layer `deep_gaps` (`origin: "deterministic" | "llm_verified"`, ungrounded refs stripped & empty proposals dropped, `deep_gaps_merged` SSE event) (**50/50 `pytest` passing**, `evals/run_evals.py` passing).
- [x] **M6a–M6d — Next.js Showcase & Interactive `/workbench`:**
  - **Editorial Showcase (`/`):** Premotio × Jesper Landberg-inspired landing page with GPU GLSL shaders (`HeroField3D`, `MosaicShowcase3D`, `GalleryRibbon3D`) using rounded-rect SDF Fresnel optics, pinned scroll-stepped `CapabilityShowcase` (`01` → `06`), optical frosted glass slabs, custom dark scrollbars, and a **Light (`#f4f4f5`) ↔ Matte Charcoal Dark (`#18191c`)** theme switch (`/` = `68.7 kB`, `220 kB` First Load JS).
  - **Interactive Workbench (`/workbench`):** Live `/health` + provider readiness bar, RAM-only BYOK/GitHub PAT modal (`SecretsProvider`), searchable run history, multi-repo composer (up to 3 GitHub URLs + `.pdf`/`.txt`/`.pptx` drag-and-drop with `20 MB` cap), custom `fetch` SSE timeline (`?after_seq=` replay + `Resume Checkpoint`), Grounding Score ring & `Export PDF` / `Export BibTeX (.bib)`, `Gap Matrix` heatmap + ordered Bridge Path + safe TinySearch links, structured `SoftwarePlan` / `LiteratureReport`, interactive `@xyflow/react` **Blast-Radius Graph** (deterministic BFS depth layout), XSS-safe `react-markdown` + `remark-gfm` tab, and slide-over **Click-to-Proof Evidence Drawer** (`/workbench` = `158 kB`, `309 kB` First Load JS; **live verified** on Literature run `ed85f699` + PathFinder repo & paper upload `345f013d` with `27 nodes · 74 edges`, `100%` grounding, `0` console/network errors).
- [ ] **M6e — Deployment & Production Wiring:** Multi-stage Rust + Python `Dockerfile`, persistent `/data` volume hosting (`apps/api`), Vercel hosting (`apps/web`), and live `CORS_ORIGINS` verification.

### Milestone 5 Benchmark Snapshot (`Python 3.14` vs. `rust-pyo3-v2`)

Measured via `python evals/benchmark_rust_vs_python.py` (absolute ms vary with CPU load; ratios reflect apples-to-apples runs in the same invocation):

| Workload | Pure Python | Rust PyO3 | Speedup / Note |
| :--- | ---: | ---: | :--- |
| **Repo Profile (400 Py+TS files)** | `60.400 ms` | `18.489 ms` | **3.27x faster** (parallel extract + full import graph + tree SHA) |
| **Knowledge Matcher (indexed 2k)** | `21.272 ms` | `0.696 ms` | **30.56x faster** (`RustKnowledgeIndex` + `rayon`) |
| **Knowledge Matcher (cold 2k lazy)** | `21.272 ms` | `1.392 ms` | **15.28x faster** (borrowed `PyDict` pruning skips non-overlapping SHAs) |
| **SQLite Cache Lookup (500 rows)** | `29.688 ms` | `8.377 ms` | **3.54x faster** (metadata-only scan + versioned `RustKnowledgeIndex`) |
| **SHA-256 Tree Hash (1,000 files)** | `0.886 ms` | `0.184 ms` | **4.82x faster** (zero-copy `PyDict` borrows) |
| **Blast-Radius (indexed 1.5k, full)** | `2.729 ms` | `2.228 ms` | **1.22x faster** (integer-indexed `petgraph` + Rust-sorted depths) |
| **Blast-Radius (indexed 1.5k, d=8)** | `0.036 ms` | `0.028 ms` | **1.29x faster** (cached `RustBlastGraph`) |
| **Blast-Radius (cold 1.5k, d=8)** | `0.036 ms` | `0.033 ms` | **1.09x faster** (lazy BFS over borrowed `PyDict`) |

---

## Security & Privacy Guarantees

- **RAM-Only Secrets (Backend & Browser):** User API keys (`X-LLM-Api-Key`) and GitHub PATs (`X-GitHub-Token`) exist strictly in React memory (`SecretsProvider`) on the frontend and request-scoped `ContextVar` memory on the backend—never saved to `localStorage`, cookies, URLs, SQLite, checkpoints, or logs.
- **Private Repo Isolation:** If either the caller sets `is_private_repo=true` *or* GitHub metadata returns `private: true`, shared caches are forcibly bypassed.
- **SSRF & Upload Safety:** External URLs enforce `https://` and reject private/internal IPs (with DNS resolution before TinyFetch). Uploads stream-validate extensions, binary magic signatures, path safety, and total byte caps.

---

## Quick Start (Backend API)

Install dependencies from the repo root (or `apps/api/requirements.txt`):

```bash
pip install -r requirements.txt
```

Configure `.env` and start the API server:

```bash
cp .env.example .env   # Add any API keys you want configured
cd apps/api
uvicorn app.main:app --reload --port 8000
```

Run the test suite:

```bash
cd apps/api
pytest -v
```

### Optional: Build & Benchmark the Native Rust `PyO3` Extension

If Rust (`rustup`) and `maturin` are installed, compile `crates/pathfinder_core` and run the apples-to-apples benchmark:

```bash
cd crates/pathfinder_core
cargo test --no-default-features   # Set PYO3_PYTHON if Python isn't on PATH
maturin build --release
pip install --force-reinstall target/wheels/pathfinder_core-*.whl
cd ../..
python evals/benchmark_rust_vs_python.py
```

Open interactive OpenAPI docs at `http://localhost:8000/docs`.

## Quick Start (Frontend Web App)

```bash
cd apps/web
npm install
cp .env.example .env.local   # Sets NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
npm run dev                  # Showcase at http://localhost:3000 & Workbench at /workbench
```

Typecheck and production build:

```bash
cd apps/web
npm run typecheck
npm run build
npm run start                # Serves production bundle on http://localhost:3000
```
