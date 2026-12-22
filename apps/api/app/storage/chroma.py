"""Isolated ChromaDB storage wrapper using SHA-256 scoped document collections."""

from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings


class ChromaStore:
    """Manages per-document Chroma collections so uploads never leak across runs."""

    def __init__(self, persist_dir: Path | None = None, *, client: Any | None = None) -> None:
        chroma_settings = ChromaSettings(anonymized_telemetry=False)
        if client is not None:
            self._client = client
        elif persist_dir is not None:
            Path(persist_dir).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(persist_dir), settings=chroma_settings)
        else:
            self._client = chromadb.EphemeralClient(settings=chroma_settings)

    @staticmethod
    def collection_name_for_hash(sha256: str) -> str:
        """Build a deterministic, collision-resistant Chroma collection name for a file hash."""
        clean = sha256.strip().lower()
        if len(clean) < 16 or not all(ch in "0123456789abcdef" for ch in clean[:16]):
            raise ValueError("Invalid SHA-256 hex digest for Chroma collection name.")
        return f"doc_{clean[:16]}"

    def get_or_create_doc_collection(self, sha256: str) -> Any:
        """Return an isolated Chroma collection scoped exclusively to one document SHA-256."""
        name = self.collection_name_for_hash(sha256)
        return self._client.get_or_create_collection(name=name, metadata={"sha256": sha256})

    def has_collection(self, sha256: str) -> bool:
        name = self.collection_name_for_hash(sha256)
        existing = [col.name for col in self._client.list_collections()]
        return name in existing

    def upsert_doc_chunks(
        self,
        *,
        sha256: str,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> str:
        """Upsert pre-embedded chunks into the SHA-256 scoped collection."""
        collection = self.get_or_create_doc_collection(sha256)
        collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return collection.name

    def query_doc_collection(
        self,
        *,
        sha256: str,
        query_embedding: list[float],
        n_results: int = 8,
    ) -> list[dict[str, Any]]:
        """Query one SHA-256 isolated collection using a pre-computed query vector."""
        if not self.has_collection(sha256):
            return []
        collection = self.get_or_create_doc_collection(sha256)
        count = collection.count()
        if count <= 0:
            return []
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(n_results, count),
            include=["documents", "metadatas", "distances"],
        )
        ids = (results.get("ids") or [[]])[0]
        docs = (results.get("documents") or [[]])[0]
        metas = (results.get("metadatas") or [[]])[0]
        dists = (results.get("distances") or [[]])[0]
        hits: list[dict[str, Any]] = []
        for idx, doc_id in enumerate(ids):
            hits.append(
                {
                    "chunk_id": doc_id,
                    "content": docs[idx] if idx < len(docs) else "",
                    "metadata": metas[idx] if idx < len(metas) else {},
                    "distance": float(dists[idx]) if idx < len(dists) else 0.0,
                }
            )
        return hits

    def health_check(self) -> bool:
        """Verify Chroma client heartbeat."""
        return self._client.heartbeat() > 0
