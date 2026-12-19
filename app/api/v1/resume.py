"""Resume Generation and PDF Export API endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.logging import get_logger
from app.core.security import get_current_user_id, resolve_user_id
from app.db.models import ResumeOutput
from app.schemas.schemas import (
    ResumeDetailResponse,
    ResumeGenerateRequest,
    ResumeGenerateResponse,
    ResumeRenderPDFRequest,
    ResumeSwitchTemplateRequest,
)
from app.services.resume_service import UnsafeURLError, resume_service

logger = get_logger(__name__)

router = APIRouter()

DBSession = Annotated[Session, Depends(get_db)]
AuthUserId = Annotated[str | None, Depends(get_current_user_id)]


def _get_owned_resume(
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


@router.post("/generate", tags=["Resume"], response_model=ResumeGenerateResponse)
async def generate_resume(
    req: ResumeGenerateRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> ResumeGenerateResponse:
    """Generate a tailored resume matching a Job Description session and selected lens."""
    effective_user_id = resolve_user_id(auth_user_id, req.user_id, db)
    logger.info(
        f"Resume generate request: user={effective_user_id}, session={req.jd_session_id}, "
        f"template={req.template}, auto_fit={req.auto_fit}"
    )
    try:
        result = await resume_service.generate_resume_for_jd(
            jd_session_id=req.jd_session_id,
            user_id=effective_user_id,
            db=db,
            lens=req.lens,
            template=req.template,
            top_experience_nodes=req.top_experience_nodes,
            top_projects=req.top_projects,
            auto_fit=req.auto_fit,
        )
        return ResumeGenerateResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Resume generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.post(
    "/{resume_id}/template", tags=["Resume"], response_model=ResumeDetailResponse
)
def switch_resume_template(
    resume_id: str,
    req: ResumeSwitchTemplateRequest,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> ResumeDetailResponse:
    """Re-render an existing resume with a different styling template."""
    _get_owned_resume(resume_id, db, auth_user_id)
    logger.info(
        f"Switch resume template request: id={resume_id}, template={req.template}, auto_fit={req.auto_fit}"
    )
    try:
        meta = resume_service.re_render_resume_template_with_meta(
            resume_id=resume_id,
            template=req.template,
            db=db,
            auto_fit=req.auto_fit,
        )
        return ResumeDetailResponse(**meta)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Switching resume template failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/{resume_id}", tags=["Resume"], response_model=ResumeDetailResponse)
def get_resume(
    resume_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> ResumeDetailResponse:
    """Retrieve the stored HTML content and metadata of a generated resume."""
    logger.info(f"Get resume request: id={resume_id}")
    record = _get_owned_resume(resume_id, db, auth_user_id)

    html = str(record.final_content)
    page_count = resume_service.inspect_page_count(html)
    return ResumeDetailResponse(
        resume_id=str(record.id),
        user_id=str(record.user_id),
        jd_session_id=str(record.jd_session_id) if record.jd_session_id else None,
        lens=record.lens,
        template=record.template or "modern",
        final_content=html,
        page_count=page_count,
        is_overflowing=bool(page_count is not None and page_count > 1),
        created_at=record.created_at.isoformat() if record.created_at else None,
    )


@router.get("/{resume_id}/pdf", tags=["Resume"])
def download_resume_pdf(
    resume_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> Response:
    """Render and download the generated resume as a PDF file."""
    logger.info(f"Download resume PDF request: id={resume_id}")
    record = _get_owned_resume(resume_id, db, auth_user_id)

    try:
        pdf_bytes = resume_service.render_pdf(str(record.final_content))
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="resume_{resume_id}.pdf"'
            },
        )
    except UnsafeURLError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Failed to generate PDF for resume {resume_id}: {e}")
        raise HTTPException(status_code=500, detail=f"PDF rendering error: {e}") from e


@router.post("/render-pdf", tags=["Resume"])
def render_custom_pdf(
    req: ResumeRenderPDFRequest,
    auth_user_id: AuthUserId,  # noqa: ARG001
) -> Response:
    """Directly render any HTML resume content into a PDF binary."""
    try:
        pdf_bytes = resume_service.render_pdf(req.html_content)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'inline; filename="resume.pdf"'},
        )
    except UnsafeURLError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error(f"Direct PDF render error: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e
