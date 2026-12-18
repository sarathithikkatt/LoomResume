"""
Database startup validation tests (embedding dimension mismatch guard).
"""

from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import settings
from app.core.database import validate_embedding_dimensions
from app.main import app, lifespan


class TestEmbeddingDimensionGuard:
    def test_db_01_dimension_mismatch_raises_runtime_error_on_startup(
        self, monkeypatch
    ):
        """DB-01: EMBEDDING_DIMENSIONS=1536 against 768 DB column raises RuntimeError on startup."""
        monkeypatch.setattr(settings, "EMBEDDING_DIMENSIONS", 1536)

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchall.return_value = [
            ("experience_nodes", "embedding", 768, "vector(768)"),
        ]

        @contextmanager
        def fake_connect():
            yield mock_conn

        with pytest.raises(RuntimeError, match="Embedding dimension mismatch"):
            validate_embedding_dimensions(conn=mock_conn)

        # Verify FastAPI lifespan propagates RuntimeError rather than swallowing it
        async def _run_lifespan():
            async with lifespan(app):
                pass

        import asyncio

        with (
            patch("app.main.init_db"),
            patch("app.core.database.engine.connect", side_effect=fake_connect),
            pytest.raises(RuntimeError, match="768.*1536"),
        ):
            asyncio.run(_run_lifespan())

    def test_matching_dimensions_passes(self, monkeypatch):
        monkeypatch.setattr(settings, "EMBEDDING_DIMENSIONS", 768)
        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchall.return_value = [
            ("experience_nodes", "embedding", 768, "vector(768)"),
            ("projects", "embedding", 768, "vector(768)"),
        ]
        validate_embedding_dimensions(conn=mock_conn)
