"""Typed application configuration backed by environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Centralized backend configuration loaded from environment or .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(API_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "PATHFINDER API"
    app_version: str = "2.0.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    data_dir: Path = Field(default=API_ROOT / "data")
    sqlite_path: Path = Field(default=API_ROOT / "data" / "pathfinder.db")
    checkpoint_sqlite_path: Path = Field(default=API_ROOT / "data" / "checkpoints.db")
    chroma_dir: Path = Field(default=API_ROOT / "data" / "chroma")

    max_upload_bytes: int = 20 * 1024 * 1024
    allow_insecure_http_urls: bool = False

    # Tiered LLM Gateway controls
    llm_timeout_seconds: float = 45.0
    llm_max_retries: int = 1
    enable_ollama_fallback: bool = True

    # Server-side provider configuration (never exposed in API responses)
    google_api_key: str = ""
    google_model: str = "gemini-2.5-flash"
    google_reasoning_model: str = "gemini-2.5-pro"

    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    groq_reasoning_model: str = "llama-3.3-70b-versatile"

    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    openrouter_reasoning_model: str = "meta-llama/llama-3.3-70b-instruct:free"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "phi4-mini"
    ollama_reasoning_model: str = "phi4-mini"
    ollama_embed_model: str = "all-minilm"

    tinyfish_api_key: str = ""
    tinyfish_fetch_url: str = "https://api.fetch.tinyfish.ai"
    tinyfish_search_url: str = "https://api.tinyfish.ai/v1/search"

    def ensure_data_dirs(self) -> None:
        """Create local persistence directories if they do not exist yet."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.checkpoint_sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.chroma_dir.mkdir(parents=True, exist_ok=True)

    def provider_readiness(self) -> dict[str, bool]:
        """Return non-sensitive boolean availability for external providers."""
        return {
            "gemini": bool(self.google_api_key.strip()),
            "groq": bool(self.groq_api_key.strip()),
            "openrouter": bool(self.openrouter_api_key.strip()),
            "ollama": self.enable_ollama_fallback and bool(self.ollama_base_url.strip()),
            "tinyfish": bool(self.tinyfish_api_key.strip()),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    settings = Settings()
    settings.ensure_data_dirs()
    return settings
