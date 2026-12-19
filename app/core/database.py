import re
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Create the SQLAlchemy engine
engine = create_engine(settings.SQLALCHEMY_DATABASE_URL)

# Create a session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

_DIM_PATTERN = re.compile(r"vector\((\d+)\)", re.IGNORECASE)


def init_db() -> None:
    """Initialize the database and ensure pgvector extension is enabled."""
    try:
        with engine.connect() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.commit()
        logger.info("✅ Database initialized and pgvector extension enabled.")
    except Exception as e:
        logger.error(f"❌ Error initializing database: {e}")
        raise


def validate_embedding_dimensions(conn: Any = None) -> None:
    """
    Query PostgreSQL pg_attribute to verify embedding column dimensions match
    settings.EMBEDDING_DIMENSIONS (e.g., 768 vs 1536). Raises RuntimeError on mismatch.
    """
    query = text("""
        SELECT c.relname AS table_name,
               a.attname AS column_name,
               a.atttypmod AS dim,
               format_type(a.atttypid, a.atttypmod) AS formatted_type
        FROM pg_attribute a
        JOIN pg_class c ON a.attrelid = c.oid
        JOIN pg_namespace n ON c.relnamespace = n.oid
        WHERE n.nspname = 'public'
          AND c.relname IN ('experience_nodes', 'projects', 'refractions', 'jd_sessions')
          AND a.attname IN ('embedding', 'jd_embedding')
          AND a.attnum > 0
          AND NOT a.attisdropped
        """)

    def _check(connection: Any) -> None:
        from app.services.embedding_service import embedding_service

        expected = settings.EMBEDDING_DIMENSIONS
        if embedding_service.available and embedding_service.dimensions != expected:
            raise RuntimeError(
                f"Embedding dimension mismatch: active provider '{embedding_service.provider_name}' "
                f"emits {embedding_service.dimensions}-dim vectors, but settings.EMBEDDING_DIMENSIONS={expected}."
            )

        rows = connection.execute(query).fetchall()
        for row in rows:
            table_name = row[0]
            col_name = row[1]
            raw_dim = row[2] if len(row) > 2 else None
            formatted = str(row[3]) if len(row) > 3 and row[3] is not None else ""

            actual_dim: int | None = None
            match = _DIM_PATTERN.search(formatted)
            if match:
                actual_dim = int(match.group(1))
            elif isinstance(raw_dim, int) and raw_dim > 0:
                actual_dim = raw_dim

            if actual_dim is not None and actual_dim != expected:
                raise RuntimeError(
                    f"Embedding dimension mismatch on {table_name}.{col_name}: "
                    f"database column is VECTOR({actual_dim}) but settings.EMBEDDING_DIMENSIONS={expected}."
                )

    if conn is not None:
        _check(conn)
        return

    with engine.connect() as managed_conn:
        _check(managed_conn)


def get_db() -> Generator[Session]:
    """Dependency for getting a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
