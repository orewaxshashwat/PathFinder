"""Deterministic O(N) Gap Analysis Engine (0 LLM tokens) powering anti-bluff GapReport seeds.

Supports:
1. Multi-paper comparison (coverage, assumed/prerequisite cues, assumption contradictions).
2. Multi-repo comparison (up to 3 RepoBlueprints: dependencies, languages, testing, modules).
3. Paper <-> Repo implementation gap analysis when both repositories and documents are present.
4. Ordered Bridge Path / Reading Order guiding researchers and engineers from foundation to target.
"""

from collections import Counter, defaultdict
import re
from typing import Any, Sequence

from app.profiler.schemas import RepoBlueprint
from app.schemas.deliverables import (
    BridgeStep,
    ConceptMatrixRow,
    CoverageStatus,
    GapItem,
    GapReport,
)

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")
_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "have", "has", "had",
    "not", "but", "you", "your", "can", "will", "into", "more", "than", "then", "also", "such",
    "using", "used", "use", "based", "data", "system", "method", "methods", "results", "result",
    "paper", "study", "analysis", "approach", "model", "models", "show", "shows", "shown", "between",
    "through", "over", "under", "when", "where", "which", "while", "these", "those", "their", "they",
    "each", "other", "both", "all", "one", "two", "three", "first", "second", "new", "high", "low",
    "may", "might", "could", "should", "would", "been", "being", "about", "after", "before", "because",
    "however", "therefore", "thus", "within", "without", "across", "only", "well", "very", "most",
    "section", "figure", "table", "page", "slide", "notes", "introduction", "conclusion", "abstract",
    "http", "https", "com", "org", "www", "pdf", "txt", "pptx", "file", "files", "code", "work",
}

_CONTRAST_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("ideal", "real", "Idealized vs. real-world/non-ideal assumptions"),
    ("equilibrium", "transient", "Steady-state/equilibrium vs. transient/time-dependent behavior"),
    ("reversible", "irreversible", "Reversible vs. irreversible process assumptions"),
    ("linear", "nonlinear", "Linear approximation vs. nonlinear dynamics"),
    ("static", "dynamic", "Static vs. dynamic system modeling"),
    ("synchronous", "asynchronous", "Synchronous vs. asynchronous execution model"),
    ("dense", "sparse", "Dense vector vs. sparse lexical representation"),
    ("offline", "online", "Offline batch vs. online real-time operation"),
    ("centralized", "distributed", "Centralized vs. distributed architecture"),
    ("local", "cloud", "Local/on-device vs. cloud-hosted execution"),
    ("supervised", "unsupervised", "Supervised vs. unsupervised learning regime"),
    ("deterministic", "stochastic", "Deterministic vs. stochastic/probabilistic behavior"),
)

_PREREQ_CUE_RE = re.compile(
    r"\b(?:assuming|assumed|given that|recall that|prerequisite|requires knowledge of|well-known)\b",
    re.IGNORECASE,
)

# Canonical concept aliases reducing false "missing" cells across papers & codebases.
_CONCEPT_ALIASES: dict[str, str] = {
    "auth": "authentication",
    "authn": "authentication",
    "authz": "authorization",
    "oauth": "authentication",
    "oauth2": "authentication",
    "jwt": "authentication",
    "authenticate": "authentication",
    "authenticated": "authentication",
    "authenticating": "authentication",
    "throttling": "rate-limit",
    "throttle": "rate-limit",
    "throttled": "rate-limit",
    "rate-limiter": "rate-limit",
    "rate-limiting": "rate-limit",
    "limiter": "rate-limit",
    "limiting": "rate-limit",
    "embedding": "embedding",
    "embeddings": "embedding",
    "embedder": "embedding",
    "vector": "vector",
    "vectors": "vector",
    "vectorized": "vector",
    "transformer": "transformer",
    "transformers": "transformer",
    "tokenization": "tokenizer",
    "tokenize": "tokenizer",
    "tokenized": "tokenizer",
    "tokens": "token",
    "caching": "cache",
    "cached": "cache",
    "caches": "cache",
    "pytest": "testing",
    "unittest": "testing",
    "tests": "testing",
    "test": "testing",
    "tested": "testing",
    "async": "asynchronous",
    "sync": "synchronous",
    "non-linear": "nonlinear",
    "non-ideal": "nonideal",
    "llms": "llm",
    "fts5": "bm25",
    "fts": "bm25",
    "rrf": "fusion",
    "monorepo": "multirepo",
    "multi-repo": "multirepo",
    "optimizing": "optimization",
    "optimize": "optimization",
    "optimized": "optimization",
    "evaluating": "evaluation",
    "evaluate": "evaluation",
    "evaluated": "evaluation",
    "evals": "evaluation",
    "indexing": "index",
    "indexed": "index",
    "indexes": "index",
    "retrieval": "retrieve",
    "retrieving": "retrieve",
    "retrieved": "retrieve",
    "verifying": "verification",
    "verify": "verification",
    "verified": "verification",
    "verifier": "verification",
    "profiling": "profiler",
    "profiled": "profiler",
    "profiler": "profiler",
    "concurrency": "concurrent",
    "parallelism": "parallel",
    "parallelized": "parallel",
    "quantized": "quantization",
    "quantize": "quantization",
    "distilled": "distillation",
    "distill": "distillation",
    "finetune": "finetuning",
    "fine-tune": "finetuning",
    "fine-tuning": "finetuning",
}

_PROTECTED_TERMS = {
    "equilibrium", "transient", "reversible", "irreversible", "linear", "nonlinear",
    "static", "dynamic", "synchronous", "asynchronous", "dense", "sparse",
    "offline", "online", "centralized", "distributed", "local", "cloud",
    "supervised", "unsupervised", "deterministic", "stochastic", "ideal", "real",
    "analysis", "hypothesis", "thesis", "basis", "matrix", "series", "species",
    "process", "stress", "access", "class", "loss", "bias", "focus", "status",
}


def canonicalize_concept(raw: str) -> str:
    """Normalize morphological variants and common technical aliases to one canonical key."""
    tok = raw.lower().strip("_-")
    if not tok:
        return ""
    if tok in _CONCEPT_ALIASES:
        return _CONCEPT_ALIASES[tok]
    if tok in _PROTECTED_TERMS:
        return tok
    # Lightweight deterministic stemming (avoid over-stemming short technical identifiers).
    if len(tok) > 6 and tok.endswith("ies"):
        stem = tok[:-3] + "y"
    elif len(tok) > 7 and tok.endswith("ing"):
        stem = tok[:-3]
    elif len(tok) > 6 and tok.endswith("ers"):
        stem = tok[:-3]
    elif len(tok) > 6 and tok.endswith("ed"):
        stem = tok[:-2]
    elif len(tok) > 5 and tok.endswith("es") and not tok.endswith(("sses", "xes", "ches", "shes")):
        stem = tok[:-1]
    elif len(tok) > 4 and tok.endswith("s") and not tok.endswith("ss"):
        stem = tok[:-1]
    else:
        stem = tok
    return _CONCEPT_ALIASES.get(stem, stem)


def _extract_doc_terms(text: str, *, max_terms: int = 12) -> list[str]:
    counts: Counter[str] = Counter()
    for raw in _TOKEN_RE.findall(text):
        lower = raw.lower().strip("_-")
        if len(lower) < 4 or lower in _STOPWORDS or lower.isdigit():
            continue
        canon = canonicalize_concept(lower)
        if len(canon) < 3 or canon in _STOPWORDS:
            continue
        counts[canon] += 1
    return [term for term, count in counts.most_common(max_terms * 2) if count >= 1][:max_terms]


def _extract_canonical_token_set(text: str) -> set[str]:
    out: set[str] = set()
    for raw in _TOKEN_RE.findall(text):
        lower = raw.lower().strip("_-")
        if len(lower) < 3 or lower in _STOPWORDS or lower.isdigit():
            continue
        out.add(lower)
        canon = canonicalize_concept(lower)
        if len(canon) >= 3:
            out.add(canon)
    return out


def _repo_label(bp: RepoBlueprint) -> str:
    return f"{bp.owner}/{bp.repo}"


def _has_tests(bp: RepoBlueprint) -> bool:
    for path in bp.files:
        low = path.lower()
        if (
            "/tests/" in low
            or low.startswith("tests/")
            or "/__tests__/" in low
            or "/test_" in low
            or low.startswith("test_")
            or ".test." in low
            or ".spec." in low
        ):
            return True
    return False


def _repo_token_pool(bp: RepoBlueprint) -> set[str]:
    pool: set[str] = set()

    def _add(raw_tok: str) -> None:
        low = raw_tok.lower().strip("_-")
        if len(low) >= 3:
            pool.add(low)
            canon = canonicalize_concept(low)
            if len(canon) >= 3:
                pool.add(canon)

    for lang in bp.languages.keys():
        _add(lang)
    for deps in bp.dependencies.values():
        for dep in deps:
            _add(dep)
            for part in re.split(r"[-_./]", dep):
                _add(part)
    for path in bp.files:
        for part in re.split(r"[/._-]", path):
            _add(part)
    for sym in bp.all_symbol_names():
        _add(sym)
        for part in re.split(r"([A-Z][a-z0-9]+|[_.\-])", sym):
            _add(part)
    # Recognize common bigram phrases encoded in file/symbol names (e.g. rate_limiter -> rate-limit).
    if ("rate" in pool and "limit" in pool) or ("rate" in pool and "rate-limit" in pool):
        pool.add("rate-limit")
    return pool


def _group_chunks_by_doc(chunks: Sequence[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ch in chunks:
        name = str(ch.get("filename") or ch.get("source_id") or "document").strip()
        grouped[name].append(ch)
    return dict(grouped)


def analyze_gaps(
    *,
    query: str,
    repo_blueprints: Sequence[RepoBlueprint] = (),
    chunks: Sequence[dict[str, Any]] = (),
    max_matrix_rows: int = 18,
    max_gaps: int = 10,
) -> GapReport:
    """Build a deterministic, citation-backed ``GapReport`` across papers and repositories."""
    docs = _group_chunks_by_doc(chunks)
    repo_labels = [_repo_label(bp) for bp in repo_blueprints]
    doc_labels = sorted(docs.keys())
    compared_sources = [*doc_labels, *repo_labels]

    if not compared_sources:
        return GapReport(
            compared_sources=[],
            summary="No repositories or document sources were provided for gap analysis.",
        )

    matrix: list[ConceptMatrixRow] = []
    gaps: list[GapItem] = []

    # --- 1. Extract per-paper terms & prerequisite cues (O(N)) ---
    doc_texts: dict[str, str] = {}
    doc_token_sets: dict[str, set[str]] = {}
    doc_term_counts: dict[str, Counter[str]] = {}
    doc_terms: dict[str, list[str]] = {}
    doc_citations: dict[str, list[str]] = {}
    doc_assumed_terms: dict[str, set[str]] = defaultdict(set)
    repo_pools = {_repo_label(bp): _repo_token_pool(bp) for bp in repo_blueprints}

    for label in doc_labels:
        doc_chunks = docs[label]
        combined = "\n".join(str(c.get("content") or "") for c in doc_chunks)
        doc_texts[label] = combined.lower()
        counts: Counter[str] = Counter()
        for raw in _TOKEN_RE.findall(combined):
            lower = raw.lower().strip("_-")
            if len(lower) < 4 or lower in _STOPWORDS or lower.isdigit():
                continue
            canon = canonicalize_concept(lower)
            if len(canon) >= 3 and canon not in _STOPWORDS:
                counts[canon] += 1
        doc_term_counts[label] = counts
        doc_token_sets[label] = _extract_canonical_token_set(combined)
        doc_terms[label] = [t for t, _ in counts.most_common(12)]
        doc_citations[label] = sorted(
            {str(c.get("citation") or label) for c in doc_chunks if c.get("citation") or label}
        )[:3]
        for line in combined.splitlines():
            if _PREREQ_CUE_RE.search(line):
                for tok in _extract_doc_terms(line, max_terms=4):
                    doc_assumed_terms[label].add(tok)

    # Global term frequency across papers for matrix alignment.
    if len(doc_labels) >= 1:
        term_presence: dict[str, dict[str, CoverageStatus]] = {}
        term_score: Counter[str] = Counter()
        for label in doc_labels:
            for term in doc_terms[label]:
                term_score[term] += 1

        # Prefer terms appearing in a subset of docs (highlights gaps) before universal terms.
        ranked_terms = sorted(
            term_score.keys(),
            key=lambda t: (
                0 if 0 < term_score[t] < len(doc_labels) else 1,
                -term_score[t],
                t,
            ),
        )[:10]

        for term in ranked_terms:
            status_map: dict[str, CoverageStatus] = {}
            for label in doc_labels:
                in_doc = term in doc_token_sets[label]
                if term in doc_assumed_terms[label] and doc_term_counts[label].get(term, 0) <= 2:
                    status_map[label] = "assumed"
                elif in_doc:
                    status_map[label] = "covered"
                else:
                    status_map[label] = "missing"
            for bp in repo_blueprints:
                rlabel = _repo_label(bp)
                status_map[rlabel] = "covered" if term in repo_pools[rlabel] else "missing"
            term_presence[term] = status_map
            matrix.append(ConceptMatrixRow(concept=term, kind="technical_concept", source_status=status_map))

        # Multi-paper coverage gaps.
        if len(doc_labels) >= 2:
            for term, status_map in term_presence.items():
                covered_in = [d for d in doc_labels if status_map.get(d) == "covered"]
                missing_in = [d for d in doc_labels if status_map.get(d) == "missing"]
                assumed_in = [d for d in doc_labels if status_map.get(d) == "assumed"]
                if assumed_in and covered_in:
                    gaps.append(
                        GapItem(
                            title=f"Prerequisite concept '{term}' assumed without full definition",
                            gap_type="prerequisite",
                            severity="medium",
                            missing_piece=f"'{term}' appears as an assumption in {', '.join(assumed_in)} "
                            f"but is covered more directly in {', '.join(covered_in)}.",
                            affected_sources=[*assumed_in, *covered_in],
                            evidence_refs=[ref for d in [*assumed_in, *covered_in] for ref in doc_citations[d][:1]],
                            bridge_action=f"Review '{term}' in {covered_in[0]} before reading {assumed_in[0]}.",
                            search_query=f"{term} {query[:60]} fundamentals",
                        )
                    )
                elif covered_in and missing_in:
                    gaps.append(
                        GapItem(
                            title=f"Topic coverage gap: '{term}'",
                            gap_type="coverage",
                            severity="medium" if len(covered_in) >= 2 else "low",
                            missing_piece=f"Discussed in {', '.join(covered_in)}, absent in {', '.join(missing_in)}.",
                            affected_sources=[*covered_in, *missing_in],
                            evidence_refs=[ref for d in covered_in for ref in doc_citations[d][:1]],
                            bridge_action=f"Compare how '{term}' applies to findings in {missing_in[0]}.",
                            search_query=f"{term} {' '.join(missing_in[0].split('.')[:1])} {query[:40]}".strip(),
                        )
                    )

            # Multi-paper contradiction / assumption checks.
            for term_a, term_b, description in _CONTRAST_PAIRS:
                docs_a = [d for d in doc_labels if re.search(rf"\b{term_a}\b", doc_texts[d])]
                docs_b = [d for d in doc_labels if re.search(rf"\b{term_b}\b", doc_texts[d])]
                if docs_a and docs_b and set(docs_a) != set(docs_b):
                    gaps.append(
                        GapItem(
                            title=f"Assumption contrast: {term_a} vs. {term_b}",
                            gap_type="contradiction",
                            severity="high",
                            missing_piece=f"{description}. '{term_a}' appears in {', '.join(docs_a)}, "
                            f"while '{term_b}' appears in {', '.join(docs_b)}.",
                            affected_sources=sorted(set(docs_a + docs_b)),
                            evidence_refs=[
                                ref for d in sorted(set(docs_a + docs_b))[:3] for ref in doc_citations[d][:1]
                            ],
                            bridge_action=f"Verify boundary conditions where '{term_a}' assumptions break into '{term_b}'.",
                            search_query=f"{term_a} vs {term_b} {query[:50]}",
                        )
                    )

        # Paper <-> Repo implementation gaps.
        if repo_blueprints and doc_labels:
            for term, status_map in term_presence.items():
                covered_docs = [d for d in doc_labels if status_map.get(d) == "covered"]
                missing_repos = [
                    _repo_label(bp) for bp in repo_blueprints if status_map.get(_repo_label(bp)) == "missing"
                ]
                if covered_docs and missing_repos:
                    gaps.append(
                        GapItem(
                            title=f"Paper -> Repo implementation gap: '{term}'",
                            gap_type="implementation",
                            severity="high",
                            missing_piece=f"Concept '{term}' appears in {', '.join(covered_docs)} "
                            f"but has no matching file, dependency, or symbol in {', '.join(missing_repos)}.",
                            affected_sources=[*covered_docs, *missing_repos],
                            evidence_refs=[ref for d in covered_docs for ref in doc_citations[d][:1]],
                            bridge_action=f"Assess whether '{term}' from {covered_docs[0]} should be implemented in {missing_repos[0]}.",
                            search_query=f"implement {term} {query[:50]}",
                        )
                    )

    # --- 2. Multi-repo comparison (0 LLM tokens, up to 3 repos) ---
    if len(repo_blueprints) >= 2:
        test_status: dict[str, CoverageStatus] = {
            _repo_label(bp): ("covered" if _has_tests(bp) else "missing") for bp in repo_blueprints
        }
        matrix.append(ConceptMatrixRow(concept="automated_tests", kind="testing", source_status=test_status))
        tested = [lbl for lbl, st in test_status.items() if st == "covered"]
        untested = [lbl for lbl, st in test_status.items() if st == "missing"]
        if tested and untested:
            gaps.append(
                GapItem(
                    title="Testing coverage gap across repositories",
                    gap_type="coverage",
                    severity="high",
                    missing_piece=f"Automated test files detected in {', '.join(tested)}, "
                    f"none found in {', '.join(untested)}.",
                    affected_sources=[*tested, *untested],
                    evidence_refs=[f"{lbl} (file tree)" for lbl in [*tested, *untested]],
                    bridge_action=f"Mirror the test structure from {tested[0]} into {untested[0]}.",
                    search_query=f"testing strategy {query[:60]}",
                )
            )

        # Shared vs. diverging languages (prerequisite gap for engineers switching repos).
        all_langs = sorted({lang for bp in repo_blueprints for lang in bp.languages.keys()})
        for lang in all_langs[:4]:
            lang_status: dict[str, CoverageStatus] = {
                _repo_label(bp): ("covered" if lang in bp.languages else "missing") for bp in repo_blueprints
            }
            if len(set(lang_status.values())) > 1:
                matrix.append(ConceptMatrixRow(concept=f"lang:{lang}", kind="pattern", source_status=lang_status))
                has_l = [lbl for lbl, st in lang_status.items() if st == "covered"]
                lacks_l = [lbl for lbl, st in lang_status.items() if st == "missing"]
                gaps.append(
                    GapItem(
                        title=f"Stack prerequisite: '{lang}' only in {', '.join(has_l)}",
                        gap_type="prerequisite",
                        severity="low",
                        missing_piece=f"'{lang}' code exists in {', '.join(has_l)} but not in {', '.join(lacks_l)}.",
                        affected_sources=[*has_l, *lacks_l],
                        evidence_refs=[f"{lbl} (languages)" for lbl in has_l],
                        bridge_action=f"Ensure familiarity with {lang} before porting modules from {has_l[0]}.",
                        search_query=f"{lang} migration patterns {query[:40]}",
                    )
                )

        # Compare notable dependencies across manifests.
        dep_sets = {
            _repo_label(bp): {d.lower() for deps in bp.dependencies.values() for d in deps}
            for bp in repo_blueprints
        }
        dep_counts: Counter[str] = Counter()
        for dset in dep_sets.values():
            for dep in dset:
                dep_counts[dep] += 1
        diverging_deps = sorted(
            [dep for dep, cnt in dep_counts.items() if 0 < cnt < len(repo_blueprints)],
            key=lambda d: (-dep_counts[d], d),
        )[:6]
        for dep in diverging_deps:
            d_status: dict[str, CoverageStatus] = {
                lbl: ("covered" if dep in dep_sets[lbl] else "missing") for lbl in repo_labels
            }
            matrix.append(ConceptMatrixRow(concept=f"dep:{dep}", kind="dependency", source_status=d_status))
            if len([st for st in d_status.values() if st == "covered"]) >= 1:
                has_d = [lbl for lbl, st in d_status.items() if st == "covered"]
                lacks_d = [lbl for lbl, st in d_status.items() if st == "missing"]
                gaps.append(
                    GapItem(
                        title=f"Dependency difference: '{dep}'",
                        gap_type="implementation",
                        severity="low",
                        missing_piece=f"'{dep}' declared in {', '.join(has_d)}, missing from {', '.join(lacks_d)}.",
                        affected_sources=[*has_d, *lacks_d],
                        evidence_refs=[f"{lbl} (manifest)" for lbl in has_d],
                        bridge_action=f"Check whether {lacks_d[0]} replaces '{dep}' or lacks that capability.",
                        search_query=f"{dep} architecture pattern",
                    )
                )

    # Sort gaps by severity (high -> medium -> low), then type.
    # Select diversity-first (at least one top gap per present gap_type) so a burst of
    # implementation gaps never crowds out contradiction, prerequisite, or coverage gaps.
    sev_rank = {"high": 0, "medium": 1, "low": 2}
    type_rank = {"contradiction": 0, "implementation": 1, "prerequisite": 2, "coverage": 3}
    gaps.sort(key=lambda g: (sev_rank[g.severity], type_rank[g.gap_type], g.title))
    selected_gaps: list[GapItem] = []
    seen_types: set[str] = set()
    deferred: list[GapItem] = []
    for gap in gaps:
        if gap.gap_type not in seen_types and len(selected_gaps) < max_gaps:
            selected_gaps.append(gap)
            seen_types.add(gap.gap_type)
        else:
            deferred.append(gap)
    selected_gaps.extend(deferred[: max(0, max_gaps - len(selected_gaps))])
    selected_gaps.sort(key=lambda g: (sev_rank[g.severity], type_rank[g.gap_type], g.title))
    selected_matrix = matrix[:max_matrix_rows]

    # --- 3. Build ordered Bridge Path / Reading Order ---
    bridge_path: list[BridgeStep] = []
    step_num = 1
    if doc_labels:
        # Papers with the broadest concept coverage go first as foundation.
        sorted_docs = sorted(
            doc_labels,
            key=lambda d: (-sum(1 for row in selected_matrix if row.source_status.get(d) == "covered"), d),
        )
        for idx, d in enumerate(sorted_docs):
            bridge_path.append(
                BridgeStep(
                    order=step_num,
                    title="Foundation reading" if idx == 0 else "Follow-up & contrast reading",
                    source_or_topic=d,
                    rationale=(
                        "Covers the broadest set of core terms across your uploaded sources."
                        if idx == 0
                        else "Read next to catch additional concepts, assumptions, or contrasting methods."
                    ),
                )
            )
            step_num += 1

    if selected_gaps:
        top_gap = selected_gaps[0]
        bridge_path.append(
            BridgeStep(
                order=step_num,
                title=f"Close top {top_gap.gap_type} gap",
                source_or_topic=top_gap.title,
                rationale=top_gap.bridge_action or top_gap.missing_piece,
            )
        )
        step_num += 1

    for bp in repo_blueprints:
        rlabel = _repo_label(bp)
        bridge_path.append(
            BridgeStep(
                order=step_num,
                title="Inspect codebase target",
                source_or_topic=rlabel,
                rationale=f"Audit {bp.profiled_files}/{bp.total_files} profiled modules against the concepts above.",
            )
        )
        step_num += 1

    summary = (
        f"Compared {len(compared_sources)} source(s) ({len(doc_labels)} document(s), {len(repo_blueprints)} repo(s)); "
        f"aligned {len(selected_matrix)} concept row(s) and flagged {len(selected_gaps)} evidence-backed gap(s)."
    )

    return GapReport(
        compared_sources=compared_sources,
        concept_matrix=selected_matrix,
        gaps=selected_gaps,
        bridge_path=bridge_path,
        summary=summary,
    )


def format_gap_report_markdown(report: GapReport) -> str:
    """Render a compact Markdown representation of ``GapReport`` for prompts and 0-Token Workbench."""
    if not report.compared_sources:
        return ""
    lines = ["## Gap Analysis & Bridge Path", "", report.summary, ""]

    if report.concept_matrix:
        headers = ["Concept", *report.compared_sources]
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for row in report.concept_matrix[:12]:
            cells = [f"`{row.concept}`", *(row.source_status.get(s, "missing") for s in report.compared_sources)]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")

    if report.gaps:
        lines.append("### Detected Gaps")
        for idx, g in enumerate(report.gaps, start=1):
            refs = ", ".join(f"`{r}`" for r in g.evidence_refs[:3])
            origin_tag = " · llm_verified" if g.origin == "llm_verified" else ""
            lines.append(
                f"{idx}. **[{g.gap_type.upper()} · {g.severity}{origin_tag}] {g.title}** — {g.missing_piece}"
                + (f" _(refs: {refs})_" if refs else "")
            )
            if g.bridge_action:
                lines.append(f"   - *Bridge action:* {g.bridge_action}")
            for link in g.bridge_links:
                lines.append(f"   - *Bridge resource:* [{link.title}]({link.url})")
        lines.append("")

    if report.bridge_path:
        lines.append("### Recommended Bridge Path / Reading Order")
        for step in report.bridge_path:
            lines.append(f"{step.order}. **{step.title} — `{step.source_or_topic}`:** {step.rationale}")

    return "\n".join(lines).strip()
