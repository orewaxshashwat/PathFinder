"""Section-aware overlapping text chunker preserving document provenance."""

from dataclasses import dataclass
from typing import Any, Sequence

from app.retrieval.loaders import ExtractedSection


@dataclass(slots=True)
class DocumentChunk:
    """Indexed document chunk carrying provenance metadata for evidence linking."""

    chunk_id: str
    source_id: str
    filename: str
    sha256: str
    page_or_slide: int | None
    chunk_index: int
    title: str
    content: str

    def to_sqlite_record(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "source_id": self.source_id,
            "filename": self.filename,
            "sha256": self.sha256,
            "page_or_slide": self.page_or_slide,
            "chunk_index": self.chunk_index,
            "title": self.title,
            "content": self.content,
        }

    def citation_label(self) -> str:
        if self.page_or_slide is not None:
            return f"{self.filename} · p.{self.page_or_slide}"
        return self.filename


def _split_text_with_overlap(text: str, *, chunk_size: int, chunk_overlap: int) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    step_back = min(chunk_overlap, max(0, chunk_size // 3))

    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            # Prefer splitting cleanly at paragraph or sentence/word boundaries.
            para_break = cleaned.rfind("\n\n", start + chunk_size // 2, end)
            line_break = cleaned.rfind("\n", start + chunk_size // 2, end)
            space_break = cleaned.rfind(" ", start + chunk_size // 2, end)
            best_break = max(para_break, line_break, space_break)
            if best_break > start:
                end = best_break

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= len(cleaned):
            break
        next_start = max(start + 1, end - step_back)
        start = next_start

    return chunks


def chunk_sections(
    sections: Sequence[ExtractedSection],
    *,
    chunk_size: int = 900,
    chunk_overlap: int = 120,
) -> list[DocumentChunk]:
    """Split extracted sections into deterministic overlapping chunks."""
    all_chunks: list[DocumentChunk] = []
    running_index = 0

    for sec in sections:
        pieces = _split_text_with_overlap(
            sec.text, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        for piece in pieces:
            chunk_id = f"{sec.sha256[:12]}:{sec.page_or_slide or 0}:{running_index}"
            all_chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    source_id=sec.source_id,
                    filename=sec.filename,
                    sha256=sec.sha256,
                    page_or_slide=sec.page_or_slide,
                    chunk_index=running_index,
                    title=sec.title,
                    content=piece,
                )
            )
            running_index += 1

    return all_chunks
