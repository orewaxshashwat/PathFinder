<div align="center">

# PathFinder 2.0

**A verifiable research-to-code engine that reads real files and papers first, audits every claim deterministically, and refuses to bluff.**

[![Live App](https://img.shields.io/badge/Live_App-usepathfinder.vercel.app-0d0d10?style=flat-square&logo=vercel&logoColor=white)](https://usepathfinder.vercel.app)
[![Workbench](https://img.shields.io/badge/Workbench-%2Fworkbench-10b981?style=flat-square)](https://usepathfinder.vercel.app/workbench)
[![API Docs](https://img.shields.io/badge/API_Docs-OpenAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://pathfinder-api-ipld.onrender.com/docs)
[![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.14-3776AB?style=flat-square&logo=python&logoColor=white)](apps/api)
[![Rust](https://img.shields.io/badge/Rust-PyO3%20v2-000000?style=flat-square&logo=rust&logoColor=white)](crates/pathfinder_core)
[![Next.js](https://img.shields.io/badge/Next.js-15.5-000000?style=flat-square&logo=nextdotjs&logoColor=white)](apps/web)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](LICENSE)

[**Live Showcase**](https://usepathfinder.vercel.app) · [**Interactive Workbench**](https://usepathfinder.vercel.app/workbench) · [**API Health**](https://pathfinder-api-ipld.onrender.com/health) · [**API Contract**](docs/API_CONTRACT.md) · [**Deployment Guide**](docs/DEPLOYMENT.md)

</div>

---

## Why PathFinder?

Most AI research and coding tools skim a snippet and improvise—inventing file paths, missing contradictions between papers, and citing unverified links. **PathFinder wraps the model in deterministic engineering:**

1. **Reads first (0 tokens):** Profiles real GitHub trees, manifests, AST symbols, blob SHAs, and reverse import graphs *before* prompting any LLM.
2. **Balances every source:** Fuses SQLite FTS5 (BM25) + SHA-256-isolated ChromaDB via Reciprocal Rank Fusion (`k=60`) with `min_per_doc` quotas so long papers never starve shorter ones.
3. **Audits every claim:** Mechanically verifies cited file paths, symbols, documents, and URLs into a real **Grounding Score** (`>= 0.75` cache gate).
4. **Maps learning & Paper ↔ Repo gaps:** Surfaces missing concepts, prerequisites, contradictions, and unimplemented requirements—plus an ordered **Bridge Path** and verified TinySearch links.
5. **Survives quota outages:** Fails over cleanly across **BYOK → Gemini → Groq → OpenRouter → Ollama → 0-Token Evidence Workbench** without crashing.

---

## Live Production Deployment

| Service | Host | URL | Notes |
| :--- | :--- | :--- | :--- |
| **Frontend (`/` + `/workbench`)** | Vercel (Hobby) | [`usepathfinder.vercel.app`](https://usepathfinder.vercel.app) | Next.js 15.5 + Three.js GLSL + `@xyflow/react` |
| **Backend API (`FastAPI` + `Rust PyO3 v2`)** | Render (Free Docker) | [`pathfinder-api-ipld.onrender.com`](https://pathfinder-api-ipld.onrender.com/health) | Multi-stage `Dockerfile` (`python:3.12-slim` + `maturin`); sleeps after 15 min idle with ephemeral disk |

> Switching to persistent storage (Railway via [`railway.json`](railway.json) or an Oracle Cloud Always Free VM) requires zero backend rewrites—just point the frontend env var or DNS `CNAME` to the new container. See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

---

## System Architecture

```mermaid
flowchart LR
    U[Browser<br/>Next.js 15 + WebGL + React Flow] -->|REST / Multipart 20 MB / RAM-only Headers| API[FastAPI Orchestrator<br/>SSE Event Bus]
    API --> SEC[SSRF & Upload Guards<br/>RAM-only ContextVar]
    SEC --> PROF[RepoProfiler<br/>Rust PyO3 v2 / Python fallback]
    SEC --> RAG[Hybrid RAG<br/>SQLite FTS5 + Chroma RRF k=60]
    SEC --> WEB[TinySearch / TinyFetch<br/>SSRF-guarded]
    PROF --> LG[Bounded LangGraph<br/>AsyncSqliteSaver]
    RAG --> LG
    WEB --> LG
    LG --> LLM[4-Tier LLM Gateway<br/>BYOK -> Gemini -> Groq -> OpenRouter -> Ollama -> 0-Token]
    LG --> GAP[2-Layer Gap Engine<br/>deterministic + llm_verified]
    GAP --> VER[Deterministic Grounding Verifier<br/>Paths, Symbols, Docs, URLs]
    VER -->|Public & score >= 0.75| CACHE[Knowledge Cache<br/>RustKnowledgeIndex + Blob-SHA Delta]
    VER --> EXP[PDF & BibTeX Export]
    API -.->|Live SSE ?after_seq=| U
```

### 4-Layer Anti-Hallucination Shield

| Layer | Mechanism | Guarantee |
| :--- | :--- | :--- |
| **1. Ground Truth Before AI** | GitHub REST API, `RepoBlueprint`, `commit_sha` / `file_shas`, static AST & import graph | Model never guesses which files, symbols, or dependencies exist |
| **2. Balanced Hybrid Retrieval** | Window-grouped SQLite FTS5 (BM25) + SHA-256-isolated ChromaDB via RRF (`k=60`, `min_per_doc=2`) | Every uploaded paper stays represented with `[file · p.X]` provenance |
| **3. Deterministic Grounding Audit** | Mechanical check of every cited path, symbol, document, and URL | Real `grounding_score` that flags unverified claims |
| **4. Verified-Only Knowledge Cache** | Public, non-degraded runs scoring `>= 0.75` cached with blob-SHA delta diffing | Never recycles hallucinations, private code, or stale commits |

---

## Frontend Showcase & `/workbench` (`apps/web`)

| Route | First Load JS | Highlights |
| :--- | ---: | :--- |
| **`/`** | `68.7 kB` (`220 kB` total) | Editorial showcase with GPU GLSL shaders (`HeroField3D`, `MosaicShowcase3D`, `GalleryRibbon3D`), rounded-rect SDF Fresnel optical glass, pinned scroll-stepped `CapabilityShowcase` (`01` → `06`), custom dark scrollbars, and live **Light (`#f4f4f5`) ↔ Matte Charcoal Dark (`#18191c`)** theme switch |
| **`/workbench`** | `158 kB` (`309 kB` total) | Live `/health` + provider readiness bar, RAM-only BYOK & GitHub PAT modal, searchable run history, multi-repo composer (up to 3 repos + `.pdf`/`.txt`/`.pptx` dropzone, `20 MB` cap), custom `fetch` SSE timeline (`?after_seq=` replay + `Resume Checkpoint`), Grounding Score ring & PDF/BibTeX exports, `Gap Matrix` heatmap + Bridge Path + safe TinySearch links, structured `SoftwarePlan`/`LiteratureReport`, interactive `@xyflow/react` **Blast-Radius Graph** (deterministic BFS hop-depth layout), XSS-safe `react-markdown` + `remark-gfm`, and slide-over **Click-to-Proof Evidence Drawer** |

---

## Rust `PyO3 v2` Benchmarks

Measured via `python evals/benchmark_rust_vs_python.py` (`Python 3.14` vs. native `rust-pyo3-v2` with `ignore`, `petgraph`, `rayon`, `sha2`):

| Workload | Pure Python | Rust PyO3 v2 | Speedup |
| :--- | ---: | ---: | :--- |
| **Knowledge Matcher (indexed 2k)** | `21.272 ms` | `0.696 ms` | **30.56x faster** (`RustKnowledgeIndex` + `rayon`) |
| **Knowledge Matcher (cold 2k lazy)** | `21.272 ms` | `1.392 ms` | **15.28x faster** (borrowed `PyDict` overlap pruning) |
| **SHA-256 Tree Hash (1,000 files)** | `0.886 ms` | `0.184 ms` | **4.82x faster** (zero-copy `PyDict` borrows) |
| **SQLite Cache Lookup (500 rows)** | `29.688 ms` | `8.377 ms` | **3.54x faster** (metadata-only scan + versioned index) |
| **Repo Profile (400 Py+TS files)** | `60.400 ms` | `18.489 ms` | **3.27x faster** (parallel extract + import graph) |
| **Blast-Radius (indexed 1.5k, d=8)** | `0.036 ms` | `0.028 ms` | **1.29x faster** (cached `RustBlastGraph`) |
| **Blast-Radius (indexed 1.5k, full)** | `2.729 ms` | `2.228 ms` | **1.22x faster** (integer-indexed `petgraph`) |
| **Blast-Radius (cold 1.5k, d=8)** | `0.036 ms` | `0.033 ms` | **1.09x faster** (lazy BFS over borrowed `PyDict`) |

*(All `8/8` workloads beat pure Python; automatic pure-Python fallback remains built in if the native wheel is absent.)*

---

## Security & Privacy Guarantees

- **RAM-Only Secrets (Backend & Browser):** User API keys (`X-LLM-Api-Key`) and GitHub PATs (`X-GitHub-Token`) exist strictly in React memory (`SecretsProvider`) on the client and request-scoped `ContextVar` memory on the server—never persisted to `localStorage`, cookies, URLs, SQLite, checkpoints, or logs.
- **Private Repo Isolation:** Shared caches are forcibly bypassed if either the caller sets `is_private_repo=true` *or* GitHub metadata returns `private: true`.
- **SSRF & Upload Safety:** External URLs enforce `https://` and block private/internal IPs (with DNS resolution before TinyFetch). Uploads stream-validate extensions (`.pdf`, `.txt`, `.pptx`), binary magic signatures, path safety, and the `20 MB` cap.
- **XSS-Safe Rendering:** Markdown reports render through `react-markdown` + `remark-gfm` (zero `dangerouslySetInnerHTML`), and all external links pass strict `https://`/`http://` protocol validation (`safeHref()`).

---

## Monorepo Layout

```text
PathFinder/
├── apps/
│   ├── api/                 # FastAPI + LangGraph + SQLite WAL/FTS5 + ChromaDB backend
│   │   ├── app/             # core, profiler, providers, retrieval, agents, storage, verifiers, routes, services
│   │   └── tests/           # 50 pytest unit, integration, and security tests
│   └── web/                 # Next.js 15.5 showcase (/) and interactive /workbench
│       └── src/             # app, components/{landing,workbench}, context, lib, types
├── crates/pathfinder_core/  # Native Rust PyO3 v2 crate (AST, petgraph, rayon, SHA-256 delta diffing)
├── docs/                    # Architecture Blueprint PDF, API_CONTRACT.md, DEPLOYMENT.md
├── evals/                   # Anti-hallucination eval harness & Rust-vs-Python benchmark suite
├── Dockerfile               # Multi-stage Python 3.12 + Rust maturin production container
├── render.yaml              # Render Free Blueprint config
└── railway.json             # Railway persistent-volume upgrade config
```

---

## Local Quick Start

### 1. Backend (`apps/api`)

```bash
pip install -r requirements.txt
cp .env.example .env         # Add any optional API keys
cd apps/api
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

### 2. Frontend (`apps/web`)

```bash
cd apps/web
npm install
cp .env.example .env.local   # Sets NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
npm run dev                  # Showcase at / and Studio at /workbench
```

### 3. Tests, Typecheck & Build

```bash
# Backend test suite (50 tests) + evals
cd apps/api && pytest -v
python evals/run_evals.py

# Frontend checks
cd apps/web && npm run typecheck && npm run build

# Optional: compile & benchmark native Rust PyO3 v2 extension
cd crates/pathfinder_core
cargo test --no-default-features
maturin build --release
pip install --force-reinstall target/wheels/pathfinder_core-*.whl
cd ../.. && python evals/benchmark_rust_vs_python.py
```

---

## Milestones

- [x] **M1 — Foundation & Contracts:** Monorepo scaffold, SQLite WAL/FTS5, isolated ChromaDB, SSRF/upload guards, RAM-only secrets, async SSE runner (`20/20` tests).
- [x] **M2 — Tiered LLM Gateway & Hybrid RAG:** 4-tier failover, PDF/PPTX/TXT chunker, RRF (`k=60`), LangGraph `AsyncSqliteSaver` checkpointing + `/resume`.
- [x] **M3 — GitHub Profiler, Static AST & TinyFish:** `RepoBlueprint`, blob SHAs, Python/JS/TS AST & blast radius, TinySearch/TinyFetch (`33/33` tests).
- [x] **M4 — Bounded Agent, Verifier, Gap Engine & Cache:** Multi-repo (up to 3), deterministic Grounding Score, Gap Matrix + Bridge Path, verified-only Knowledge Cache, PDF/BibTeX exports (`38/38` tests).
- [x] **M5 — Rust `PyO3 v2` Core & Benchmarks:** `RustHybridProfiler`, `RustKnowledgeMatcher`, `RustBlastGraph`, pure-Python fallback (`6/6` Cargo + `46/46` pytest, `8/8` faster).
- [x] **M5.5 — Deep Gap Accuracy & Balanced Retrieval:** Grouped SQLite window scan, `retrieve_balanced()` (`min_per_doc=2`), canonical concept aliases, citation-verified `deep_gaps` (`50/50` pytest + evals PASS).
- [x] **M6a–M6d — Next.js Showcase & Interactive `/workbench`:** GLSL optical glass showcase, dual Light/`#18191c` Dark theme, composer + `20 MB` dropzone, live SSE trace, Gap Matrix, `@xyflow/react` Blast-Radius Graph, Evidence Drawer (live verified on runs `ed85f699` & `345f013d`).
- [x] **M6e — Production Deployment:** Multi-stage `Dockerfile`, `render.yaml`, `railway.json`, Vercel (`usepathfinder.vercel.app`) + Render Free (`pathfinder-api-ipld.onrender.com`) wired and health-verified (`0` console/CORS errors).
- [ ] **Post-Launch:** Attach custom `.xyz` domain DNS once processed, run live production end-to-end LLM run, and optionally move backend to persistent storage.

---

## License

Released under the [MIT License](LICENSE).
