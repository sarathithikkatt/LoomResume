"""Per-request BYOK LLM configuration context and FastAPI header dependency."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Annotated

from fastapi import Header


@dataclass(frozen=True)
class LLMRequestConfig:
    """Per-request LLM overrides extracted from optional X-LLM-* HTTP headers."""

    model: str | None = None
    api_key: str | None = None
    api_base: str | None = None


_llm_config_ctx: ContextVar[LLMRequestConfig | None] = ContextVar(
    "loom_llm_request_config", default=None
)


def _clean_header(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def get_current_llm_config() -> LLMRequestConfig:
    """Return the active request-scoped LLM configuration, or an empty default."""
    return _llm_config_ctx.get() or LLMRequestConfig()


@contextmanager
def use_llm_config(config: LLMRequestConfig | None) -> Iterator[None]:
    """Bind an LLMRequestConfig to the current async execution context."""
    token = _llm_config_ctx.set(config)
    try:
        yield
    finally:
        _llm_config_ctx.reset(token)


async def get_llm_config(
    x_llm_model: Annotated[str | None, Header(alias="X-LLM-Model")] = None,
    x_llm_api_key: Annotated[str | None, Header(alias="X-LLM-Api-Key")] = None,
    x_llm_base_url: Annotated[str | None, Header(alias="X-LLM-Base-Url")] = None,
) -> AsyncIterator[LLMRequestConfig]:
    """FastAPI dependency reading optional BYOK headers and binding request context."""
    config = LLMRequestConfig(
        model=_clean_header(x_llm_model),
        api_key=_clean_header(x_llm_api_key),
        api_base=_clean_header(x_llm_base_url),
    )
    token = _llm_config_ctx.set(config)
    try:
        yield config
    finally:
        _llm_config_ctx.reset(token)
