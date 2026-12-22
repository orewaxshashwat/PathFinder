"""Local embedding cascade that never blocks or fails offline uploads."""

from pathlib import Path
from typing import Protocol, Sequence

import httpx

from app.core.config import Settings


class Embedder(Protocol):
    """Async embedding protocol returning dense vectors or None when unavailable."""

    @property
    def name(self) -> str: ...

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]] | None: ...


class DefaultEmbeddingProvider:
    """Attempts local Ollama embeddings, then cached local ONNX, or returns None cleanly.

    Never initiates surprise network model downloads during request handling.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._resolved_name = "none"

    @property
    def name(self) -> str:
        return self._resolved_name

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]] | None:
        if not texts:
            return []

        ollama_vecs = await self._try_ollama_embed(texts)
        if ollama_vecs is not None:
            self._resolved_name = f"ollama:{self.settings.ollama_embed_model}"
            return ollama_vecs

        onnx_vecs = self._try_cached_chroma_onnx(texts)
        if onnx_vecs is not None:
            self._resolved_name = "chroma-onnx-local"
            return onnx_vecs

        self._resolved_name = "none"
        return None

    async def _try_ollama_embed(self, texts: Sequence[str]) -> list[list[float]] | None:
        if not self.settings.enable_ollama_fallback or not self.settings.ollama_base_url.strip():
            return None

        base = self.settings.ollama_base_url.rstrip("/")
        if base.endswith("/v1"):
            base = base[:-3]

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.0)) as client:
                resp = await client.post(
                    f"{base}/api/embed",
                    json={"model": self.settings.ollama_embed_model, "input": list(texts)},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    embeddings = data.get("embeddings")
                    if isinstance(embeddings, list) and len(embeddings) == len(texts):
                        return [[float(x) for x in vec] for vec in embeddings]
        except Exception:
            return None
        return None

    @staticmethod
    def _try_cached_chroma_onnx(texts: Sequence[str]) -> list[list[float]] | None:
        """Use Chroma's ONNX embedder ONLY if model files are already cached on disk."""
        cache_dir = Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2"
        if not cache_dir.is_dir():
            return None
        has_model_files = any(
            p.is_file() and p.stat().st_size > 1024
            for p in cache_dir.rglob("*")
        )
        if not has_model_files:
            return None

        try:
            from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

            ef = ONNXMiniLM_L6_V2()
            vectors = ef(list(texts))
            return [[float(x) for x in vec] for vec in vectors]
        except Exception:
            return None
