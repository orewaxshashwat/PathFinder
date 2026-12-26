"""Unicode-safe fpdf2 PDF report generator and BibTeX bibliography exporter."""

import re
from typing import Any

from fpdf import FPDF

_UNICODE_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("\u2192", "->"),
    ("\u2194", "<->"),
    ("\u2014", "--"),
    ("\u2013", "-"),
    ("\u2018", "'"),
    ("\u2019", "'"),
    ("\u201c", '"'),
    ("\u201d", '"'),
    ("\u2022", "-"),
    ("\u00b7", "|"),
    ("\u2026", "..."),
)


def _latin1_safe(text: str) -> str:
    cleaned = str(text or "")
    for src, dst in _UNICODE_REPLACEMENTS:
        cleaned = cleaned.replace(src, dst)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


def _slugify_key(text: str, fallback: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", text.lower())
    key = "".join(tokens[:3])[:24]
    return key or fallback


def _escape_bibtex(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", " ")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\n", " ")
        .strip()
    )


def render_bibtex(run: dict[str, Any], sources: list[dict[str, Any]], deliverable: dict[str, Any]) -> str:
    """Generate clean BibTeX entries from TinySearch results, fetched URLs, and uploaded docs."""
    entries: list[str] = []
    seen_urls: set[str] = set()

    def add_entry(
        *,
        entry_type: str,
        key_seed: str,
        idx: int,
        title: str,
        url: str | None = None,
        authors: list[str] | None = None,
        year: str | None = None,
        note: str | None = None,
    ) -> None:
        if url and url in seen_urls:
            return
        if url:
            seen_urls.add(url)
        key = f"{_slugify_key(key_seed, 'source')}{idx}"
        fields = [f"  title = {{{_escape_bibtex(title)}}}"]
        if authors:
            fields.append(f"  author = {{{_escape_bibtex(' and '.join(authors))}}}")
        if year:
            fields.append(f"  year = {{{_escape_bibtex(year)}}}")
        if url:
            fields.append(f"  url = {{{_escape_bibtex(url)}}}")
        if note:
            fields.append(f"  note = {{{_escape_bibtex(note)}}}")
        entries.append(f"@{entry_type}{{{key},\n" + ",\n".join(fields) + "\n}")

    idx = 1
    for item in deliverable.get("web_sources") or []:
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or url or f"Source {idx}")
        pub = str(item.get("published_date") or "")
        year = pub[:4] if len(pub) >= 4 and pub[:4].isdigit() else "2026"
        add_entry(
            entry_type="article" if "arxiv.org" in url else "misc",
            key_seed=title,
            idx=idx,
            title=title,
            url=url,
            authors=item.get("authors") or None,
            year=year,
            note="Retrieved via TinySearch",
        )
        idx += 1

    gap_report = deliverable.get("gap_report") or {}
    for gap in gap_report.get("gaps") or []:
        for link in gap.get("bridge_links") or []:
            url = str(link.get("url") or "").strip()
            title = str(link.get("title") or url)
            add_entry(
                entry_type="article" if "arxiv.org" in url else "misc",
                key_seed=title,
                idx=idx,
                title=title,
                url=url,
                year="2026",
                note=f"Bridge resource for gap: {gap.get('title', '')}",
            )
            idx += 1

    for src in sources:
        stype = str(src.get("source_type") or "")
        uri = str(src.get("uri_or_filename") or "")
        title = str(src.get("title") or uri)
        if stype in {"upload", "web_fetch", "reference_url", "github_repo"}:
            add_entry(
                entry_type="misc",
                key_seed=title,
                idx=idx,
                title=title,
                url=uri if uri.startswith("http") else None,
                year=str(run.get("created_at") or "2026")[:4],
                note=f"PathFinder source type: {stype}",
            )
            idx += 1

    if not entries:
        return "% No verifiable external references were recorded for this run.\n"
    return "\n\n".join(entries) + "\n"


def render_pdf_bytes(run: dict[str, Any], deliverable: dict[str, Any], markdown_report: str) -> bytes:
    """Render a clean, crash-proof PDF report containing Grounding Score, Gap Matrix, and synthesis."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", style="B", size=16)
    pdf.multi_cell(pdf.epw, 10, _latin1_safe("PathFinder 2.0 - Verified Report"), new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", size=10)
    score = deliverable.get("grounding_score")
    score_str = f"{float(score):.2f}" if score is not None else "N/A"
    cache_dec = (deliverable.get("knowledge_cache") or {}).get("status", "N/A")
    meta_lines = [
        f"Run ID: {run.get('id', 'unknown')}   |   Mode: {run.get('mode', 'unknown')}   |   Status: {run.get('status', 'unknown')}",
        f"Grounding Score: {score_str}   |   Provider: {run.get('provider_used', 'unknown')}   |   Cache: {cache_dec}",
        f"Query: {run.get('query', '')}",
    ]
    for line in meta_lines:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 6, _latin1_safe(line), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    gap_report = deliverable.get("gap_report") or {}
    gaps = gap_report.get("gaps") or []
    bridge_path = gap_report.get("bridge_path") or []
    if gaps:
        pdf.set_font("Helvetica", style="B", size=12)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 8, _latin1_safe("Detected Learning & Implementation Gaps"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=9.5)
        for idx, g in enumerate(gaps[:8], start=1):
            header = f"{idx}. [{str(g.get('gap_type', '')).upper()} | {g.get('severity', '')}] {g.get('title', '')}"
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, _latin1_safe(header), new_x="LMARGIN", new_y="NEXT")
            if g.get("missing_piece"):
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5, _latin1_safe(f"   Missing: {g['missing_piece']}"), new_x="LMARGIN", new_y="NEXT")
            if g.get("bridge_action"):
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5, _latin1_safe(f"   Bridge: {g['bridge_action']}"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    if bridge_path:
        pdf.set_font("Helvetica", style="B", size=12)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 8, _latin1_safe("Recommended Bridge Path / Reading Order"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=9.5)
        for step in bridge_path:
            line = f"{step.get('order', '')}. {step.get('title', '')} - {step.get('source_or_topic', '')}: {step.get('rationale', '')}"
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, _latin1_safe(line), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    pdf.set_font("Helvetica", style="B", size=12)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 8, _latin1_safe("Synthesis Report"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=9.5)
    for raw_line in (markdown_report or "No synthesis content.").splitlines():
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5, _latin1_safe(raw_line if raw_line.strip() else " "), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())
