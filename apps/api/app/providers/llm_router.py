"""Layered LLM gateway: BYOK -> Gemini -> Groq -> OpenRouter -> Ollama -> 0-Token fallback."""

import asyncio
from collections.abc import Awaitable, Callable
import random
import time
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors, types as genai_types
import httpx
import openai

from app.core.config import Settings
from app.core.context import RequestSecrets, get_request_secrets
from app.providers.schemas import (
    AllProvidersExhaustedError,
    LLMRequest,
    LLMResponse,
    ProviderAttempt,
    ProviderCallError,
    ProviderCandidate,
    ProviderRawResult,
    TaskProfile,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
NON_RETRYABLE_STATUS_CODES = {400, 401, 403, 404, 422}

FallbackHook = Callable[[dict[str, object]], Awaitable[None] | None]


class ProviderBackend(Protocol):
    """Transport protocol so tests can inject fake provider behavior without network I/O."""

    async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult: ...


def _scrub_secret(text: str, secret: str | None) -> str:
    cleaned = text.strip()
    if secret and secret in cleaned:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned[:240]


def infer_byok_provider(api_key: str, provider_hint: str | None = None) -> str:
    """Resolve user-supplied BYOK provider from explicit header hint or safe key prefix."""
    hint = (provider_hint or "").strip().lower()
    if hint in {"gemini", "google", "groq", "openrouter", "openai", "ollama"}:
        return "gemini" if hint == "google" else hint
    if api_key.startswith("AIza"):
        return "gemini"
    if api_key.startswith("gsk_"):
        return "groq"
    if api_key.startswith("sk-or-"):
        return "openrouter"
    if api_key.startswith("sk-"):
        return "openai"
    return "gemini"


class DefaultProviderBackend:
    """Production async transport using official google-genai and openai AsyncOpenAI clients."""

    async def generate(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
        if candidate.kind == "gemini":
            return await self._call_gemini(candidate, request)
        return await self._call_openai_compat(candidate, request)

    async def _call_gemini(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
        if not candidate.api_key:
            raise ProviderCallError("Missing Gemini API key.", status_code=401, retryable=False, error_type="MissingKey")

        client = genai.Client(api_key=candidate.api_key)
        config_kwargs: dict[str, object] = {
            "temperature": request.temperature,
            "max_output_tokens": request.max_output_tokens,
        }
        if request.system_prompt.strip():
            config_kwargs["system_instruction"] = request.system_prompt.strip()
        if request.json_mode:
            config_kwargs["response_mime_type"] = "application/json"

        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=candidate.model,
                    contents=request.prompt,
                    config=genai_types.GenerateContentConfig(**config_kwargs),
                ),
                timeout=candidate.timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise ProviderCallError(
                "Gemini request timed out.",
                status_code=504,
                retryable=True,
                error_type="TimeoutError",
            ) from exc
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            retryable = code in RETRYABLE_STATUS_CODES
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=code,
                retryable=retryable,
                error_type=f"GeminiAPIError({code})",
            ) from exc
        except Exception as exc:
            raise ProviderCallError(
                _scrub_secret(f"{type(exc).__name__}: {exc}", candidate.api_key),
                retryable=True,
                error_type=type(exc).__name__,
            ) from exc

        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise ProviderCallError("Gemini returned an empty response.", retryable=True, error_type="EmptyResponse")

        usage = getattr(response, "usage_metadata", None)
        input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        return ProviderRawResult(text=text, input_tokens=input_tokens, output_tokens=output_tokens)

    async def _preflight_ollama(self, base_url: str) -> None:
        """Fail fast (<1.5s) when local Ollama daemon is not running."""
        root_url = base_url.rstrip("/")
        if root_url.endswith("/v1"):
            root_url = root_url[:-3]
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(1.5, connect=1.0)) as http:
                resp = await http.get(f"{root_url}/api/tags")
                if resp.status_code >= 500:
                    raise ProviderCallError(
                        "Local Ollama server returned server error.",
                        status_code=resp.status_code,
                        retryable=False,
                        error_type="OllamaUnavailable",
                    )
        except httpx.RequestError as exc:
            raise ProviderCallError(
                "Local Ollama server is not reachable.",
                retryable=False,
                error_type=type(exc).__name__,
            ) from exc

    async def _call_openai_compat(self, candidate: ProviderCandidate, request: LLMRequest) -> ProviderRawResult:
        if candidate.tier == "ollama" and candidate.base_url:
            await self._preflight_ollama(candidate.base_url)

        api_key = candidate.api_key or "ollama"
        client = openai.AsyncOpenAI(
            api_key=api_key,
            base_url=candidate.base_url,
            timeout=candidate.timeout_seconds,
            max_retries=0,  # Router owns retries and fallback telemetry.
        )

        messages: list[dict[str, str]] = []
        if request.system_prompt.strip():
            messages.append({"role": "system", "content": request.system_prompt.strip()})
        messages.append({"role": "user", "content": request.prompt})

        extra_kwargs: dict[str, object] = {}
        if request.json_mode and candidate.tier != "ollama":
            extra_kwargs["response_format"] = {"type": "json_object"}

        try:
            completion = await client.chat.completions.create(
                model=candidate.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=request.temperature,
                max_tokens=request.max_output_tokens,
                **extra_kwargs,
            )
        except openai.AuthenticationError as exc:
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=401,
                retryable=False,
                error_type="AuthenticationError",
            ) from exc
        except openai.PermissionDeniedError as exc:
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=403,
                retryable=False,
                error_type="PermissionDeniedError",
            ) from exc
        except openai.NotFoundError as exc:
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=404,
                retryable=False,
                error_type="ModelNotFoundError",
            ) from exc
        except openai.BadRequestError as exc:
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=400,
                retryable=False,
                error_type="BadRequestError",
            ) from exc
        except openai.RateLimitError as exc:
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=429,
                retryable=True,
                error_type="RateLimitError",
            ) from exc
        except (openai.APITimeoutError, openai.APIConnectionError) as exc:
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=503,
                retryable=candidate.tier != "ollama",
                error_type=type(exc).__name__,
            ) from exc
        except openai.APIStatusError as exc:
            code = getattr(exc, "status_code", None)
            retryable = code in RETRYABLE_STATUS_CODES and code not in NON_RETRYABLE_STATUS_CODES
            raise ProviderCallError(
                _scrub_secret(str(exc), candidate.api_key),
                status_code=code,
                retryable=retryable,
                error_type=f"APIStatusError({code})",
            ) from exc
        finally:
            await client.close()

        choices = getattr(completion, "choices", None) or []
        content = choices[0].message.content if choices and choices[0].message else ""
        text = (content or "").strip()
        if not text:
            raise ProviderCallError(
                f"{candidate.tier} returned an empty response.",
                retryable=True,
                error_type="EmptyResponse",
            )

        usage = getattr(completion, "usage", None)
        return ProviderRawResult(
            text=text,
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )


class LLMRouter:
    """Routes LLM calls across BYOK -> Gemini -> Groq -> OpenRouter -> Ollama with smart failover."""

    def __init__(
        self,
        settings: Settings,
        *,
        backend: ProviderBackend | None = None,
        retry_base_delay_seconds: float = 0.25,
    ) -> None:
        self.settings = settings
        self.backend: ProviderBackend = backend or DefaultProviderBackend()
        self.retry_base_delay_seconds = retry_base_delay_seconds

    def build_candidate_chain(
        self,
        *,
        profile: TaskProfile,
        secrets: RequestSecrets | None = None,
    ) -> list[ProviderCandidate]:
        """Construct ordered failover candidates for the current request and task profile."""
        active_secrets = secrets if secrets is not None else get_request_secrets()
        candidates: list[ProviderCandidate] = []
        timeout = self.settings.llm_timeout_seconds

        # Tier 1: Ephemeral User BYOK (never persisted)
        if active_secrets.has_byok and active_secrets.llm_api_key:
            byok_key = active_secrets.llm_api_key
            provider_name = infer_byok_provider(byok_key, active_secrets.llm_provider)
            if provider_name == "gemini":
                model = self.settings.google_reasoning_model if profile == "reasoning" else self.settings.google_model
                candidates.append(
                    ProviderCandidate(tier="byok", kind="gemini", model=model, api_key=byok_key, timeout_seconds=timeout)
                )
            elif provider_name == "groq":
                model = self.settings.groq_reasoning_model if profile == "reasoning" else self.settings.groq_model
                candidates.append(
                    ProviderCandidate(
                        tier="byok",
                        kind="openai_compat",
                        model=model,
                        api_key=byok_key,
                        base_url=GROQ_BASE_URL,
                        timeout_seconds=timeout,
                    )
                )
            elif provider_name == "openrouter":
                model = (
                    self.settings.openrouter_reasoning_model if profile == "reasoning" else self.settings.openrouter_model
                )
                candidates.append(
                    ProviderCandidate(
                        tier="byok",
                        kind="openai_compat",
                        model=model,
                        api_key=byok_key,
                        base_url=OPENROUTER_BASE_URL,
                        timeout_seconds=timeout,
                    )
                )
            else:
                candidates.append(
                    ProviderCandidate(
                        tier="byok",
                        kind="openai_compat",
                        model="gpt-4o-mini" if profile == "fast" else "gpt-4o",
                        api_key=byok_key,
                        base_url=None,
                        timeout_seconds=timeout,
                    )
                )

        # Tier 2A: Server Gemini
        if self.settings.google_api_key.strip():
            gemini_model = (
                self.settings.google_reasoning_model if profile == "reasoning" else self.settings.google_model
            )
            candidates.append(
                ProviderCandidate(
                    tier="gemini",
                    kind="gemini",
                    model=gemini_model,
                    api_key=self.settings.google_api_key.strip(),
                    timeout_seconds=timeout,
                )
            )

        # Tier 2B: Server Groq
        if self.settings.groq_api_key.strip():
            groq_model = self.settings.groq_reasoning_model if profile == "reasoning" else self.settings.groq_model
            candidates.append(
                ProviderCandidate(
                    tier="groq",
                    kind="openai_compat",
                    model=groq_model,
                    api_key=self.settings.groq_api_key.strip(),
                    base_url=GROQ_BASE_URL,
                    timeout_seconds=timeout,
                )
            )

        # Tier 2C: Server OpenRouter
        if self.settings.openrouter_api_key.strip():
            or_model = (
                self.settings.openrouter_reasoning_model if profile == "reasoning" else self.settings.openrouter_model
            )
            candidates.append(
                ProviderCandidate(
                    tier="openrouter",
                    kind="openai_compat",
                    model=or_model,
                    api_key=self.settings.openrouter_api_key.strip(),
                    base_url=OPENROUTER_BASE_URL,
                    timeout_seconds=timeout,
                )
            )

        # Tier 3: Local Ollama
        if self.settings.enable_ollama_fallback and self.settings.ollama_base_url.strip():
            ollama_model = (
                self.settings.ollama_reasoning_model if profile == "reasoning" else self.settings.ollama_model
            )
            ollama_url = f"{self.settings.ollama_base_url.rstrip('/')}/v1"
            candidates.append(
                ProviderCandidate(
                    tier="ollama",
                    kind="openai_compat",
                    model=ollama_model,
                    api_key="ollama",
                    base_url=ollama_url,
                    timeout_seconds=timeout,
                )
            )

        return candidates

    async def generate(
        self,
        request: LLMRequest,
        *,
        secrets: RequestSecrets | None = None,
        on_fallback: FallbackHook | None = None,
    ) -> LLMResponse:
        """Execute LLM request across failover tiers, raising AllProvidersExhaustedError if all fail."""
        candidates = self.build_candidate_chain(profile=request.profile, secrets=secrets)
        attempts: list[ProviderAttempt] = []
        max_retries = max(0, self.settings.llm_max_retries)

        for idx, candidate in enumerate(candidates):
            total_tries = 1 + max_retries
            for attempt_num in range(total_tries):
                t0 = time.perf_counter()
                try:
                    raw = await self.backend.generate(candidate, request)
                    elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    attempts.append(
                        ProviderAttempt(
                            tier=candidate.tier,
                            model=candidate.model,
                            success=True,
                            status_code=200,
                            latency_ms=elapsed_ms,
                        )
                    )
                    return LLMResponse(
                        text=raw.text,
                        provider=candidate.tier,
                        model=candidate.model,
                        fallback_used=idx > 0 or attempt_num > 0,
                        attempts=attempts,
                        input_tokens=raw.input_tokens,
                        output_tokens=raw.output_tokens,
                        latency_ms=elapsed_ms,
                    )
                except ProviderCallError as exc:
                    elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    attempts.append(
                        ProviderAttempt(
                            tier=candidate.tier,
                            model=candidate.model,
                            success=False,
                            status_code=exc.status_code,
                            error_type=exc.error_type,
                            error_detail=_scrub_secret(str(exc), candidate.api_key),
                            latency_ms=elapsed_ms,
                        )
                    )
                    should_retry = exc.retryable and attempt_num < (total_tries - 1)
                    if should_retry:
                        delay = self.retry_base_delay_seconds * (2**attempt_num) + random.uniform(0.0, 0.05)
                        await asyncio.sleep(delay)
                        continue

                    # Move to next tier and emit fallback telemetry if another candidate exists.
                    if idx < len(candidates) - 1 and on_fallback is not None:
                        next_cand = candidates[idx + 1]
                        hook_res = on_fallback(
                            {
                                "from_tier": candidate.tier,
                                "from_model": candidate.model,
                                "to_tier": next_cand.tier,
                                "to_model": next_cand.model,
                                "reason": exc.error_type,
                                "status_code": exc.status_code,
                            }
                        )
                        if asyncio.iscoroutine(hook_res):
                            await hook_res
                    break

        raise AllProvidersExhaustedError(attempts)
