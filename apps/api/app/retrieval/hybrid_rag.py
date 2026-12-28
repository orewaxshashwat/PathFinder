"""Hybrid retrieval engine combining SQLite FTS5 (BM25) + ChromaDB via Reciprocal Rank Fusion."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Sequence

from app.core.security import ValidatedUpload
from app.retrieval.chunker import DocumentChunk, chunk_sections
from app.retrieval.embeddings import Embedder
from app.retrieval.loaders import extract_sections_from_upload
from app.storage.chroma import ChromaStore
from app.storage.sqlite import SQLiteStore


@dataclass(slots=True)
class IndexStats:
    """Summary of chunks indexed during upload ingestion."""

    total_chunks: int
    indexed_collections: list[str]
    vector_indexed: bool
    embedder_name: str
    source_hashes: list[str]


@dataclass(slots=True)
class RetrievedChunk:
    """Ranked chunk returned by Hybrid RRF retrieval with source provenance."""

    chunk_id: str
    source_id: str
    filename: str
    sha256: str | None
    page_or_slide: int | None
    title: str
    content: str
    rrf_score: float
    fts_rank: int | None = None
    vector_rank: int | None = None

    def citation_label(self) -> str:
        if self.page_or_slide is not None:
            return f"{self.filename} · p.{self.page_or_slide}"
        return self.filename

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "source_id": self.source_id,
            "filename": self.filename,
            "sha256": self.sha256,
            "page_or_slide": self.page_or_slide,
            "title": self.title,
            "citation": self.citation_label(),
            "snippet": self.content[:320] + ("..." if len(self.content) > 320 else ""),
            "content": self.content,
            "rrf_score": round(self.rrf_score, 6),
            "fts_rank": self.fts_rank,
            "vector_rank": self.vector_rank,
        }


@dataclass(slots=True)
class RetrievalResult:
    """Retrieved evidence bundle along with retrieval telemetry."""

    chunks: list[RetrievedChunk] = field(default_factory=list)
    retrieval_mode: str = "empty"
    fts_hits: int = 0
    vector_hits: int = 0


def reciprocal_rank_fusion(
    fts_hits: Sequence[dict[str, Any]],
    vector_hits: Sequence[dict[str, Any]],
    *,
    k: int = 60,
    top_k: int = 6,
) -> list[RetrievedChunk]:
    """Merge ranked lexical (FTS5) and semantic (Chroma) result lists using RRF.

    Formula: score(d) = sum(1 / (k + rank_r(d))) for each retriever r containing d.
    """
    scores: dict[str, float] = defaultdict(float)
    fts_ranks: dict[str, int] = {}
    vector_ranks: dict[str, int] = {}
    records: dict[str, dict[str, Any]] = {}

    for rank, item in enumerate(fts_hits, start=1):
        cid = str(item["chunk_id"])
        scores[cid] += 1.0 / (k + rank)
        fts_ranks[cid] = rank
        records.setdefault(cid, item)

    for rank, item in enumerate(vector_hits, start=1):
        cid = str(item["chunk_id"])
        scores[cid] += 1.0 / (k + rank)
        vector_ranks[cid] = rank
        if cid not in records:
            meta = item.get("metadata") or {}
            records[cid] = {
                "chunk_id": cid,
                "source_id": meta.get("source_id", ""),
                "filename": meta.get("filename", "unknown"),
                "sha256": meta.get("sha256"),
                "page_or_slide": meta.get("page_or_slide") if meta.get("page_or_slide", -1) != -1 else None,
                "title": meta.get("title", meta.get("filename", "unknown")),
                "content": item.get("content", ""),
            }

    ranked_ids = sorted(
        scores.keys(),
        key=lambda cid: (
            -scores[cid],
            min(fts_ranks.get(cid, 10_000), vector_ranks.get(cid, 10_000)),
            cid,
        ),
    )

    fused: list[RetrievedChunk] = []
    for cid in ranked_ids[:top_k]:
        rec = records[cid]
        fused.append(
            RetrievedChunk(
                chunk_id=cid,
                source_id=str(rec.get("source_id", "")),
                filename=str(rec.get("filename", "unknown")),
                sha256=rec.get("sha256"),
                page_or_slide=rec.get("page_or_slide"),
                title=str(rec.get("title", rec.get("filename", "unknown"))),
                content=str(rec.get("content", "")),
                rrf_score=scores[cid],
                fts_rank=fts_ranks.get(cid),
                vector_rank=vector_ranks.get(cid),
            )
        )
    return fused


class HybridRAG:
    """Indexes documents into FTS5 + isolated Chroma collections and retrieves via RRF."""

    def __init__(
        self,
        sqlite: SQLiteStore,
        chroma: ChromaStore,
        *,
        embedder: Embedder | None = None,
    ) -> None:
        self.sqlite = sqlite
        self.chroma = chroma
        self.embedder = embedder

    async def index_uploads(
        self,
        *,
        run_id: str,
        uploads: Sequence[ValidatedUpload],
        source_id_by_sha: dict[str, str] | None = None,
    ) -> IndexStats:
        """Extract, chunk, and index uploads into SQLite FTS5 and isolated Chroma collections."""
        all_chunks: list[DocumentChunk] = []
        source_hashes: list[str] = []
        chunks_by_sha: dict[str, list[DocumentChunk]] = defaultdict(list)

        for upload in uploads:
            src_id = (source_id_by_sha or {}).get(upload.sha256, upload.sha256[:16])
            sections = await asyncio.to_thread(
                extract_sections_from_upload, upload, source_id=src_id
            )
            doc_chunks = chunk_sections(sections)
            all_chunks.extend(doc_chunks)
            chunks_by_sha[upload.sha256].extend(doc_chunks)
            if upload.sha256 not in source_hashes:
                source_hashes.append(upload.sha256)

        if all_chunks:
            await asyncio.to_thread(
                self.sqlite.index_chunks,
                run_id,
                [c.to_sqlite_record() for c in all_chunks],
            )

        indexed_collections: list[str] = []
        vector_indexed = False
        embedder_name = "none"

        if all_chunks and self.embedder is not None:
            for sha, doc_chunks in chunks_by_sha.items():
                if not doc_chunks:
                    continue
                collection = await asyncio.to_thread(self.chroma.get_or_create_doc_collection, sha)
                existing_count = await asyncio.to_thread(collection.count)
                if existing_count >= len(doc_chunks):
                    indexed_collections.append(collection.name)
                    vector_indexed = True
                    cached_name = (collection.metadata or {}).get("embedder")
                    embedder_name = str(cached_name or (self.embedder.name if self.embedder.name != "none" else "cached-collection"))
                    continue

                vectors = await self.embedder.embed_texts([c.content for c in doc_chunks])
                if vectors is None or len(vectors) != len(doc_chunks):
                    continue

                col_name = await asyncio.to_thread(
                    self.chroma.upsert_doc_chunks,
                    sha256=sha,
                    ids=[c.chunk_id for c in doc_chunks],
                    documents=[c.content for c in doc_chunks],
                    embeddings=vectors,
                    metadatas=[
                        {
                            "source_id": c.source_id,
                            "filename": c.filename,
                            "sha256": c.sha256,
                            "page_or_slide": c.page_or_slide if c.page_or_slide is not None else -1,
                            "title": c.title,
                        }
                        for c in doc_chunks
                    ],
                )
                indexed_collections.append(col_name)
                vector_indexed = True
                embedder_name = self.embedder.name

        return IndexStats(
            total_chunks=len(all_chunks),
            indexed_collections=indexed_collections,
            vector_indexed=vector_indexed,
            embedder_name=embedder_name,
            source_hashes=source_hashes,
        )

    async def retrieve(
        self,
        *,
        run_id: str,
        query: str,
        source_hashes: Sequence[str] = (),
        top_k: int = 6,
    ) -> RetrievalResult:
        """Retrieve relevant evidence chunks using SQLite FTS5 + Chroma RRF."""
        fts_hits = await asyncio.to_thread(self.sqlite.search_fts, run_id, query, limit=max(top_k * 2, 10))
        vector_hits: list[dict[str, Any]] = []

        if source_hashes and self.embedder is not None:
            query_vecs = await self.embedder.embed_texts([query])
            if query_vecs and len(query_vecs) == 1:
                qvec = query_vecs[0]
                for sha in source_hashes:
                    col_hits = await asyncio.to_thread(
                        self.chroma.query_doc_collection,
                        sha256=sha,
                        query_embedding=qvec,
                        n_results=max(top_k * 2, 10),
                    )
                    vector_hits.extend(col_hits)

                # Order merged vector hits across multiple uploaded documents by smallest distance.
                vector_hits.sort(key=lambda item: float(item.get("distance", 0.0)))

        if fts_hits and vector_hits:
            fused = reciprocal_rank_fusion(fts_hits, vector_hits, top_k=top_k)
            return RetrievalResult(
                chunks=fused,
                retrieval_mode="hybrid_rrf",
                fts_hits=len(fts_hits),
                vector_hits=len(vector_hits),
            )

        if fts_hits or vector_hits:
            fused = reciprocal_rank_fusion(fts_hits, vector_hits, top_k=top_k)
            mode = "fts5_only" if fts_hits else "vector_only"
            return RetrievalResult(
                chunks=fused,
                retrieval_mode=mode,
                fts_hits=len(fts_hits),
                vector_hits=len(vector_hits),
            )

        # Fallback: if query uses terms not matching literally (e.g. "summarize everything"),
        # supply leading chunks from the indexed run rather than returning empty evidence.
        fallback_rows = await asyncio.to_thread(self.sqlite.list_chunks_for_run, run_id, limit=top_k)
        if not fallback_rows:
            return RetrievalResult(chunks=[], retrieval_mode="empty", fts_hits=0, vector_hits=0)

        fallback_chunks = [
            RetrievedChunk(
                chunk_id=str(r["chunk_id"]),
                source_id=str(r["source_id"]),
                filename=str(r["filename"]),
                sha256=r.get("sha256"),
                page_or_slide=r.get("page_or_slide"),
                title=str(r.get("title", r["filename"])),
                content=str(r["content"]),
                rrf_score=0.0,
            )
            for r in fallback_rows
        ]
        return RetrievalResult(
            chunks=fallback_chunks,
            retrieval_mode="leading_fallback",
            fts_hits=0,
            vector_hits=0,
        )

    async def retrieve_balanced(
        self,
        *,
        run_id: str,
        query: str,
        queries: Sequence[str] = (),
        source_hashes: Sequence[str] = (),
        top_k: int = 10,
        min_per_doc: int = 2,
    ) -> RetrievalResult:
        """Multi-query RRF retrieval that guarantees representation from every indexed document.

        Prevents paper starvation when 3+ documents are uploaded and one document barely
        matches the phrasing of the user's top-level query.
        """
        query_list: list[str] = []
        seen_q: set[str] = set()
        for raw_q in (query, *queries):
            clean = raw_q.strip()
            low = clean.lower()
            if clean and low not in seen_q:
                seen_q.add(low)
                query_list.append(clean)
        if not query_list:
            query_list = [query]

        # Fuse FTS5 & vector rankings across main query + planner sub-queries.
        merged_fts: dict[str, dict[str, Any]] = {}
        fts_score: dict[str, float] = defaultdict(float)
        merged_vec: dict[str, dict[str, Any]] = {}
        vec_score: dict[str, float] = defaultdict(float)
        per_query_limit = max(top_k * 2, 12)

        for q in query_list[:4]:
            q_fts = await asyncio.to_thread(self.sqlite.search_fts, run_id, q, limit=per_query_limit)
            for rank, item in enumerate(q_fts, start=1):
                cid = str(item["chunk_id"])
                fts_score[cid] += 1.0 / (60 + rank)
                merged_fts.setdefault(cid, item)

            if source_hashes and self.embedder is not None:
                q_vecs = await self.embedder.embed_texts([q])
                if q_vecs and len(q_vecs) == 1:
                    qvec = q_vecs[0]
                    q_vec_hits: list[dict[str, Any]] = []
                    for sha in source_hashes:
                        col_hits = await asyncio.to_thread(
                            self.chroma.query_doc_collection,
                            sha256=sha,
                            query_embedding=qvec,
                            n_results=per_query_limit,
                        )
                        q_vec_hits.extend(col_hits)
                    q_vec_hits.sort(key=lambda item: float(item.get("distance", 0.0)))
                    for rank, item in enumerate(q_vec_hits, start=1):
                        cid = str(item["chunk_id"])
                        vec_score[cid] += 1.0 / (60 + rank)
                        merged_vec.setdefault(cid, item)

        ranked_fts = [
            merged_fts[cid] for cid in sorted(fts_score, key=lambda c: (-fts_score[c], c))
        ]
        ranked_vec = [
            merged_vec[cid] for cid in sorted(vec_score, key=lambda c: (-vec_score[c], c))
        ]

        pool_k = max(top_k * 3, 24)
        if ranked_fts and ranked_vec:
            pool = reciprocal_rank_fusion(ranked_fts, ranked_vec, top_k=pool_k)
            mode = "hybrid_rrf"
        elif ranked_fts or ranked_vec:
            pool = reciprocal_rank_fusion(ranked_fts, ranked_vec, top_k=pool_k)
            mode = "fts5_only" if ranked_fts else "vector_only"
        else:
            pool = []
            mode = "empty"

        # Guarantee at least `min_per_doc` chunks from every indexed document in the run.
        grouped_rows = await asyncio.to_thread(
            self.sqlite.list_chunks_by_run_grouped,
            run_id,
            per_doc_limit=max(min_per_doc, 2),
            max_docs=10,
        )
        all_filenames = sorted({str(r["filename"]) for r in grouped_rows})

        selected: list[RetrievedChunk] = []
        selected_ids: set[str] = set()
        per_doc_count: dict[str, int] = defaultdict(int)

        # Pass 1: pick top-scoring hits for each document up to `min_per_doc`.
        if min_per_doc > 0 and all_filenames:
            for ch in pool:
                if per_doc_count[ch.filename] < min_per_doc and ch.chunk_id not in selected_ids:
                    selected.append(ch)
                    selected_ids.add(ch.chunk_id)
                    per_doc_count[ch.filename] += 1

            # Backfill any document that had 0 query hits with leading chunks so it's never starved.
            for row in grouped_rows:
                fname = str(row["filename"])
                cid = str(row["chunk_id"])
                if per_doc_count[fname] < min_per_doc and cid not in selected_ids:
                    selected.append(
                        RetrievedChunk(
                            chunk_id=cid,
                            source_id=str(row["source_id"]),
                            filename=fname,
                            sha256=row.get("sha256"),
                            page_or_slide=row.get("page_or_slide"),
                            title=str(row.get("title", fname)),
                            content=str(row["content"]),
                            rrf_score=0.0,
                        )
                    )
                    selected_ids.add(cid)
                    per_doc_count[fname] += 1

        # Pass 2: fill remaining budget with highest overall RRF-scored chunks.
        effective_cap = max(top_k, len(selected))
        for ch in pool:
            if len(selected) >= effective_cap:
                break
            if ch.chunk_id not in selected_ids:
                selected.append(ch)
                selected_ids.add(ch.chunk_id)

        if not selected:
            return RetrievalResult(chunks=[], retrieval_mode="empty", fts_hits=0, vector_hits=0)

        if mode == "empty":
            mode = "leading_fallback"

        selected.sort(key=lambda c: (-c.rrf_score, c.filename, c.chunk_id))
        return RetrievalResult(
            chunks=selected,
            retrieval_mode=mode,
            fts_hits=len(ranked_fts),
            vector_hits=len(ranked_vec),
        )
