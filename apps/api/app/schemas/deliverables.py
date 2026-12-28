"""Strict Pydantic v2 anti-bluff deliverable, Gap Report, Grounding, and Knowledge Cache contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

GapType = Literal["coverage", "prerequisite", "contradiction", "implementation"]
Severity = Literal["high", "medium", "low"]
CoverageStatus = Literal["covered", "assumed", "missing"]
ConceptKind = Literal["technical_concept", "dependency", "module", "testing", "pattern"]
CacheDecisionStatus = Literal[
    "HIT_EXACT",
    "HIT_REFINE",
    "MISS",
    "BYPASSED_PRIVATE",
    "BYPASSED_FORCE_REFRESH",
]


class BridgeLink(BaseModel):
    """Verified TinySearch resource suggested to bridge a specific detected gap."""

    model_config = ConfigDict(frozen=True)

    title: str
    url: str
    snippet: str = ""
    gap_title: str = ""


class ConceptMatrixRow(BaseModel):
    """Single row of the O(N) Concept Coverage Matrix aligned across sources."""

    model_config = ConfigDict(frozen=True)

    concept: str
    kind: ConceptKind = "technical_concept"
    source_status: dict[str, CoverageStatus] = Field(default_factory=dict)


class GapItem(BaseModel):
    """Evidence-backed coverage, prerequisite, contradiction, or implementation gap."""

    model_config = ConfigDict(frozen=True)

    title: str
    gap_type: GapType
    severity: Severity = "medium"
    missing_piece: str
    affected_sources: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    bridge_action: str = ""
    search_query: str = ""
    bridge_links: list[BridgeLink] = Field(default_factory=list)
    origin: Literal["deterministic", "llm_verified"] = "deterministic"


class BridgeStep(BaseModel):
    """Ordered reading/learning step helping a researcher or engineer bridge gaps cleanly."""

    model_config = ConfigDict(frozen=True)

    order: int = Field(ge=1)
    title: str
    source_or_topic: str
    rationale: str


class GapReport(BaseModel):
    """Unified gap analysis across multiple papers, up to 3 repos, and Paper <-> Repo pairs."""

    model_config = ConfigDict(frozen=True)

    compared_sources: list[str] = Field(default_factory=list)
    concept_matrix: list[ConceptMatrixRow] = Field(default_factory=list)
    gaps: list[GapItem] = Field(default_factory=list)
    bridge_path: list[BridgeStep] = Field(default_factory=list)
    summary: str = ""


class TargetChange(BaseModel):
    """Concrete file/symbol change entry inside an anti-bluff SoftwarePlan."""

    model_config = ConfigDict(frozen=True)

    file_path: str
    symbols: list[str] = Field(default_factory=list)
    change_summary: str
    risk: str = ""


class SoftwarePlan(BaseModel):
    """Structured engineering implementation plan verified against RepoBlueprint ground truth."""

    model_config = ConfigDict(frozen=True)

    summary: str
    target_changes: list[TargetChange] = Field(default_factory=list)
    diff_blueprint: list[str] = Field(default_factory=list)
    test_specs: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    blast_radius_files: list[str] = Field(default_factory=list)


class PaperComparisonRow(BaseModel):
    """Structured cross-paper comparison row for contradictions and assumptions."""

    model_config = ConfigDict(frozen=True)

    source: str
    method_or_focus: str = ""
    key_assumptions: str = ""
    strengths_or_metrics: str = ""
    limitations: str = ""


class LiteratureReport(BaseModel):
    """Structured research synthesis citing verified documents and TinySearch URLs."""

    model_config = ConfigDict(frozen=True)

    executive_summary: str
    key_findings: list[str] = Field(default_factory=list)
    comparison_table: list[PaperComparisonRow] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    cited_urls: list[str] = Field(default_factory=list)


class GroundingReport(BaseModel):
    """Deterministic post-generation audit verifying paths, symbols, documents, and URLs."""

    model_config = ConfigDict(frozen=True)

    grounding_score: float = Field(ge=0.0, le=1.0)
    total_claims: int = 0
    verified_claims: int = 0
    verified_paths: list[str] = Field(default_factory=list)
    unverified_paths: list[str] = Field(default_factory=list)
    verified_symbols: list[str] = Field(default_factory=list)
    unverified_symbols: list[str] = Field(default_factory=list)
    verified_urls: list[str] = Field(default_factory=list)
    unverified_urls: list[str] = Field(default_factory=list)
    verified_docs: list[str] = Field(default_factory=list)
    unverified_docs: list[str] = Field(default_factory=list)
    passed_cache_gate: bool = False
    notes: list[str] = Field(default_factory=list)


class RepoDelta(BaseModel):
    """Blob-SHA diff between a cached RepoBlueprint and the live repository commit."""

    model_config = ConfigDict(frozen=True)

    repo_url: str
    old_commit_sha: str = ""
    new_commit_sha: str = ""
    added_files: list[str] = Field(default_factory=list)
    modified_files: list[str] = Field(default_factory=list)
    removed_files: list[str] = Field(default_factory=list)
    has_changes: bool = False

    def compact_summary(self) -> str:
        if not self.has_changes:
            return f"{self.repo_url}: no file changes detected."
        parts = [f"{self.repo_url} ({self.old_commit_sha[:8]} -> {self.new_commit_sha[:8]}):"]
        if self.added_files:
            parts.append(f"added={self.added_files[:10]}")
        if self.modified_files:
            parts.append(f"modified={self.modified_files[:10]}")
        if self.removed_files:
            parts.append(f"removed={self.removed_files[:10]}")
        return " ".join(parts)


class KnowledgeCacheDecision(BaseModel):
    """Decision returned by the KnowledgeMatcher Protocol before synthesis runs."""

    model_config = ConfigDict(frozen=True)

    status: CacheDecisionStatus
    cache_key: str | None = None
    similarity_score: float = 0.0
    matched_query: str | None = None
    repo_deltas: list[RepoDelta] = Field(default_factory=list)
    reason: str = ""
