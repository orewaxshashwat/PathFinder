"""Request-scoped secret container kept strictly in RAM (never persisted)."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Iterator

from fastapi import Header


@dataclass(slots=True)
class RequestSecrets:
    """Ephemeral per-request credentials passed via HTTP headers.

    ``repr=False`` ensures secrets cannot accidentally leak via exception tracebacks
    or debug logging.
    """

    llm_api_key: str | None = field(default=None, repr=False)
    llm_provider: str | None = None
    github_token: str | None = field(default=None, repr=False)

    @property
    def has_byok(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def has_github_token(self) -> bool:
        return bool(self.github_token)


_REQUEST_SECRETS: ContextVar[RequestSecrets | None] = ContextVar(
    "pathfinder_request_secrets", default=None
)


def get_request_secrets() -> RequestSecrets:
    """Return the active request's secrets, or an empty container."""
    return _REQUEST_SECRETS.get() or RequestSecrets()


@contextmanager
def bind_request_secrets(secrets: RequestSecrets) -> Iterator[RequestSecrets]:
    """Bind request secrets for the current execution context and clear on exit."""
    token = _REQUEST_SECRETS.set(secrets)
    try:
        yield secrets
    finally:
        _REQUEST_SECRETS.reset(token)


async def extract_request_secrets(
    x_llm_api_key: str | None = Header(default=None, alias="X-LLM-Api-Key"),
    x_llm_provider: str | None = Header(default=None, alias="X-LLM-Provider"),
    x_github_token: str | None = Header(default=None, alias="X-GitHub-Token"),
) -> RequestSecrets:
    """FastAPI dependency extracting ephemeral BYOK and GitHub PAT headers."""
    clean_llm_key = x_llm_api_key.strip() if x_llm_api_key and x_llm_api_key.strip() else None
    clean_provider = x_llm_provider.strip().lower() if x_llm_provider and x_llm_provider.strip() else None
    clean_gh_token = x_github_token.strip() if x_github_token and x_github_token.strip() else None
    return RequestSecrets(
        llm_api_key=clean_llm_key,
        llm_provider=clean_provider,
        github_token=clean_gh_token,
    )
