# PathFinder 2.0

**Verifiable Research-to-Code Engine** — Python FastAPI + Bounded LangGraph + Rust (`PyO3`) + Next.js.

PathFinder bridges research discovery and practical implementation with deterministic repository profiling, hybrid retrieval, grounding verification, and quota-resilient multi-LLM routing.

> **Architecture Blueprint:** See [`docs/PathFinder_Architecture_Blueprint.pdf`](docs/PathFinder_Architecture_Blueprint.pdf) and the frontend API spec in [`docs/API_CONTRACT.md`](docs/API_CONTRACT.md).

---

## Monorepo Layout

```text
PathFinder/
├── apps/
│   ├── api/                 # FastAPI + LangGraph + SQLite FTS5 + ChromaDB backend
│   └── web/                 # Next.js + TypeScript frontend (UI workspace)
├── crates/                  # Rust PyO3 native extension crates (Milestone 5)
├── docs/                    # Architecture PDF & frozen API contracts
├── .env.example
└── LICENSE
```

## Milestone Progress

- [x] **M1 — Foundation & Contracts:** Clean monorepo scaffold, SQLite WAL + FTS5 schema, isolated SHA-256 Chroma collections, SSRF & upload guards, RAM-only secret context (`X-LLM-Api-Key`, `X-GitHub-Token`), async job runner + SSE streaming (`/api/v1/runs`), and `pytest` verification.
- [ ] **M2 — LLM Gateway & Hybrid RAG:** BYOK $\rightarrow$ Gemini $\rightarrow$ Groq/OpenRouter $\rightarrow$ Ollama $\rightarrow$ 0-Token fallback, FTS5 + Chroma RRF search, LangGraph `SqliteSaver`.
- [ ] **M3 — GitHub Profiler & TinyFish:** Public/private repo tree + AST extraction, TinySearch + TinyFetch integration.
- [ ] **M4 — Bounded Agent, Verifier & PDF:** Anti-bluff Pydantic contracts, deterministic path/citation verifier, `fpdf2` PDF + BibTeX export, `evals/`.
- [ ] **M5 — Rust `PyO3` Core + Benchmarks:** Parallel AST & Blast-Radius crate (`crates/pathfinder_core`).

---

## Quick Start (Backend API)

```bash
cd apps/api
cp ../../.env.example ../../.env   # Add any API keys you want configured
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
```

Run tests:
```bash
cd apps/api
pytest
```

Open interactive OpenAPI docs at `http://localhost:8000/docs`.
