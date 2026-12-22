"""Typed schemas and exception hierarchy for the layered LLM gateway."""

from dataclasses import dataclass, field
from typing import Any, Literal

TaskProfile = Literal["fast", "reasoning"]
ProviderTier = Literal["byok", "gemini", "groq", "openrouter", "ollama"]
ProviderKind = Literal["gemini", "openai_compat"]


@dataclass(slots=True)
class ProviderCandidate:
    """One concrete provider tier + model target evaluated during routing."""

    tier: ProviderTier
    kind: ProviderKind
    model: str
    api_key: str | None = field(default=None, repr=False)
    base_url: str | None = None
    timeout_seconds: float = 45.0


@dataclass(slots=True)
class LLMRequest:
    """Normalized request handed to the multi-provider LLM router."""

    prompt: str
    system_prompt: str = ""
    profile: TaskProfile = "fast"
    temperature: float = 0.2
    max_output_tokens: int = 2048
    json_mode: bool = False


@dataclass(slots=True)
class ProviderRawResult:
    """Raw normalized completion returned by an underlying provider transport."""

    text: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(slots=True)
class ProviderAttempt:
    """Audit record of a single provider attempt (never contains secret values)."""

    tier: ProviderTier
    model: str
    success: bool
    status_code: int | None = None
    error_type: str | None = None
    error_detail: str | None = None
    latency_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "model": self.model,
            "success": self.success,
            "status_code": self.status_code,
            "error_type": self.error_type,
            "error_detail": self.error_detail,
            "latency_ms": self.latency_ms,
        }


@dataclass(slots=True)
class LLMResponse:
    """Successful completion with routing provenance and token accounting."""

    text: str
    provider: ProviderTier
    model: str
    fallback_used: bool
    attempts: list[ProviderAttempt]
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


class ProviderCallError(Exception):
    """Normalized error raised by a provider backend."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retryable: bool = False,
        error_type: str = "ProviderError",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable
        self.error_type = error_type


class AllProvidersExhaustedError(Exception):
    """Raised when every configured LLM tier fails, allowing 0-token degradation."""

    def __init__(self, attempts: list[ProviderAttempt]) -> None:
        self.attempts = attempts
        summary = ", ".join(
            f"{a.tier}:{a.model}({a.error_type or a.status_code or 'failed'})" for a in attempts
        )
        super().__init__(f"All LLM providers exhausted [{summary or 'none configured'}].")
