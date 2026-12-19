"""JD analysis and matching API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.llm_context import LLMRequestConfig, get_llm_config
from app.core.logging import get_logger
from app.core.security import get_current_user_id, resolve_user_id
from app.schemas.schemas import (
    JDAnalyzeRequest,
    JDAnalyzeResponse,
    JDMatchResponse,
    JDScoreResponse,
)
from app.services.jd_service import jd_service

logger = get_logger(__name__)

router = APIRouter()

DBSession = Annotated[Session, Depends(get_db)]
AuthUserId = Annotated[str | None, Depends(get_current_user_id)]
LLMConfigDep = Annotated[LLMRequestConfig, Depends(get_llm_config)]


@router.post("/analyze", tags=["JD"], response_model=JDAnalyzeResponse)
async def analyze_jd(
    req: JDAnalyzeRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
    llm_config: LLMConfigDep,
) -> JDAnalyzeResponse:
    """Submit a job description for analysis — extracts keywords, computes embedding, creates session."""
    logger.info(f"JD analyze request for user={auth_user_id or req.user_email}")
    try:
        result = await jd_service.analyze_jd(
            jd_text=req.jd_text,
            user_email=req.user_email,
            db=db,
            user_id=auth_user_id,
            model=req.model or llm_config.model,
        )
        return JDAnalyzeResponse(
            session_id=result["session_id"],
            keywords=result["keywords"],
            role_level=result["role_level"],
            technologies=result["technologies"],
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"JD analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/{session_id}/score", tags=["JD"], response_model=JDScoreResponse)
def score_jd(
    session_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
    user_id: str | None = None,
) -> JDScoreResponse:
    """Get the hybrid match score and keyword gap analysis for a JD session."""
    effective_user_id = resolve_user_id(auth_user_id, user_id, db)
    logger.info(f"JD score request: session={session_id}, user={effective_user_id}")
    try:
        result = jd_service.score_match(
            jd_session_id=session_id,
            user_id=effective_user_id,
            db=db,
        )
        return JDScoreResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"JD scoring failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/{session_id}/matches", tags=["JD"], response_model=JDMatchResponse)
def match_jd(
    session_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
    user_id: str | None = None,
) -> JDMatchResponse:
    """Get ranked relevant experience nodes for a JD session."""
    effective_user_id = resolve_user_id(auth_user_id, user_id, db)
    logger.info(f"JD match request: session={session_id}, user={effective_user_id}")
    try:
        matches = jd_service.find_relevant_nodes(
            jd_session_id=session_id,
            user_id=effective_user_id,
            db=db,
        )
        return JDMatchResponse(matches=matches)
    except Exception as e:
        logger.error(f"JD matching failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e
