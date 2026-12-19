"""Multi-Field Industry Resume Expert API endpoints."""

from __future__ import annotations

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
from app.db.models import ResumeOutput
from app.schemas.schemas import (
    ExpertReviewRequest,
    ExpertReviewResponse,
    IndustryFieldsResponse,
    IndustryFieldSummary,
)
from app.services.expert_service import expert_service

logger = get_logger(__name__)

router = APIRouter()

DBSession = Annotated[Session, Depends(get_db)]
AuthUserId = Annotated[str | None, Depends(get_current_user_id)]
LLMConfigDep = Annotated[LLMRequestConfig, Depends(get_llm_config)]


def _check_owned_resume(
    resume_id: str, db: Session, auth_user_id: str | None
) -> ResumeOutput:
    record = db.query(ResumeOutput).filter(ResumeOutput.id == resume_id).first()
    if not record:
        raise HTTPException(status_code=404, detail=f"Resume not found: {resume_id}")
    if auth_user_id and str(record.user_id) != auth_user_id:
        raise HTTPException(
            status_code=403, detail="Not authorized to access this resume"
        )
    return record


@router.get("/fields", tags=["Experts"], response_model=IndustryFieldsResponse)
def list_expert_fields() -> IndustryFieldsResponse:
    """List all supported industry rubrics and their structural standards."""
    fields = [IndustryFieldSummary(**f) for f in expert_service.list_fields()]
    return IndustryFieldsResponse(fields=fields)


@router.post("/review", tags=["Experts"], response_model=ExpertReviewResponse)
async def review_resume(
    req: ExpertReviewRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> ExpertReviewResponse:
    """Run the two-stage deterministic + LLM industry expert audit on a compiled resume."""
    record = _check_owned_resume(req.resume_id, db, auth_user_id)
    effective_user_id = resolve_user_id(
        auth_user_id, req.user_id or str(record.user_id), db
    )
    try:
        result = await expert_service.review_resume(
            resume_id=req.resume_id,
            user_id=effective_user_id,
            db=db,
            industry=req.industry,
            seniority_level=req.seniority_level,
            jd_session_id=req.jd_session_id,
            model=req.model or llm_config.model,
        )
        return ExpertReviewResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.error(f"Expert resume review failed: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/review/stream", tags=["Experts"])
async def stream_review_resume(
    req: ExpertReviewRequest,
    request: Request,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> StreamingResponse:
    """Stream Stage 1 deterministic checks and Stage 2 LLM expert audit over SSE."""
    record = _check_owned_resume(req.resume_id, db, auth_user_id)
    effective_user_id = resolve_user_id(
        auth_user_id, req.user_id or str(record.user_id), db
    )
    try:
        ctx, checks, metrics_summary, prompt = expert_service.prepare_expert_context(
            resume_id=req.resume_id,
            user_id=effective_user_id,
            industry=req.industry,
            seniority_level=req.seniority_level,
            jd_session_id=req.jd_session_id,
            db=db,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    rubric = ctx["rubric"]
    effective_model = req.model or llm_config.model

    async def _event_stream() -> AsyncIterator[str]:
        with use_llm_config(llm_config):
            yield format_sse_event(
                "started",
                {
                    "resume_id": req.resume_id,
                    "industry": rubric.id,
                    "industry_name": rubric.name,
                    "detected_industry": ctx["detected_industry"],
                    "seniority_level": ctx["seniority_level"],
                },
            )
            yield format_sse_event(
                "stage1_complete",
                {
                    "deterministic_checks": checks,
                    "metrics_summary": metrics_summary,
                },
            )
            yield format_sse_event("progress", {"stage": "auditing_domain_fit"})

            chunks: list[str] = []
            try:
                async for delta in stream_llm_chunks(
                    expert_service.stream_review_raw(
                        prompt, industry_name=rubric.name, model=effective_model
                    ),
                    request,
                ):
                    chunks.append(delta)
                    yield format_sse_event("chunk", {"delta": delta})

                if await request.is_disconnected():
                    return

                raw_payload = expert_service.parse_json("".join(chunks))
                result = expert_service.finalize_review(
                    raw_payload, ctx, checks, metrics_summary
                )
                yield format_sse_event("complete", result)
                yield format_sse_event("done", result)
            except Exception as exc:
                logger.error(f"Streamed expert review failed: {exc}")
                yield format_sse_event("error", {"error": str(exc)})

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
