"""Section-aware document extractors for PDF, PPTX, and TXT/Markdown uploads."""

from dataclasses import dataclass
from io import BytesIO
import re

from pptx import Presentation
from pypdf import PdfReader

from app.core.security import ValidatedUpload

_MD_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+)$")


@dataclass(slots=True)
class ExtractedSection:
    """Logical section extracted from an uploaded document with provenance metadata."""

    source_id: str
    filename: str
    sha256: str
    page_or_slide: int | None
    title: str
    text: str


def extract_sections_from_upload(
    upload: ValidatedUpload,
    *,
    source_id: str,
) -> list[ExtractedSection]:
    """Extract ordered text sections from an in-memory ValidatedUpload."""
    ext = upload.extension.lower()
    if ext == ".pdf":
        return _extract_pdf(upload, source_id=source_id)
    if ext == ".pptx":
        return _extract_pptx(upload, source_id=source_id)
    return _extract_text(upload, source_id=source_id)


def _extract_pdf(upload: ValidatedUpload, *, source_id: str) -> list[ExtractedSection]:
    reader = PdfReader(BytesIO(upload.content))
    sections: list[ExtractedSection] = []
    for page_num, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if not text:
            continue
        sections.append(
            ExtractedSection(
                source_id=source_id,
                filename=upload.filename,
                sha256=upload.sha256,
                page_or_slide=page_num,
                title=f"{upload.filename} (Page {page_num})",
                text=text,
            )
        )
    return sections


def _extract_pptx(upload: ValidatedUpload, *, source_id: str) -> list[ExtractedSection]:
    presentation = Presentation(BytesIO(upload.content))
    sections: list[ExtractedSection] = []
    for slide_num, slide in enumerate(presentation.slides, start=1):
        parts: list[str] = []
        slide_title = ""
        if slide.shapes.title and getattr(slide.shapes.title, "text", "").strip():
            slide_title = slide.shapes.title.text.strip()

        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                txt = (shape.text_frame.text or "").strip()
                if txt:
                    parts.append(txt)
            elif getattr(shape, "has_table", False):
                table_rows: list[str] = []
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        table_rows.append(" | ".join(cells))
                if table_rows:
                    parts.append("\n".join(table_rows))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = (slide.notes_slide.notes_text_frame.text or "").strip()
            if notes:
                parts.append(f"[Speaker Notes] {notes}")

        combined = "\n\n".join(parts).strip()
        if not combined:
            continue

        title = f"{upload.filename} — {slide_title}" if slide_title else f"{upload.filename} (Slide {slide_num})"
        sections.append(
            ExtractedSection(
                source_id=source_id,
                filename=upload.filename,
                sha256=upload.sha256,
                page_or_slide=slide_num,
                title=title,
                text=combined,
            )
        )
    return sections


def _extract_text(upload: ValidatedUpload, *, source_id: str) -> list[ExtractedSection]:
    raw = upload.content.decode("utf-8", errors="replace").replace("\r\n", "\n").strip()
    if not raw:
        return []

    sections: list[ExtractedSection] = []
    current_title = upload.filename
    buffer: list[str] = []

    for line in raw.splitlines():
        match = _MD_HEADING_RE.match(line.strip())
        if match:
            if buffer:
                body = "\n".join(buffer).strip()
                if body:
                    sections.append(
                        ExtractedSection(
                            source_id=source_id,
                            filename=upload.filename,
                            sha256=upload.sha256,
                            page_or_slide=None,
                            title=current_title,
                            text=body,
                        )
                    )
                buffer = []
            current_title = f"{upload.filename} — {match.group(2).strip()}"
            buffer.append(line)
        else:
            buffer.append(line)

    if buffer:
        body = "\n".join(buffer).strip()
        if body:
            sections.append(
                ExtractedSection(
                    source_id=source_id,
                    filename=upload.filename,
                    sha256=upload.sha256,
                    page_or_slide=None,
                    title=current_title,
                    text=body,
                )
            )
    return sections
