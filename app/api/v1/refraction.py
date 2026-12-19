"""Refraction API endpoints — reframe experience narratives through different lenses."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.llm_context import LLMRequestConfig, get_llm_config, use_llm_config
from app.core.logging import get_logger
from app.core.security import get_current_user_id, resolve_user_id
from app.core.sse import SSE_HEADERS, format_sse_event
from app.db.models import JDSession
from app.services.jd_service import jd_service
from app.services.refraction_service import LENS_PROMPTS, refraction_service

logger = get_logger(__name__)

router = APIRouter()

DBSession = Annotated[Session, Depends(get_db)]
AuthUserId = Annotated[str | None, Depends(get_current_user_id)]
LLMConfigDep = Annotated[LLMRequestConfig, Depends(get_llm_config)]


# ── Request/Response Models ─────────────────────────────────────────


class RefractRequest(BaseModel):
    experience_node_id: str
    lens: str  # platform, infrastructure, leadership, business_impact, data_engineering, security
    user_id: str | None = None
    model: str | None = None


class RefractForJDRequest(BaseModel):
    user_id: str | None = None
    lens: str | None = None  # auto-selected if not provided
    top_k: int = 5
    model: str | None = None


class RefractResponse(BaseModel):
    refraction_id: str | None = None
    source_id: str
    lens: str
    original_text: str
    reframed_text: str
    verification: dict[str, Any]
    attempts: int
    used_fallback: bool = False
    fallback_reason: str | None = None


class JDRefractResponse(BaseModel):
    jd_session_id: str
    lens: str
    total_matches: int
    successful_refractions: int
    refractions: list[dict[str, Any]]


class DiffResponse(BaseModel):
    passed: bool
    diff: dict[str, Any]
    truncation: dict[str, Any]
    facts: dict[str, Any]


# ── Endpoints ───────────────────────────────────────────────────────


@router.post("/", tags=["Refraction"], response_model=RefractResponse)
async def refract(
    req: RefractRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> RefractResponse:
    """Refract a single experience node through a specified lens."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    logger.info(f"Refraction request: node={req.experience_node_id}, lens={req.lens}")
    try:
        result = await refraction_service.refract(
            experience_node_id=req.experience_node_id,
            lens=req.lens,
            user_id=effective_user_id,
            db=db,
            model=req.model or llm_config.model,
        )
        return RefractResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Refraction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/jd/{session_id}", tags=["Refraction"], response_model=JDRefractResponse)
async def refract_for_jd(
    session_id: str,
    req: RefractForJDRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> JDRefractResponse:
    """Refract all matching experience nodes for a JD session."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    logger.info(
        f"JD refraction request: session={session_id}, user={effective_user_id}"
    )
    try:
        result = await refraction_service.refract_for_jd(
            jd_session_id=session_id,
            user_id=effective_user_id,
            db=db,
            lens=req.lens,
            top_k=req.top_k,
            model=req.model or llm_config.model,
        )
        return JDRefractResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"JD refraction failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/jd/{session_id}/stream", tags=["Refraction"])
async def stream_refract_for_jd(
    session_id: str,
    req: RefractForJDRequest,
    request: Request,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> StreamingResponse:
    """Stream batch JD node refraction progress and results over Server-Sent Events."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    jd_session = db.query(JDSession).filter(JDSession.id == session_id).first()
    if not jd_session:
        raise HTTPException(
            status_code=404, detail=f"JD session not found: {session_id}"
        )

    selected_lens = (
        (
            req.lens
            or refraction_service._auto_select_lens(list(jd_session.keywords or []))
        )
        .lower()
        .strip()
    )
    if selected_lens not in LENS_PROMPTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported lens: '{selected_lens}'. Supported: {', '.join(LENS_PROMPTS.keys())}",
        )

    matches = jd_service.find_relevant_nodes(
        jd_session_id=session_id,
        user_id=effective_user_id,
        db=db,
        top_k=req.top_k,
    )

    effective_model = req.model or llm_config.model

    async def _event_stream() -> AsyncIterator[str]:
        with use_llm_config(llm_config):
            yield format_sse_event(
                "started",
                {
                    "jd_session_id": session_id,
                    "lens": selected_lens,
                    "total_matches": len(matches),
                },
            )

            results: list[dict[str, Any]] = []
            for idx, match in enumerate(matches):
                if await request.is_disconnected():
                    return

                node_id = str(match["node_id"])
                yield format_sse_event(
                    "node_started",
                    {
                        "index": idx,
                        "total": len(matches),
                        "node_id": node_id,
                        "company": match.get("company"),
                        "role": match.get("role"),
                    },
                )

                progress_q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

                async def _on_progress(
                    evt: dict[str, Any],
                    _q: asyncio.Queue[dict[str, Any]] = progress_q,
                    _idx: int = idx,
                ) -> None:
                    await _q.put({"index": _idx, "total": len(matches), **evt})

                task = asyncio.create_task(
                    refraction_service.refract(
                        experience_node_id=node_id,
                        lens=selected_lens,
                        user_id=effective_user_id,
                        db=db,
                        model=effective_model,
                        on_progress=_on_progress,
                    )
                )
                try:
                    while not task.done():
                        if await request.is_disconnected():
                            task.cancel()
                            try:
                                await task
                            except asyncio.CancelledError:
                                pass
                            return
                        try:
                            evt = await asyncio.wait_for(progress_q.get(), timeout=0.05)
                            yield format_sse_event("progress", evt)
                        except TimeoutError:
                            pass

                    while not progress_q.empty():
                        yield format_sse_event("progress", progress_q.get_nowait())

                    res = await task
                    res["match_similarity"] = match.get("similarity")
                    results.append(res)
                    yield format_sse_event(
                        "node_complete",
                        {
                            "index": idx,
                            "total": len(matches),
                            "node_id": node_id,
                            "result": res,
                        },
                    )
                except asyncio.CancelledError:
                    task.cancel()
                    return
                except Exception as e:
                    logger.error(f"Streamed refraction failed for node {node_id}: {e}")
                    results.append(
                        {
                            "source_id": node_id,
                            "error": str(e),
                            "match_similarity": match.get("similarity"),
                        }
                    )
                    yield format_sse_event(
                        "error",
                        {
                            "index": idx,
                            "total": len(matches),
                            "node_id": node_id,
                            "error": str(e),
                        },
                    )

            yield format_sse_event(
                "done",
                {
                    "jd_session_id": session_id,
                    "lens": selected_lens,
                    "total_matches": len(matches),
                    "successful_refractions": sum(
                        1 for r in results if "error" not in r
                    ),
                    "refractions": results,
                },
            )

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/{refraction_id}/diff", tags=["Refraction"], response_model=DiffResponse)
def get_diff(
    refraction_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,  # noqa: ARG001
) -> DiffResponse:
    """Get the verification diff between original and refracted text."""
    logger.info(f"Diff request: refraction={refraction_id}")
    try:
        result = refraction_service.get_diff(
            refraction_id=refraction_id,
            db=db,
        )
        return DiffResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Diff retrieval failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e
