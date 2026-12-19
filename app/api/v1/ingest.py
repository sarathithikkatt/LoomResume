from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.llm_context import LLMRequestConfig, get_llm_config
from app.core.logging import get_logger
from app.core.security import get_current_user_id
from app.db.models import ExperienceNode, Project, Refraction, SkillsProfile, User
from app.schemas.schemas import (
    CommitProfileResponse,
    ExperienceNodeCreate,
    ExperienceNodeUpdate,
    ParsedProfileSchema,
    ProjectCreate,
    ProjectUpdate,
    SkillCreate,
    UserProfileUpdate,
)
from app.scripts.ingest import (
    DEFAULT_PROFILE_PATH,
    clear_user_data,
    ingest_experience,
    ingest_projects,
    ingest_skills,
    run_ingestion,
)
from app.services.embedding_service import embedding_service
from app.services.resume_parser_service import resume_parser_service

logger = get_logger(__name__)

router = APIRouter()

DBSession = Annotated[Session, Depends(get_db)]
AuthUserId = Annotated[str | None, Depends(get_current_user_id)]
LLMConfigDep = Annotated[LLMRequestConfig, Depends(get_llm_config)]


def _resolve_vault_user(db: Session, auth_user_id: str | None) -> User | None:
    if auth_user_id:
        return db.query(User).filter(User.id == auth_user_id).first()
    return db.query(User).first()


class IngestRequest(BaseModel):
    profile_path: str | None = None


class IngestResponse(BaseModel):
    status: str
    summary: dict[str, Any]


@router.post("/", tags=["Ingest"], response_model=IngestResponse)
async def ingest(
    auth_user_id: AuthUserId,  # noqa: ARG001
    req: IngestRequest | None = None,
) -> IngestResponse:
    """Trigger the master profile ingestion pipeline."""
    path = req.profile_path if req and req.profile_path else DEFAULT_PROFILE_PATH
    logger.info(f"Ingest endpoint triggered with path={path}")
    try:
        summary = run_ingestion(path)
        return IngestResponse(status="success", summary=summary)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"Profile not found: {path}") from e
    except Exception as e:
        logger.error(f"Ingest endpoint failed: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e


@router.get("/vault", tags=["Ingest"])
def get_vault(db: DBSession, auth_user_id: AuthUserId) -> dict[str, Any]:
    """Retrieve all current vault data: user profile, experience nodes, projects, and skills."""
    user = _resolve_vault_user(db, auth_user_id)
    if not user:
        return {"user": None, "nodes": [], "projects": [], "skills": []}

    nodes = db.query(ExperienceNode).filter(ExperienceNode.user_id == user.id).all()
    projects = db.query(Project).filter(Project.user_id == user.id).all()
    skills = db.query(SkillsProfile).filter(SkillsProfile.user_id == user.id).all()

    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "personal_info": user.personal_info,
            "summary": user.summary,
            "education": user.education,
        },
        "nodes": [
            {
                "id": str(n.id),
                "company": n.company,
                "role": n.role,
                "duration": n.duration,
                "raw_text": n.raw_text,
                "tags": n.tags or [],
            }
            for n in nodes
        ],
        "projects": [
            {
                "id": str(p.id),
                "name": p.name,
                "description": p.description,
                "tags": p.tags or [],
            }
            for p in projects
        ],
        "skills": [
            {
                "id": str(s.id),
                "skill_name": s.skill_name,
                "category": s.category,
            }
            for s in skills
        ],
    }


# ── Experience Node CRUD Endpoints ──────────────────────────────────


@router.post("/nodes", tags=["Vault Editor"])
def create_experience_node(
    req: ExperienceNodeCreate,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, Any]:
    """Create a new experience achievement bullet and automatically generate its dense vector embedding."""
    user = _resolve_vault_user(db, auth_user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User profile not initialized")

    emb = embedding_service.embed_text(req.raw_text)
    node = ExperienceNode(
        user_id=user.id,
        company=req.company,
        role=req.role,
        duration=req.duration,
        raw_text=req.raw_text,
        tags=req.tags,
        embedding=str(emb) if emb else None,
    )
    db.add(node)
    db.commit()
    db.refresh(node)

    return {
        "id": str(node.id),
        "company": node.company,
        "role": node.role,
        "duration": node.duration,
        "raw_text": node.raw_text,
        "tags": node.tags or [],
    }


@router.put("/nodes/{node_id}", tags=["Vault Editor"])
def update_experience_node(
    node_id: str,
    req: ExperienceNodeUpdate,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, Any]:
    """Update an existing experience node, refreshing embedding & invalidating refractions if text changed."""
    node = db.query(ExperienceNode).filter(ExperienceNode.id == node_id).first()
    if not node:
        raise HTTPException(
            status_code=404, detail=f"Experience node not found: {node_id}"
        )
    if auth_user_id and str(node.user_id) != auth_user_id:
        raise HTTPException(status_code=403, detail="Not authorized to edit this node")

    if req.company is not None:
        node.company = req.company
    if req.role is not None:
        node.role = req.role
    if req.duration is not None:
        node.duration = req.duration
    if req.tags is not None:
        node.tags = req.tags
    if req.raw_text is not None and req.raw_text != node.raw_text:
        node.raw_text = req.raw_text
        emb = embedding_service.embed_text(req.raw_text)
        if emb:
            node.embedding = str(emb)
        db.query(Refraction).filter(Refraction.source_id == node.id).delete(
            synchronize_session=False
        )

    db.commit()
    db.refresh(node)

    return {
        "id": str(node.id),
        "company": node.company,
        "role": node.role,
        "duration": node.duration,
        "raw_text": node.raw_text,
        "tags": node.tags or [],
    }


@router.delete("/nodes/{node_id}", tags=["Vault Editor"])
def delete_experience_node(
    node_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, str]:
    """Delete an experience node from the vault and cascade-delete cached refractions."""
    node = db.query(ExperienceNode).filter(ExperienceNode.id == node_id).first()
    if not node:
        raise HTTPException(
            status_code=404, detail=f"Experience node not found: {node_id}"
        )
    if auth_user_id and str(node.user_id) != auth_user_id:
        raise HTTPException(
            status_code=403, detail="Not authorized to delete this node"
        )

    db.query(Refraction).filter(Refraction.source_id == node.id).delete(
        synchronize_session=False
    )
    db.delete(node)
    db.commit()
    return {"status": "deleted", "id": node_id}


# ── Skills Profile CRUD Endpoints ───────────────────────────────────


@router.post("/skills", tags=["Vault Editor"])
def create_skill(
    req: SkillCreate,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, Any]:
    """Add a new technical or functional skill to the candidate profile."""
    user = _resolve_vault_user(db, auth_user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User profile not initialized")

    skill = SkillsProfile(
        user_id=user.id,
        skill_name=req.skill_name.strip(),
        category=req.category or "Technical Skills",
    )
    db.add(skill)
    db.commit()
    db.refresh(skill)

    return {
        "id": str(skill.id),
        "skill_name": skill.skill_name,
        "category": skill.category,
    }


@router.delete("/skills/{skill_id}", tags=["Vault Editor"])
def delete_skill(
    skill_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, str]:
    """Remove a skill from the candidate profile."""
    skill = db.query(SkillsProfile).filter(SkillsProfile.id == skill_id).first()
    if not skill:
        raise HTTPException(status_code=404, detail=f"Skill not found: {skill_id}")
    if auth_user_id and str(skill.user_id) != auth_user_id:
        raise HTTPException(
            status_code=403, detail="Not authorized to delete this skill"
        )

    db.delete(skill)
    db.commit()
    return {"status": "deleted", "id": skill_id}


# ── Projects CRUD Endpoints ─────────────────────────────────────────


@router.post("/projects", tags=["Vault Editor"])
def create_project(
    req: ProjectCreate,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, Any]:
    """Create a new project in the vault with dense vector embedding."""
    user = _resolve_vault_user(db, auth_user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User profile not initialized")

    emb = embedding_service.embed_text(req.description)
    project = Project(
        user_id=user.id,
        name=req.name,
        description=req.description,
        tags=req.tags,
        embedding=str(emb) if emb else None,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    return {
        "id": str(project.id),
        "name": project.name,
        "description": project.description,
        "tags": project.tags or [],
    }


@router.put("/projects/{project_id}", tags=["Vault Editor"])
def update_project(
    project_id: str,
    req: ProjectUpdate,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, Any]:
    """Update an existing project and refresh its vector embedding if description changed."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
    if auth_user_id and str(project.user_id) != auth_user_id:
        raise HTTPException(
            status_code=403, detail="Not authorized to edit this project"
        )

    if req.name is not None:
        project.name = req.name
    if req.tags is not None:
        project.tags = req.tags
    if req.description is not None and req.description != project.description:
        project.description = req.description
        emb = embedding_service.embed_text(req.description)
        if emb:
            project.embedding = str(emb)

    db.commit()
    db.refresh(project)

    return {
        "id": str(project.id),
        "name": project.name,
        "description": project.description,
        "tags": project.tags or [],
    }


@router.delete("/projects/{project_id}", tags=["Vault Editor"])
def delete_project(
    project_id: str,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, str]:
    """Delete a project from the vault."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
    if auth_user_id and str(project.user_id) != auth_user_id:
        raise HTTPException(
            status_code=403, detail="Not authorized to delete this project"
        )

    db.delete(project)
    db.commit()
    return {"status": "deleted", "id": project_id}


# ── User Profile / Summary Update ───────────────────────────────────


@router.put("/profile", tags=["Vault Editor"])
def update_profile(
    req: UserProfileUpdate,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> dict[str, Any]:
    """Update candidate personal info and master career summary."""
    user = _resolve_vault_user(db, auth_user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User profile not initialized")

    if req.summary is not None:
        user.summary = req.summary
    if "education" in req.model_fields_set:
        user.education = req.education

    info = dict(user.personal_info or {})
    if req.name is not None:
        info["name"] = req.name
    if req.label is not None:
        info["label"] = req.label
    if req.phone is not None:
        info["phone"] = req.phone
    if req.location is not None:
        info["location"] = req.location
    if req.linkedin is not None:
        info["linkedin"] = req.linkedin
    if req.github is not None:
        info["github"] = req.github

    user.personal_info = info
    db.commit()
    db.refresh(user)

    return {
        "id": str(user.id),
        "email": user.email,
        "personal_info": user.personal_info,
        "summary": user.summary,
        "education": user.education,
    }


# ── Resume Importer Endpoints ───────────────────────────────────────


@router.post("/parse-resume", tags=["Ingest"], response_model=ParsedProfileSchema)
async def parse_resume(
    auth_user_id: AuthUserId,  # noqa: ARG001
    llm_config: LLMConfigDep,
    file: Annotated[UploadFile, File(...)],
) -> ParsedProfileSchema:
    """
    Parse an uploaded PDF or DOCX resume into a structured profile draft
    without immediately overwriting the database.
    """
    return await resume_parser_service.parse_upload(file, model=llm_config.model)


@router.post("/commit-profile", tags=["Ingest"], response_model=CommitProfileResponse)
def commit_profile(
    profile: ParsedProfileSchema,
    db: DBSession,
    auth_user_id: AuthUserId,
) -> CommitProfileResponse:
    """
    Idempotently persist a user-reviewed ParsedProfileSchema draft into the Vault
    and batch-generate vector embeddings.
    """
    profile_dict = profile.model_dump()
    personal_info = profile_dict.get("personal_info", {})
    email = str(personal_info.get("email") or "").strip()

    user: User | None = None
    if auth_user_id:
        user = db.query(User).filter(User.id == auth_user_id).first()
    elif email:
        user = db.query(User).filter(User.email == email).first()

    if user is None:
        existing_default = db.query(User).first() if not email else None
        if existing_default is not None:
            user = existing_default
        elif email:
            user = User(
                email=email,
                personal_info=personal_info,
                summary=profile.summary,
            )
            db.add(user)
            db.flush()
        else:
            raise HTTPException(
                status_code=400,
                detail="personal_info.email is required when creating a new profile.",
            )

    # Preserve existing email if draft omitted one
    if not email:
        personal_info["email"] = str(user.email)
    user.personal_info = personal_info
    user.summary = profile.summary
    user.education = profile_dict.get("education")
    db.flush()

    clear_user_data(db, user.id)
    exp_count = ingest_experience(db, user.id, profile_dict.get("experience", []))
    proj_count = ingest_projects(db, user.id, profile_dict.get("projects", []))
    skill_count = ingest_skills(db, user.id, profile_dict.get("skills", {}))

    db.commit()

    return CommitProfileResponse(
        status="committed",
        user_id=str(user.id),
        user_email=str(user.email),
        created={
            "experience_nodes": exp_count,
            "projects": proj_count,
            "skills": skill_count,
        },
        embeddings_enabled=embedding_service.available,
    )
