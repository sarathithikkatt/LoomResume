"""
Shared pytest fixtures for fast unit & integration tests without a live PostgreSQL server.
"""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm.attributes import InstrumentedAttribute
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList

from app.core.database import get_db
from app.db.models import (
    ExperienceNode,
    JDSession,
    Project,
    Refraction,
    ResumeOutput,
    SkillsProfile,
    User,
)
from app.main import app


def _coerce_value(val: Any) -> Any:
    if isinstance(val, uuid.UUID):
        return str(val)
    return val


def _eval_criterion(row: Any, criterion: Any) -> bool:
    if isinstance(criterion, BooleanClauseList):
        if criterion.operator is operators.and_:
            return all(_eval_criterion(row, c) for c in criterion.clauses)
        if criterion.operator is operators.or_:
            return any(_eval_criterion(row, c) for c in criterion.clauses)

    if isinstance(criterion, BinaryExpression):
        left = criterion.left
        right = criterion.right
        col_name = getattr(left, "key", None) or getattr(left, "name", None)
        if col_name is None:
            return True
        actual = getattr(row, col_name, None)

        # Handle IS NULL / IS NOT NULL
        if criterion.operator is operators.is_not:
            expected = getattr(right, "value", None)
            return actual is not expected
        if criterion.operator is operators.is_:
            expected = getattr(right, "value", None)
            return actual is expected

        # Handle IN (...)
        if criterion.operator is operators.in_op:
            raw_vals = getattr(right, "value", None)
            if raw_vals is None and hasattr(right, "effective_value"):
                raw_vals = right.effective_value
            if raw_vals is None:
                return False
            allowed = {_coerce_value(v) for v in raw_vals}
            return _coerce_value(actual) in allowed

        expected = getattr(right, "value", None)
        if expected is None and hasattr(right, "effective_value"):
            expected = right.effective_value

        if criterion.operator is operators.eq:
            return _coerce_value(actual) == _coerce_value(expected)
        if criterion.operator is operators.ne:
            return _coerce_value(actual) != _coerce_value(expected)

    return True


class FakeQuery:
    """In-memory query builder mimicking SQLAlchemy ORM Session.query()."""

    def __init__(self, session: FakeSession, entities: tuple[Any, ...]) -> None:
        self._session = session
        self._entities = entities
        self._model = self._resolve_model(entities[0])
        self._criteria: list[Any] = []
        self._limit: int | None = None

    @staticmethod
    def _resolve_model(entity: Any) -> type[Any]:
        if isinstance(entity, InstrumentedAttribute):
            return entity.class_  # type: ignore[no-any-return]
        return entity  # type: ignore[no-any-return]

    def filter(self, *criteria: Any) -> FakeQuery:
        self._criteria.extend(criteria)
        return self

    def limit(self, count: int) -> FakeQuery:
        self._limit = count
        return self

    def _matching_rows(self) -> list[Any]:
        rows = self._session._tables.get(self._model, [])
        matched = [
            r for r in rows if all(_eval_criterion(r, c) for c in self._criteria)
        ]
        if self._limit is not None:
            matched = matched[: self._limit]
        return matched

    def _project(self, row: Any) -> Any:
        if len(self._entities) == 1 and not isinstance(
            self._entities[0], InstrumentedAttribute
        ):
            return row
        return tuple(getattr(row, ent.key) for ent in self._entities)

    def all(self) -> list[Any]:
        return [self._project(r) for r in self._matching_rows()]

    def first(self) -> Any:
        rows = self._matching_rows()
        if not rows:
            return None
        return self._project(rows[0])

    def count(self) -> int:
        return len(self._matching_rows())

    def delete(self, synchronize_session: Any = False) -> int:  # noqa: ARG002
        rows = self._session._tables.get(self._model, [])
        to_delete = {id(r) for r in self._matching_rows()}
        remaining = [r for r in rows if id(r) not in to_delete]
        deleted_count = len(rows) - len(remaining)
        self._session._tables[self._model] = remaining
        return deleted_count


class FakeSession:
    """Lightweight in-memory SQLAlchemy Session stand-in for unit/API tests."""

    def __init__(self) -> None:
        self._tables: dict[type[Any], list[Any]] = {
            User: [],
            ExperienceNode: [],
            Project: [],
            SkillsProfile: [],
            Refraction: [],
            JDSession: [],
            ResumeOutput: [],
        }
        self._pending: list[Any] = []
        self.execute_handler: Any = None

    def query(self, *entities: Any) -> FakeQuery:
        return FakeQuery(self, entities)

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)
        table = self._tables.setdefault(type(obj), [])
        if obj not in table:
            table.append(obj)

    def delete(self, obj: Any) -> None:
        table = self._tables.get(type(obj), [])
        self._tables[type(obj)] = [r for r in table if r is not obj]

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        return None

    def refresh(self, obj: Any) -> None:  # noqa: ARG002
        return None

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None

    def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> Any:
        if self.execute_handler is not None:
            return self.execute_handler(stmt, params or {})
        raise RuntimeError("FakeSession.execute called without an execute_handler")


@pytest.fixture
def fake_db() -> FakeSession:
    """Provide an isolated in-memory FakeSession seeded with a default user."""
    db = FakeSession()
    user = User(
        id=uuid.uuid4(),
        email="sarath@example.com",
        personal_info={"name": "Sarath I S", "label": "Senior Backend Engineer"},
        summary="Distributed systems engineer.",
    )
    db.add(user)
    return db


@pytest.fixture
def api_client(fake_db: FakeSession) -> Generator[TestClient]:
    """FastAPI TestClient backed by fake_db via dependency override."""

    def _override_get_db() -> Generator[FakeSession]:
        yield fake_db

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with (
            patch("app.main.init_db"),
            patch("app.main.validate_embedding_dimensions"),
            TestClient(app) as client,
        ):
            yield client
    finally:
        app.dependency_overrides.clear()
