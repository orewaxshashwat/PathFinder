"""Optional native Rust PyO3 extension loader with graceful pure-Python fallback."""

from functools import lru_cache
from typing import Any


@lru_cache(maxsize=1)
def load_rust_core() -> Any | None:
    """Import ``pathfinder_core`` if compiled and installed; otherwise return ``None``."""
    try:
        import pathfinder_core  # type: ignore[import-not-found]

        return pathfinder_core
    except ImportError:
        return None


def is_rust_available() -> bool:
    return load_rust_core() is not None


def rust_backend_name() -> str | None:
    core = load_rust_core()
    if core is None:
        return None
    return str(core.backend_info())
