from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    chat_id: str = "default"
    message: str
    model: str | None = (
        None  # LiteLLM model string; defaults to settings.LLM_DEFAULT_MODEL
    )
    system_prompt: str | None = None
    temperature: float = 0.7


class ChatResponse(BaseModel):
    response: str


# ── JD Schemas ──────────────────────────────────────────────────────


class JDAnalyzeRequest(BaseModel):
    jd_text: str
    user_email: str | None = None
    model: str | None = None


class JDAnalyzeResponse(BaseModel):
    session_id: str
    keywords: list[str]
    role_level: str
    technologies: list[str]


class JDScoreResponse(BaseModel):
    overall_score: float
    semantic_score: float
    keyword_score: float
    present_keywords: list[str]
    missing_keywords: list[str]
    top_matches: list[dict[str, Any]]


class JDMatchResponse(BaseModel):
    matches: list[dict[str, Any]]


# ── Resume Schemas ──────────────────────────────────────────────────


class ResumeGenerateRequest(BaseModel):
    jd_session_id: str
    user_id: str | None = None
    lens: str | None = None
    template: str = "modern"
    top_experience_nodes: int = 6
    top_projects: int = 3
    auto_fit: bool = False


class ResumeGenerateResponse(BaseModel):
    resume_id: str
    user_id: str
    jd_session_id: str | None = None
    lens: str | None = None
    template: str = "modern"
    nodes_count: int
    projects_count: int
    final_content: str
    page_count: int | None = None
    is_overflowing: bool = False
    created_at: str | None = None


class ResumeSwitchTemplateRequest(BaseModel):
    template: str = "modern"
    auto_fit: bool = False


class ResumeDetailResponse(BaseModel):
    resume_id: str
    user_id: str
    jd_session_id: str | None = None
    lens: str | None = None
    template: str = "modern"
    final_content: str
    page_count: int | None = None
    is_overflowing: bool = False
    created_at: str | None = None


class ResumeRenderPDFRequest(BaseModel):
    html_content: str


# ── Vault CRUD Schemas ──────────────────────────────────────────────


class ExperienceNodeCreate(BaseModel):
    company: str
    role: str
    duration: str | None = None
    raw_text: str
    tags: list[str] = []


class ExperienceNodeUpdate(BaseModel):
    company: str | None = None
    role: str | None = None
    duration: str | None = None
    raw_text: str | None = None
    tags: list[str] | None = None


class SkillCreate(BaseModel):
    skill_name: str
    category: str | None = "Technical Skills"


class ProjectCreate(BaseModel):
    name: str
    description: str
    tags: list[str] = []


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    tags: list[str] | None = None


class UserProfileUpdate(BaseModel):
    name: str | None = None
    label: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin: str | None = None
    github: str | None = None
    summary: str | None = None
    education: dict[str, Any] | list[dict[str, Any]] | None = None


# ── Agent Schemas ───────────────────────────────────────────────────


class GapProjectRequest(BaseModel):
    jd_session_id: str
    user_id: str | None = None
    model: str | None = None


class GapProjectResponse(BaseModel):
    jd_session_id: str
    user_id: str
    targeted_gaps: list[str]
    project_blueprint: dict[str, Any]


class MockInterviewRequest(BaseModel):
    jd_session_id: str
    user_id: str | None = None
    model: str | None = None


class MockInterviewResponse(BaseModel):
    jd_session_id: str
    target_skills: list[str]
    interview_questions: list[dict[str, Any]]


# ── Resume Importer Schemas ─────────────────────────────────────────


class ParsedPersonalInfo(BaseModel):
    name: str = ""
    label: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""


class ParsedExperienceBullet(BaseModel):
    text: str
    tags: list[str] = Field(default_factory=list)


class ParsedExperienceEntry(BaseModel):
    company: str
    role: str
    duration: str = ""
    bullets: list[ParsedExperienceBullet] = Field(default_factory=list)


class ParsedProjectEntry(BaseModel):
    name: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class ParsedProfileSchema(BaseModel):
    personal_info: ParsedPersonalInfo = Field(default_factory=ParsedPersonalInfo)
    summary: str = ""
    experience: list[ParsedExperienceEntry] = Field(default_factory=list)
    projects: list[ParsedProjectEntry] = Field(default_factory=list)
    skills: dict[str, list[str]] = Field(default_factory=dict)
    education: dict[str, Any] | list[dict[str, Any]] | None = None


class CommitProfileResponse(BaseModel):
    status: str
    user_id: str
    user_email: str
    created: dict[str, int]
    embeddings_enabled: bool


# ── Industry Expert Schemas ─────────────────────────────────────────


class IndustryFieldSummary(BaseModel):
    id: str
    name: str
    short_name: str
    version: str
    description: str
    preferred_templates: list[str]
    recommended_template: str
    standards: list[str]
    required_sections: list[str]
    page_rules: dict[str, Any]


class IndustryFieldsResponse(BaseModel):
    fields: list[IndustryFieldSummary]


class ExpertReviewRequest(BaseModel):
    resume_id: str
    industry: str = "auto"
    seniority_level: str = "mid"
    jd_session_id: str | None = None
    user_id: str | None = None
    model: str | None = None


class DeterministicCheckItem(BaseModel):
    id: str
    label: str
    passed: bool
    severity: str = "warning"
    detail: str
    action_type: str | None = None


class ExpertLineSuggestion(BaseModel):
    node_id: str
    company: str = ""
    role: str = ""
    original_bullet: str
    suggested_rewrite: str
    rationale: str
    verified: bool = True


class ExpertAction(BaseModel):
    action_type: str
    label: str
    description: str = ""
    template: str | None = None
    node_id: str | None = None
    suggested_rewrite: str | None = None


class ExpertReviewSubScores(BaseModel):
    formatting_and_standards: int = Field(ge=0, le=100)
    impact_quantification: int = Field(ge=0, le=100)
    domain_vocabulary: int = Field(ge=0, le=100)
    seniority_calibration: int = Field(ge=0, le=100)


class ExpertReviewResponse(BaseModel):
    resume_id: str
    industry: str
    industry_name: str
    detected_industry: str
    seniority_level: str
    industry_score: int = Field(ge=0, le=100)
    sub_scores: ExpertReviewSubScores
    summary: str
    deterministic_checks: list[DeterministicCheckItem]
    metrics_summary: dict[str, Any]
    critical_issues: list[str]
    line_suggestions: list[ExpertLineSuggestion]
    recommended_template: str
    recommended_actions: list[ExpertAction]
