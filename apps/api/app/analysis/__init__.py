"""Deterministic O(N) gap analysis across papers, repositories, and Paper <-> Repo pairs."""

from app.analysis.gap_engine import analyze_gaps, canonicalize_concept, format_gap_report_markdown

__all__ = ["analyze_gaps", "canonicalize_concept", "format_gap_report_markdown"]
