from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import agents, chats, experts, health, ingest, jd, refraction, resume
from app.core.config import settings
from app.core.database import init_db, validate_embedding_dimensions
from app.core.logging import get_logger, setup_logging

# Setup logging
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:  # noqa: ARG001
    """Initialize database extension and verify pgvector dimension alignment on startup."""
    logger.info(f"--- 🤖 Starting {settings.PROJECT_NAME} ---")
    try:
        init_db()
        validate_embedding_dimensions()
    except RuntimeError:
        raise
    except Exception as e:
        logger.warning(f"Database initialization deferred or failed: {e}")
    yield
    logger.info(f"--- 🤖 Stopping {settings.PROJECT_NAME} ---")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="An API for LLM-based resume analysis and generation",
    version=settings.VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chats.router, prefix=f"{settings.API_V1_STR}/chat")
app.include_router(experts.router, prefix=f"{settings.API_V1_STR}/experts")
app.include_router(health.router, prefix=f"{settings.API_V1_STR}/health")
app.include_router(agents.router, prefix=f"{settings.API_V1_STR}/agents")
app.include_router(ingest.router, prefix=f"{settings.API_V1_STR}/ingest")
app.include_router(jd.router, prefix=f"{settings.API_V1_STR}/jd")
app.include_router(refraction.router, prefix=f"{settings.API_V1_STR}/refraction")
app.include_router(resume.router, prefix=f"{settings.API_V1_STR}/resume")


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "LOOMRESUME API is running 🚀"}
