"""Section-aware document loading, chunking, embeddings cascade, and Hybrid RRF RAG."""

from app.retrieval.chunker import DocumentChunk, chunk_sections
from app.retrieval.embeddings import DefaultEmbeddingProvider, Embedder
from app.retrieval.hybrid_rag import (
    HybridRAG,
    IndexStats,
    RetrievalResult,
    RetrievedChunk,
    reciprocal_rank_fusion,
)
from app.retrieval.loaders import ExtractedSection, extract_sections_from_upload

__all__ = [
    "DefaultEmbeddingProvider",
    "DocumentChunk",
    "Embedder",
    "ExtractedSection",
    "HybridRAG",
    "IndexStats",
    "RetrievalResult",
    "RetrievedChunk",
    "chunk_sections",
    "extract_sections_from_upload",
    "reciprocal_rank_fusion",
]
