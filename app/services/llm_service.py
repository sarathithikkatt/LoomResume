"""
Unified LLM service via LiteLLM.

Supports 100+ providers through a single interface.
Model string convention: "gpt-4o", "claude-sonnet-4-20250514", "ollama/llama3.1", "deepseek/deepseek-chat"
"""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

import litellm

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# ── LiteLLM configuration ──────────────────────────────────────────
litellm.drop_params = True  # silently drop unsupported params per provider

if settings.OPENAI_API_KEY:
    litellm.openai_key = settings.OPENAI_API_KEY
if settings.ANTHROPIC_API_KEY:
    litellm.anthropic_key = settings.ANTHROPIC_API_KEY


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
    """Unified LLM service — one interface, any provider."""

    @staticmethod
    def _prepare_call(
        prompt: str,
        model: str | None,
        system_prompt: str | None,
    ) -> tuple[str, list[dict[str, str]], dict[str, Any]]:
        selected_model = model or settings.LLM_DEFAULT_MODEL
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict[str, Any] = {}
        if selected_model.startswith("ollama"):
            kwargs["api_base"] = settings.OLLAMA_API_BASE
        return selected_model, messages, kwargs

    async def generate(
        self,
        prompt: str,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        response_format: dict[str, str] | None = None,
    ) -> str:
        """Send a prompt to any LiteLLM-supported model and return the response text."""
        selected_model, messages, kwargs = self._prepare_call(
            prompt, model, system_prompt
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
    ) -> AsyncIterator[str]:
        """Stream response text chunks from any LiteLLM-supported model."""
        selected_model, messages, kwargs = self._prepare_call(
            prompt, model, system_prompt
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
