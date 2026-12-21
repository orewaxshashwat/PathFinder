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

    def health_check(self) -> bool:
        """Verify Chroma client heartbeat."""
        return self._client.heartbeat() > 0
