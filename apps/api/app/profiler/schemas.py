"""Frozen Pydantic v2 contracts for deterministic repository profiling and blast-radius analysis."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SymbolKind = Literal["class", "function", "async_function", "method", "interface", "type"]


class FileEntry(BaseModel):
    """Lightweight tree node captured from GitHub's recursive git tree API."""

    model_config = ConfigDict(frozen=True)

    path: str
    sha: str = ""
    size_bytes: int = 0
    language: str = "other"


class SymbolInfo(BaseModel):
    """Top-level or nested code symbol extracted deterministically via AST/scanner."""

    model_config = ConfigDict(frozen=True)

    name: str
    kind: SymbolKind
    line_start: int
    line_end: int | None = None


class FileProfile(BaseModel):
    """Per-file static analysis summary: symbols, raw imports, and resolved internal edges."""

    model_config = ConfigDict(frozen=True)

    path: str
    sha: str = ""
    language: str
    line_count: int = 0
    symbols: list[SymbolInfo] = Field(default_factory=list)
    raw_imports: list[str] = Field(default_factory=list)
    internal_imports: list[str] = Field(default_factory=list)


class BlastRadiusReport(BaseModel):
    """Deterministic BFS impact analysis over the inverted import graph."""

    model_config = ConfigDict(frozen=True)

    seed_files: list[str] = Field(default_factory=list)
    direct_dependents: list[str] = Field(default_factory=list)
    transitive_dependents: list[str] = Field(default_factory=list)
    depths: dict[str, int] = Field(default_factory=dict)


class RepoBlueprint(BaseModel):
    """Complete deterministic repository blueprint produced at 0 LLM tokens.

    Preserves ``commit_sha``, ``tree_sha``, and per-file Git blob SHAs (``file_shas``)
    so Milestone 4/5 Knowledge Cache delta-diffing can detect stale citations without
    re-fetching unchanged files.
    """

    model_config = ConfigDict(frozen=True)

    repo_url: str
    owner: str
    repo: str
    default_branch: str
    commit_sha: str
    tree_sha: str
    is_private: bool = False
    tree_truncated: bool = False
    profiler_backend: str = "python-ast"
    cache_hit: bool = False

    total_files: int = 0
    profiled_files: int = 0
    languages: dict[str, int] = Field(default_factory=dict)
    manifests: list[str] = Field(default_factory=list)
    dependencies: dict[str, list[str]] = Field(default_factory=dict)

    files: list[str] = Field(default_factory=list)
    file_shas: dict[str, str] = Field(default_factory=dict)
    file_profiles: dict[str, FileProfile] = Field(default_factory=dict)

    # Directed graph: import_graph[A] = [B, C] means file A imports files B and C.
    import_graph: dict[str, list[str]] = Field(default_factory=dict)
    # Inverted graph: reverse_import_graph[B] = [A] means file A depends on B.
    reverse_import_graph: dict[str, list[str]] = Field(default_factory=dict)

    def all_symbol_names(self) -> set[str]:
        """Return the set of every deterministically extracted symbol name in the repo."""
        names: set[str] = set()
        for profile in self.file_profiles.values():
            for sym in profile.symbols:
                names.add(sym.name)
        return names

    def blast_radius(self, seed_files: list[str], *, max_depth: int = 3) -> BlastRadiusReport:
        """Compute direct and transitive dependents using BFS on ``reverse_import_graph``."""
        from app.profiler.protocol import compute_blast_radius

        valid_seeds = [p for p in seed_files if p in self.file_shas or p in self.reverse_import_graph]
        return compute_blast_radius(self.reverse_import_graph, valid_seeds, max_depth=max_depth)

    def to_compact_summary(self, *, max_files: int = 60, max_symbols_per_file: int = 8) -> str:
        """Render a concise deterministic blueprint summary suitable for LLM grounding prompts."""
        lines = [
            f"Repository: {self.repo_url} (branch: `{self.default_branch}`, commit: `{self.commit_sha[:10]}`)",
            f"Visibility: {'private (cache bypassed)' if self.is_private else 'public'} | "
            f"Files: {self.total_files} total, {self.profiled_files} profiled | "
            f"Profiler: `{self.profiler_backend}`",
        ]
        if self.languages:
            top_langs = ", ".join(
                f"{lang} ({count})"
                for lang, count in sorted(self.languages.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
            )
            lines.append(f"Languages: {top_langs}")
        if self.manifests:
            lines.append(f"Manifests: {', '.join(f'`{m}`' for m in self.manifests[:10])}")
        if self.dependencies:
            for manifest, deps in list(self.dependencies.items())[:5]:
                if deps:
                    sample = ", ".join(deps[:18])
                    more = f" (+{len(deps) - 18} more)" if len(deps) > 18 else ""
                    lines.append(f"Dependencies ({manifest}): {sample}{more}")

        if self.file_profiles:
            lines.append("Profiled Modules & Symbols:")
            for path in sorted(self.file_profiles.keys())[:max_files]:
                prof = self.file_profiles[path]
                sym_names = [s.name for s in prof.symbols[:max_symbols_per_file]]
                sym_str = f" — symbols: {', '.join(sym_names)}" if sym_names else ""
                dep_str = f" — imports: {', '.join(prof.internal_imports[:6])}" if prof.internal_imports else ""
                lines.append(f"- `{path}` ({prof.language}, {prof.line_count} lines){sym_str}{dep_str}")
        elif self.files:
            lines.append("Repository Files (sample):")
            for path in self.files[:max_files]:
                lines.append(f"- `{path}`")

        return "\n".join(lines)
