"""
Unified LLM service via LiteLLM with per-request BYOK credential isolation.

Supports 100+ providers through a single interface.
Model string convention: "gpt-4o", "claude-sonnet-4-20250514", "ollama/llama3.1:8b",
"gemini/gemini-2.5-flash", "deepseek/deepseek-chat", or custom OpenAI-compatible api_base URLs.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator
from typing import Any

import litellm

from app.core.config import settings
from app.core.llm_context import get_current_llm_config
from app.core.logging import get_logger

logger = get_logger(__name__)

# ── LiteLLM configuration ──────────────────────────────────────────
litellm.drop_params = True  # silently drop unsupported params per provider

_KNOWN_LITELLM_PREFIXES = frozenset(
    {
        "ollama",
        "ollama_chat",
        "openai",
        "anthropic",
        "gemini",
        "vertex_ai",
        "deepseek",
        "openrouter",
        "hosted_vllm",
        "vllm",
        "lm_studio",
        "groq",
        "together_ai",
        "azure",
        "bedrock",
        "mistral",
        "cohere",
        "xai",
    }
)


def parse_json_payload(raw: str) -> dict[str, Any]:
    """Extract and parse a JSON object from an LLM response string with repair fallbacks."""
    cleaned = raw.strip()
    if "```json" in cleaned:
        cleaned = cleaned.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in cleaned:
        cleaned = cleaned.split("```", 1)[1].split("```", 1)[0].strip()
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1].strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        repaired = re.sub(r",(\s*[}\]])", r"\1", cleaned)
        repaired = re.sub(r"\}\s*\{", "}, {", repaired)
        repaired = re.sub(
            r'([}\]0-9"]|\b(?:true|false|null))\s*\n(\s*"[A-Za-z0-9_]+"[\t ]*:)',
            r"\1,\n\2",
            repaired,
        )
        parsed = json.loads(repaired, strict=False)

    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object from LLM response")
    return parsed


class LLMService:
    """Unified LLM service — one interface, per-call BYOK credentials, zero global mutation."""

    @staticmethod
    def _resolve_server_api_key(model: str) -> str | None:
        lower = model.lower()
        if lower.startswith("ollama"):
            return None
        if lower.startswith(("anthropic/", "claude-")):
            return settings.ANTHROPIC_API_KEY or settings.LLM_API_KEY
        if lower.startswith(("gemini/", "gemini-")):
            return settings.GEMINI_API_KEY or settings.LLM_API_KEY
        if lower.startswith(("deepseek/", "deepseek-")):
            return settings.DEEPSEEK_API_KEY or settings.LLM_API_KEY
        if lower.startswith("openrouter/"):
            return settings.OPENROUTER_API_KEY or settings.LLM_API_KEY
        if lower.startswith(("openai/", "gpt-", "o1", "o3", "o4")):
            return settings.OPENAI_API_KEY or settings.LLM_API_KEY
        return settings.LLM_API_KEY

    @classmethod
    def _prepare_call(
        cls,
        prompt: str,
        model: str | None,
        system_prompt: str | None,
        api_key: str | None = None,
        api_base: str | None = None,
    ) -> tuple[str, list[dict[str, str]], dict[str, Any]]:
        ctx = get_current_llm_config()
        selected_model = model or ctx.model or settings.LLM_DEFAULT_MODEL
        effective_api_key = api_key if api_key is not None else ctx.api_key
        if effective_api_key is None:
            effective_api_key = cls._resolve_server_api_key(selected_model)

        effective_api_base = api_base if api_base is not None else ctx.api_base
        if effective_api_base is None:
            if selected_model.startswith("ollama"):
                effective_api_base = settings.OLLAMA_API_BASE
            elif settings.LLM_API_BASE:
                effective_api_base = settings.LLM_API_BASE

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict[str, Any] = {}
        if effective_api_base:
            kwargs["api_base"] = effective_api_base
            # Support custom OpenAI-compatible servers (LM Studio, vLLM, etc.) even for bare model IDs
            prefix = (
                selected_model.split("/", 1)[0].lower() if "/" in selected_model else ""
            )
            lower_model = selected_model.lower()
            is_known_prefix = (
                prefix in _KNOWN_LITELLM_PREFIXES
                or lower_model.startswith(
                    ("gpt-", "claude-", "gemini-", "deepseek-", "o1", "o3", "o4")
                )
            )
            if not is_known_prefix:
                kwargs["custom_llm_provider"] = "openai"

        if effective_api_key:
            kwargs["api_key"] = effective_api_key

        return selected_model, messages, kwargs

    async def generate(
        self,
        prompt: str,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        response_format: dict[str, str] | None = None,
        api_key: str | None = None,
        api_base: str | None = None,
    ) -> str:
        """Send a prompt to any LiteLLM-supported model and return the response text."""
        selected_model, messages, kwargs = self._prepare_call(
            prompt, model, system_prompt, api_key=api_key, api_base=api_base
        )
        if response_format is not None:
            kwargs["response_format"] = response_format
        logger.info(f"LLM call → model={selected_model}, temp={temperature}")

        response = await litellm.acompletion(
            model=selected_model,
            messages=messages,
            temperature=temperature,
            **kwargs,
        )
        content = str(response.choices[0].message.content or "")
        logger.info(f"LLM response ← {len(content)} chars")
        return content

    async def stream_generate(
        self,
        prompt: str,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        response_format: dict[str, str] | None = None,
        api_key: str | None = None,
        api_base: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream response text chunks from any LiteLLM-supported model."""
        selected_model, messages, kwargs = self._prepare_call(
            prompt, model, system_prompt, api_key=api_key, api_base=api_base
        )
        if response_format is not None:
            kwargs["response_format"] = response_format
        logger.info(f"LLM stream call → model={selected_model}, temp={temperature}")

        response = await litellm.acompletion(
            model=selected_model,
            messages=messages,
            temperature=temperature,
            stream=True,
            **kwargs,
        )
        async for chunk in response:
            choices = getattr(chunk, "choices", None)
            if not choices:
                continue
            delta = getattr(choices[0], "delta", None)
            text_delta = getattr(delta, "content", None) if delta else None
            if text_delta:
                yield str(text_delta)

    async def generate_json(
        self,
        prompt: str,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float = 0.3,
        api_key: str | None = None,
        api_base: str | None = None,
    ) -> dict[str, Any]:
        """Generate a response and parse it as JSON with repair retry on syntax failure."""
        base_system = (
            system_prompt or ""
        ) + "\n\nRespond ONLY with valid JSON. No markdown, no explanation."
        last_error: Exception | None = None
        for attempt in range(2):
            cur_prompt = prompt
            cur_temp = temperature if attempt == 0 else min(temperature, 0.1)
            if attempt > 0 and last_error is not None:
                cur_prompt = (
                    f"{prompt}\n\nIMPORTANT: Ensure strictly valid RFC 8259 JSON "
                    f"(no missing commas, no trailing commas). Previous error: {last_error}"
                )
            raw = await self.generate(
                prompt=cur_prompt,
                model=model,
                system_prompt=base_system,
                temperature=cur_temp,
                response_format={"type": "json_object"},
                api_key=api_key,
                api_base=api_base,
            )
            try:
                return parse_json_payload(raw)
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                logger.warning(f"LLM JSON parse failed on attempt {attempt + 1}: {exc}")
        raise (
            last_error
            if last_error is not None
            else ValueError("Invalid JSON response")
        )


# Module-level singleton
llm_service = LLMService()
