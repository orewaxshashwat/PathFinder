# PathFinder

**An AI research and coding assistant that checks its own facts instead of guessing.**

When you give PathFinder a GitHub repository, research paper(s), or a technical question, most AI tools just skim a summary and sometimes make things up—fake links, nonexistent files, or vague advice. PathFinder works like a careful researcher:

1. **Reads first:** Maps out real repository files, dependencies, code symbols, papers, and web sources *before* asking the AI anything.
2. **Shows its proof:** Every recommendation points to the exact file, page/slide, or URL it came from.
3. **Double-checks itself:** Verifies cited paths, symbols, and URLs deterministically and surfaces a real **Grounding Score**.
4. **Finds the gaps:** Spots missing concepts, prerequisite jumps, contradictions, and Paper ↔ Repo implementation gaps—with an ordered bridge/reading path and real links to fill them *(Milestone 4)*.
5. **Remembers verified answers:** Saves high-trust, public results so future similar questions finish faster and refine intelligently over time—and keeps working in 0-Token offline mode if all AI providers hit rate limits.

> **Technical Stack:** Python 3.14 (FastAPI + Bounded LangGraph + SQLite WAL/FTS5 + ChromaDB) + Rust (`PyO3` / `maturin`) + Next.js (TypeScript)  
> **Frontend Contract:** See [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

---

## 4-Layer Anti-Hallucination Shield

| Layer | Mechanism | Goal |
| :--- | :--- | :--- |
| **1. Ground Truth Before AI** | GitHub REST API, `RepoBlueprint`, `commit_sha` / `file_shas`, static AST & import graph, TinySearch/TinyFetch | Model never guesses what files, symbols, or URLs exist |
| **2. Cited Hybrid Retrieval** | SQLite FTS5 (BM25) + SHA-256 isolated ChromaDB fused via Reciprocal Rank Fusion (`k=60`) | Exact `[file · p.X]` provenance tags instead of unranked dumps |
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
│   └── web/                 # Next.js + TypeScript frontend (UI workspace)
├── crates/                  # Rust PyO3 native extension (Milestone 5: AST, petgraph, delta diffing)
├── docs/                    # Architecture blueprint & frozen OpenAPI/SSE contract
├── evals/                   # Anti-hallucination & failover benchmark harness (Milestone 4)
├── requirements.txt
└── .env.example
```

---

## Milestone Progress

- [x] **M1 — Foundation & Contracts:** Monorepo scaffold, SQLite WAL + FTS5 schema, SHA-256 isolated ChromaDB collections, SSRF & upload guards (20 MB cap, magic signatures), RAM-only secret context (`X-LLM-Api-Key`, `X-GitHub-Token`), async job runner + SSE streaming (`/api/v1/runs`), and `pytest` suite.
- [x] **M2 — Tiered LLM Gateway & Hybrid RAG:** Automatic failover (`BYOK -> Gemini -> Groq -> OpenRouter -> Ollama -> 0-Token Evidence Workbench`), section-aware PDF/PPTX/TXT loaders, SQLite FTS5 + Chroma RRF search (`k=60`), durable LangGraph `AsyncSqliteSaver` checkpointing, and `POST /api/v1/runs/{run_id}/resume`.
- [x] **M3 — GitHub Profiler, Static AST/Blast-Radius & TinyFish:** `RepoProfiler` Protocol, frozen `RepoBlueprint` (with `commit_sha`, `tree_sha`, and per-file Git blob `file_shas`), Python stdlib `ast` + manifest parsers (`pyproject.toml`, `requirements*.txt`, `package.json`, `Cargo.toml`, `go.mod`) + JS/TS scanner, iterative BFS blast-radius graph, GitHub REST client (commit-SHA cache + `private: true` defense-in-depth override), and SSRF-guarded TinySearch & TinyFetch clients (**33/33 tests passing** + live verified).
- [x] **M4 — Bounded Agent, Grounding Verifier, Learning Gap Engine, Knowledge Cache & Export:** Multi-repo input (`repo_urls`, up to 3 repos), strict Pydantic `SoftwarePlan` / `LiteratureReport` / `GapReport`, O(N) deterministic **Gap Analysis Engine** (`coverage`, `prerequisite`, `contradiction`, `implementation` + Bridge Path + bounded TinySearch bridge links), deterministic **Grounding Verifier** (paths, symbols, docs, URLs -> real `grounding_score`), **Verified-Only Public Knowledge Cache** (`HIT_EXACT` / `HIT_REFINE` / `MISS` with blob-SHA delta diffing behind `KnowledgeMatcher`), `fpdf2` PDF & BibTeX export, updated `docs/API_CONTRACT.md` (`v2.0.0-m4`), and `evals/run_evals.py` (**38/38 tests passing**).
- [x] **M5 — Rust `PyO3` Core & Benchmarks:** Native [`crates/pathfinder_core`](crates/pathfinder_core/Cargo.toml) (`ignore`, `petgraph`, `rayon`, `sha2`) implementing `RustHybridProfiler` (`RepoProfiler` with docstring/block-comment skipping, full monorepo import resolution, and integer-indexed `RustBlastGraph`), `RustKnowledgeMatcher` (`KnowledgeMatcher` with lazy zero-waste `PyDict` overlap pruning and versioned `RustKnowledgeIndex` wired to metadata-only SQLite scans), and automatic pure-Python fallback (**6/6 `cargo test` + 46/46 `pytest` passing**).

### Milestone 5 Benchmark Snapshot (`Python 3.14` vs. `rust-pyo3-v2`)

Measured via `python evals/benchmark_rust_vs_python.py` (absolute ms vary with CPU load; ratios reflect apples-to-apples runs in the same invocation):

| Workload | Pure Python | Rust PyO3 | Speedup / Note |
| :--- | ---: | ---: | :--- |
| **Repo Profile (400 Py+TS files)** | `78.003 ms` | `19.729 ms` | **3.95x faster** (parallel extract + full import graph + tree SHA) |
| **Knowledge Matcher (indexed 2k)** | `22.209 ms` | `1.374 ms` | **16.16x faster** (`RustKnowledgeIndex` + `rayon`) |
| **Knowledge Matcher (cold 2k lazy)** | `22.209 ms` | `1.622 ms` | **13.69x faster** (borrowed `PyDict` pruning skips non-overlapping SHAs) |
| **SQLite Cache Lookup (500 rows)** | `59.276 ms` | `19.252 ms` | **3.08x faster** (metadata-only scan + versioned `RustKnowledgeIndex`) |
| **SHA-256 Tree Hash (1,000 files)** | `0.924 ms` | `0.181 ms` | **5.10x faster** (zero-copy `PyDict` borrows) |
| **Blast-Radius (indexed 1.5k, full)** | `2.377 ms` | `1.583 ms` | **1.50x faster** (integer-indexed `petgraph` + Rust-sorted depths) |
| **Blast-Radius (indexed 1.5k, d=8)** | `0.045 ms` | `0.036 ms` | **1.25x faster** (cached `RustBlastGraph`) |
| **Blast-Radius (cold 1.5k, d=8)** | `0.045 ms` | `2.134 ms` | `0.02x` (copying 1,500 dict keys outweighs ~20-node BFS) |

---

## Security & Privacy Guarantees

- **RAM-Only Secrets:** User API keys (`X-LLM-Api-Key`) and GitHub PATs (`X-GitHub-Token`) exist strictly in request-scoped `ContextVar` memory—never saved to SQLite, checkpoints, or logs.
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
