"""Deterministic repository profiling package behind the RepoProfiler Protocol."""

from app.profiler.github_client import GitHubClient, GitHubClientError
from app.profiler.protocol import RepoProfiler, compute_blast_radius, compute_tree_sha
from app.profiler.python_profiler import PythonStaticProfiler, detect_language, is_manifest_path
from app.profiler.rust_profiler import RustHybridProfiler, get_default_profiler
from app.profiler.schemas import (
    BlastRadiusReport,
    FileEntry,
    FileProfile,
    RepoBlueprint,
    SymbolInfo,
)

__all__ = [
    "BlastRadiusReport",
    "FileEntry",
    "FileProfile",
    "GitHubClient",
    "GitHubClientError",
    "PythonStaticProfiler",
    "RepoBlueprint",
    "RepoProfiler",
    "RustHybridProfiler",
    "SymbolInfo",
    "compute_blast_radius",
    "compute_tree_sha",
    "detect_language",
    "get_default_profiler",
    "is_manifest_path",
]
