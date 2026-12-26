"""Deterministic Grounding Verifier auditing cited paths, symbols, documents, and URLs."""

import re
from typing import Sequence

from app.profiler.schemas import RepoBlueprint
from app.schemas.deliverables import GapReport, GroundingReport, LiteratureReport, SoftwarePlan

CACHE_SCORE_THRESHOLD = 0.75

_CODE_EXTS = (
    "py", "pyi", "ts", "tsx", "js", "jsx", "mjs", "cjs", "rs", "go", "java",
    "kt", "c", "h", "cpp", "hpp", "cs", "rb", "php", "sql", "toml", "json",
    "yaml", "yml", "mod",
)
_BACKTICK_PATH_RE = re.compile(
    rf"`([A-Za-z0-9_.\-/]+(?:\.(?:{'|'.join(_CODE_EXTS)})))`"
)
_URL_RE = re.compile(r"https?://[^\s\)\]>\"'`]+")
_BRACKET_DOC_RE = re.compile(r"\[([A-Za-z0-9_.\- ]+\.(?:pdf|pptx|txt|md))(?:\s*[·•,]\s*p\.?\s*\d+)?\]", re.IGNORECASE)


def _normalize_url(raw: str) -> str:
    return raw.strip().rstrip(".,;:!?)")


def _path_matches_repo(candidate: str, known_files: set[str], suffix_set: set[str]) -> bool:
    norm = candidate.strip().replace("\\", "/").lstrip("./")
    if norm in known_files:
        return True
    if norm in suffix_set:
        return True
    return False


def _build_path_indexes(blueprints: Sequence[RepoBlueprint]) -> tuple[set[str], set[str], set[str]]:
    known_files: set[str] = set()
    suffix_set: set[str] = set()
    symbols: set[str] = set()
    for bp in blueprints:
        for path in bp.files:
            clean = path.replace("\\", "/").lstrip("./")
            known_files.add(clean)
            parts = clean.split("/")
            for idx in range(len(parts)):
                suffix_set.add("/".join(parts[idx:]))
        for sym in bp.all_symbol_names():
            symbols.add(sym)
            if "." in sym:
                symbols.add(sym.split(".", 1)[1])
    return known_files, suffix_set, symbols


def verify_grounding(
    *,
    markdown_report: str,
    repo_blueprints: Sequence[RepoBlueprint] = (),
    known_doc_names: Sequence[str] = (),
    known_urls: Sequence[str] = (),
    software_plan: SoftwarePlan | None = None,
    literature_report: LiteratureReport | None = None,
    gap_report: GapReport | None = None,
    degraded: bool = False,
    cache_threshold: float = CACHE_SCORE_THRESHOLD,
) -> GroundingReport:
    """Mechanically verify every concrete citation emitted in a PathFinder deliverable."""
    known_files, suffix_set, known_symbols = _build_path_indexes(repo_blueprints)
    allowed_docs = {d.strip().lower() for d in known_doc_names if d and d.strip()}
    allowed_urls = {_normalize_url(u) for u in known_urls if u and u.strip()}
    for bp in repo_blueprints:
        allowed_urls.add(_normalize_url(bp.repo_url))
    if gap_report is not None:
        for gap in gap_report.gaps:
            for link in gap.bridge_links:
                allowed_urls.add(_normalize_url(link.url))

    # --- 1. File Paths ---
    candidate_paths: set[str] = set()
    for match in _BACKTICK_PATH_RE.findall(markdown_report or ""):
        if "/" in match or match.lower() in {"pyproject.toml", "package.json", "requirements.txt", "cargo.toml", "go.mod"}:
            candidate_paths.add(match.strip().replace("\\", "/").lstrip("./"))
    if software_plan is not None:
        for ch in software_plan.target_changes:
            if ch.file_path.strip():
                candidate_paths.add(ch.file_path.strip().replace("\\", "/").lstrip("./"))

    verified_paths: list[str] = []
    unverified_paths: list[str] = []
    if known_files:
        for path in sorted(candidate_paths):
            if _path_matches_repo(path, known_files, suffix_set):
                verified_paths.append(path)
            else:
                unverified_paths.append(path)

    # --- 2. Code Symbols (from structured SoftwarePlan) ---
    verified_symbols: list[str] = []
    unverified_symbols: list[str] = []
    if software_plan is not None and known_symbols:
        seen_syms: set[str] = set()
        for ch in software_plan.target_changes:
            for sym in ch.symbols:
                clean_sym = sym.strip()
                if not clean_sym or clean_sym in seen_syms:
                    continue
                seen_syms.add(clean_sym)
                if clean_sym in known_symbols or (
                    "." in clean_sym and clean_sym.split(".", 1)[1] in known_symbols
                ):
                    verified_symbols.append(clean_sym)
                else:
                    unverified_symbols.append(clean_sym)

    # --- 3. URLs ---
    candidate_urls: set[str] = {_normalize_url(u) for u in _URL_RE.findall(markdown_report or "")}
    if literature_report is not None:
        for u in literature_report.cited_urls:
            if u.strip():
                candidate_urls.add(_normalize_url(u))

    verified_urls: list[str] = []
    unverified_urls: list[str] = []
    for url in sorted(candidate_urls):
        if url in allowed_urls:
            verified_urls.append(url)
        else:
            unverified_urls.append(url)

    # --- 4. Document Citations ---
    candidate_docs: set[str] = set()
    for match in _BRACKET_DOC_RE.findall(markdown_report or ""):
        candidate_docs.add(match.strip().lower())

    verified_docs: list[str] = []
    unverified_docs: list[str] = []
    if candidate_docs:
        for doc in sorted(candidate_docs):
            if doc in allowed_docs:
                verified_docs.append(doc)
            else:
                unverified_docs.append(doc)

    # --- 5. Score & Cache Gate ---
    verified_claims = len(verified_paths) + len(verified_symbols) + len(verified_urls) + len(verified_docs)
    unverified_claims = len(unverified_paths) + len(unverified_symbols) + len(unverified_urls) + len(unverified_docs)
    total_claims = verified_claims + unverified_claims

    notes: list[str] = []
    if total_claims == 0:
        # Honest anti-bluff score: do not grant 1.0 to prose carrying zero verifiable citations.
        score = 0.0 if degraded else 0.5
        notes.append("No verifiable file paths, symbols, document citations, or URLs were cited.")
    else:
        score = round(verified_claims / total_claims, 4)

    if unverified_paths:
        notes.append(f"Flagged {len(unverified_paths)} unverified file path(s) not present in profiled repo tree.")
    if unverified_symbols:
        notes.append(f"Flagged {len(unverified_symbols)} unverified symbol(s) not found via AST profiling.")
    if unverified_urls:
        notes.append(f"Flagged {len(unverified_urls)} unverified URL(s) not returned by TinySearch/TinyFetch.")
    if unverified_docs:
        notes.append(f"Flagged {len(unverified_docs)} unverified document citation(s).")
    if degraded:
        notes.append("Degraded 0-token run is never eligible for the shared Knowledge Cache.")

    passed_cache_gate = (not degraded) and (score >= cache_threshold)

    return GroundingReport(
        grounding_score=score,
        total_claims=total_claims,
        verified_claims=verified_claims,
        verified_paths=verified_paths,
        unverified_paths=unverified_paths,
        verified_symbols=verified_symbols,
        unverified_symbols=unverified_symbols,
        verified_urls=verified_urls,
        unverified_urls=unverified_urls,
        verified_docs=verified_docs,
        unverified_docs=unverified_docs,
        passed_cache_gate=passed_cache_gate,
        notes=notes,
    )
