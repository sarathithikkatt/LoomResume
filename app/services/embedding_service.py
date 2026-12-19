"""
Embedding service with decoupled local ONNX default and opt-in overrides.

Supports:
- Local ONNX via fastembed (default) — BAAI/bge-base-en-v1.5 (768 dims, CPU-only)
- Ollama (opt-in local server) — nomic-embed-text (768 dims)
- OpenAI (opt-in cloud) — text-embedding-3-small (1536 dims)
"""

from __future__ import annotations

import importlib.util
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Embedding dimensions per model
EMBEDDING_DIMS: dict[str, int] = {
    "BAAI/bge-base-en-v1.5": 768,
    "nomic-embed-text": 768,
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
}


class EmbeddingService:
    """Generates text embeddings via local fastembed ONNX, Ollama, or OpenAI."""

    def __init__(self) -> None:
        self._provider: str | None = None
        self._model: str | None = None
        self._local_model: Any = None
        self._openai_client: Any = None
        self._openai_api_key: str | None = None

        provider = (settings.EMBEDDING_PROVIDER or "local").strip().lower()
        has_fastembed = importlib.util.find_spec("fastembed") is not None

        if provider == "local":
            if has_fastembed:
                self._provider = "local"
                self._model = settings.LOCAL_EMBEDDING_MODEL
                logger.info(
                    f"EmbeddingService configured with local fastembed ({self._model})"
                )
            else:
                logger.warning(
                    "EMBEDDING_PROVIDER=local requested, but fastembed is not installed."
                )
        elif provider == "auto":
            if has_fastembed:
                self._provider = "local"
                self._model = settings.LOCAL_EMBEDDING_MODEL
                logger.info(
                    f"EmbeddingService auto-selected local fastembed ({self._model})"
                )
            elif not settings.OPENAI_API_KEY:
                self._provider = "ollama"
                self._model = settings.OLLAMA_EMBEDDING_MODEL
                logger.info(f"EmbeddingService auto-selected Ollama ({self._model})")
            else:
                self._init_openai_provider()
        elif provider == "ollama":
            self._provider = "ollama"
            self._model = settings.OLLAMA_EMBEDDING_MODEL
            logger.info(f"EmbeddingService initialised with Ollama ({self._model})")
        elif provider == "openai":
            if settings.OPENAI_API_KEY:
                self._init_openai_provider()
            else:
                logger.warning(
                    "EMBEDDING_PROVIDER=openai requested, but OPENAI_API_KEY is not set."
                )
        else:
            logger.warning(
                f"Unknown EMBEDDING_PROVIDER='{settings.EMBEDDING_PROVIDER}'. "
                "Vector search will be disabled."
            )

    def _init_openai_provider(self) -> None:
        self._provider = "openai"
        self._model = "text-embedding-3-small"
        self._openai_api_key = settings.OPENAI_API_KEY
        try:
            from langchain_openai import OpenAIEmbeddings
            from pydantic import SecretStr

            if settings.OPENAI_API_KEY:
                self._openai_client = OpenAIEmbeddings(
                    model=self._model,
                    api_key=SecretStr(settings.OPENAI_API_KEY),
                )
            logger.info(
                "EmbeddingService initialised with OpenAI text-embedding-3-small (langchain-openai)"
            )
        except ImportError:
            logger.info(
                "EmbeddingService initialised with OpenAI text-embedding-3-small (HTTP client)"
            )

    def _get_local_model(self) -> Any:
        if self._local_model is None:
            from fastembed import TextEmbedding

            kwargs: dict[str, Any] = {"model_name": self._model}
            if settings.LOCAL_EMBEDDING_CACHE_DIR:
                kwargs["cache_dir"] = settings.LOCAL_EMBEDDING_CACHE_DIR
            self._local_model = TextEmbedding(**kwargs)
        return self._local_model

    @property
    def available(self) -> bool:
        return self._provider is not None

    @property
    def provider_name(self) -> str | None:
        return self._provider

    @property
    def dimensions(self) -> int:
        """Return the embedding dimensions for the current model."""
        if not self._model:
            return settings.EMBEDDING_DIMENSIONS
        return EMBEDDING_DIMS.get(self._model, settings.EMBEDDING_DIMENSIONS)

    def embed_text(self, text: str) -> list[float] | None:
        """Embed a single text string."""
        if not self._provider:
            return None
        try:
            if self._provider == "local":
                return self._local_embed([text])[0]
            if self._provider == "ollama":
                return self._ollama_embed(text)
            if self._provider == "openai":
                if self._openai_client is not None:
                    return [float(x) for x in self._openai_client.embed_query(text)]
                return self._openai_http_embed([text])[0]
            return None
        except Exception as e:
            logger.error(f"Embedding failed for text ({len(text)} chars): {e}")
            return None

    def embed_texts(self, texts: list[str]) -> list[list[float] | None]:
        """Embed a batch of texts."""
        if not texts:
            return []
        if not self._provider:
            return [None] * len(texts)
        try:
            if self._provider == "local":
                return list(self._local_embed(texts))
            if self._provider == "ollama":
                return [self._ollama_embed(t) for t in texts]
            if self._provider == "openai":
                if self._openai_client is not None:
                    docs: list[list[float]] = self._openai_client.embed_documents(texts)
                    return [[float(x) for x in doc] for doc in docs]
                return list(self._openai_http_embed(texts))
            return [None] * len(texts)
        except Exception as e:
            logger.error(f"Batch embedding failed ({len(texts)} texts): {e}")
            return [None] * len(texts)

    def _local_embed(self, texts: list[str]) -> list[list[float]]:
        """Run CPU-only ONNX inference via fastembed."""
        model = self._get_local_model()
        vectors = model.embed(texts)
        return [[float(x) for x in vec.tolist()] for vec in vectors]

    def _ollama_embed(self, text: str) -> list[float]:
        """Call Ollama embedding API synchronously."""
        response = httpx.post(
            f"{settings.OLLAMA_API_BASE}/api/embed",
            json={"model": self._model, "input": text},
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
        raw_emb: list[float] = data["embeddings"][0]
        return [float(x) for x in raw_emb]

    def _openai_http_embed(self, texts: list[str]) -> list[list[float]]:
        """Call OpenAI embeddings HTTP API directly without langchain-openai."""
        if not self._openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for OpenAI embeddings")
        response = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {self._openai_api_key}"},
            json={"model": self._model, "input": texts},
            timeout=30.0,
        )
        response.raise_for_status()
        payload = response.json()
        ordered = sorted(payload["data"], key=lambda item: item["index"])
        return [[float(x) for x in item["embedding"]] for item in ordered]


# Module-level singleton
embedding_service = EmbeddingService()
