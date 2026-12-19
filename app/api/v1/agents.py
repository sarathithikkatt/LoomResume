"""Career advising and gap-filler project architecting API endpoints."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.llm_context import LLMRequestConfig, get_llm_config, use_llm_config
from app.core.logging import get_logger
from app.core.security import get_current_user_id, resolve_user_id
from app.core.sse import SSE_HEADERS, format_sse_event, stream_llm_chunks
from app.schemas.schemas import (
    GapProjectRequest,
    GapProjectResponse,
    MockInterviewRequest,
    MockInterviewResponse,
)
from app.services.agent_service import agent_service

logger = get_logger(__name__)

router = APIRouter()

DBSession = Annotated[Session, Depends(get_db)]
AuthUserId = Annotated[str | None, Depends(get_current_user_id)]
LLMConfigDep = Annotated[LLMRequestConfig, Depends(get_llm_config)]


@router.post("/gap-project", tags=["Agents"], response_model=GapProjectResponse)
async def create_gap_filler_project(
    req: GapProjectRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> GapProjectResponse:
    """Architect a production-grade gap-filler project to bridge missing skills for a target JD."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    logger.info(
        f"Gap-filler request: user={effective_user_id}, session={req.jd_session_id}"
    )
    try:
        result = await agent_service.architect_gap_filler_project(
            jd_session_id=req.jd_session_id,
            user_id=effective_user_id,
            db=db,
            model=req.model or llm_config.model,
        )
        return GapProjectResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Gap project architecting failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/gap-project/stream", tags=["Agents"])
async def stream_gap_filler_project(
    req: GapProjectRequest,
    request: Request,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> StreamingResponse:
    """Stream Gap-Filler Project blueprint generation over Server-Sent Events."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    try:
        targeted_gaps, prompt = agent_service.prepare_gap_project_context(
            req.jd_session_id, effective_user_id, db
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    effective_model = req.model or llm_config.model

    async def _event_stream() -> AsyncIterator[str]:
        with use_llm_config(llm_config):
            yield format_sse_event(
                "started",
                {"jd_session_id": req.jd_session_id, "targeted_gaps": targeted_gaps},
            )
            yield format_sse_event("progress", {"stage": "architecting_blueprint"})
            chunks: list[str] = []
            try:
                async for delta in stream_llm_chunks(
                    agent_service.stream_gap_project_raw(prompt, model=effective_model),
                    request,
                ):
                    chunks.append(delta)
                    yield format_sse_event("chunk", {"delta": delta})

                if await request.is_disconnected():
                    return

                blueprint = agent_service.parse_json("".join(chunks))
                result = {
                    "jd_session_id": req.jd_session_id,
                    "user_id": effective_user_id,
                    "targeted_gaps": targeted_gaps,
                    "project_blueprint": blueprint,
                }
                yield format_sse_event("complete", result)
                yield format_sse_event("done", result)
            except Exception as e:
                logger.error(f"Streamed gap project architecting failed: {e}")
                yield format_sse_event("error", {"error": str(e)})

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post("/mock-interview", tags=["Agents"], response_model=MockInterviewResponse)
async def generate_mock_interview(
    req: MockInterviewRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> MockInterviewResponse:
    """Generate scenario-based mock interview questions tailored to a target JD."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    logger.info(
        f"Mock interview request: user={effective_user_id}, session={req.jd_session_id}"
    )
    try:
        result = await agent_service.generate_mock_interview(
            jd_session_id=req.jd_session_id,
            user_id=effective_user_id,
            db=db,
            model=req.model or llm_config.model,
        )
        return MockInterviewResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Mock interview generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post("/mock-interview/stream", tags=["Agents"])
async def stream_mock_interview(
    req: MockInterviewRequest,
    request: Request,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> StreamingResponse:
    """Stream scenario-based mock interview generation over Server-Sent Events."""
    resolve_user_id(auth_user_id, req.user_id, db)
    try:
        target_skills, prompt = agent_service.prepare_mock_interview_context(
            req.jd_session_id, db
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    effective_model = req.model or llm_config.model

    async def _event_stream() -> AsyncIterator[str]:
        with use_llm_config(llm_config):
            yield format_sse_event(
                "started",
                {"jd_session_id": req.jd_session_id, "target_skills": target_skills},
            )
            yield format_sse_event("progress", {"stage": "generating_questions"})
            chunks: list[str] = []
            try:
                async for delta in stream_llm_chunks(
                    agent_service.stream_mock_interview_raw(
                        prompt, model=effective_model
                    ),
                    request,
                ):
                    chunks.append(delta)
                    yield format_sse_event("chunk", {"delta": delta})

                if await request.is_disconnected():
                    return

                parsed = agent_service.parse_json("".join(chunks))
                result = {
                    "jd_session_id": req.jd_session_id,
                    "target_skills": target_skills,
                    "interview_questions": parsed.get("questions", []),
                }
                yield format_sse_event("complete", result)
                yield format_sse_event("done", result)
            except Exception as e:
                logger.error(f"Streamed mock interview generation failed: {e}")
                yield format_sse_event("error", {"error": str(e)})

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
