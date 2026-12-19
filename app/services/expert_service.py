"""
Multi-Field Industry Resume Expert Service.

Combines versioned YAML/JSON industry rubrics, Stage 1 deterministic checks
(page count, required sections, header links, template alignment, metric & cliché
density), and Stage 2 structured LLM domain auditing guarded by DiffService.
"""

from __future__ import annotations

import html as html_lib
import json
import os
import re
from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

import yaml
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import (
    ExperienceNode,
    JDSession,
    Project,
    Refraction,
    ResumeOutput,
    SkillsProfile,
    User,
)
from app.services.diff_service import diff_service
from app.services.llm_service import llm_service, parse_json_payload
from app.services.resume_service import _normalize_education_entries, resume_service

logger = get_logger(__name__)

RUBRICS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "core", "industry_rubrics"
)

VALID_SENIORITIES = frozenset({"junior", "mid", "senior", "staff", "executive"})

EXPERT_AUDIT_PROMPT = """You are an industry-specialized executive resume reviewer for **{industry_name}** (version {version}).
Target Seniority Level: **{seniority_level}**

Industry Standards & Evaluation Rubric:
{standards_block}

Domain Guidance:
{guidance}

Target Job Description Context:
{jd_context}

Stage 1 Deterministic Checks Summary:
{deterministic_summary}

Candidate Resume Profile:
- Headline: {headline}
- Summary: {summary}
- Education: {education_text}
- Skills: {skills_text}
- Experience Bullets (ONLY rewrite bullets from this exact list using their exact `node_id`):
{bullets_block}

Return a JSON object matching this exact structure (replace all example numbers with your genuine 1-100 evaluation):
{{
    "industry_score": 78,
    "sub_scores": {{
        "formatting_and_standards": 80,
        "impact_quantification": 82,
        "domain_vocabulary": 75,
        "seniority_calibration": 74
    }},
    "summary": "2-3 sentence assessment calibrated to {industry_name} at {seniority_level} level",
    "critical_issues": [
        "Specific red flag causing recruiter rejection in {industry_name}"
    ],
    "line_suggestions": [
        {{
            "node_id": "exact UUID from list above",
            "original_bullet": "exact original text",
            "suggested_rewrite": "stronger domain-calibrated bullet preserving EVERY metric, number, and technology verbatim without inventing new numbers or tools",
            "rationale": "why this rewrite improves {industry_name} alignment"
        }}
    ],
    "recommended_template": "{recommended_template}"
}}

STRICT ANTI-HALLUCINATION RULES:
1. All scores must be integers from 0 to 100.
2. In `line_suggestions`, ONLY reference `node_id` values present in the Experience Bullets list above.
3. Preserve EVERY metric, percentage, currency amount, and verified technology verbatim; NEVER invent metrics or technologies not in the original bullet or candidate skills.
4. Suggest up to 3 highest-impact bullet improvements.
"""


class PageRules(BaseModel):
    default_max_pages: int = 1
    seniority_page_overrides: dict[str, int] = Field(default_factory=dict)


class IndustryRubric(BaseModel):
    id: str
    name: str
    short_name: str
    version: str = "1.0"
    description: str = ""
    preferred_templates: list[str] = Field(default_factory=lambda: ["modern"])
    recommended_template: str = "modern"
    page_rules: PageRules = Field(default_factory=PageRules)
    required_sections: list[str] = Field(default_factory=list)
    recommended_sections: list[str] = Field(default_factory=list)
    required_links: list[str] = Field(default_factory=list)
    require_gpa_or_stats: bool = False
    min_metric_density: float = 0.4
    max_cliche_ratio: float = 0.25
    preferred_metric_patterns: list[str] = Field(default_factory=list)
    domain_keywords: list[str] = Field(default_factory=list)
    cliche_phrases: list[str] = Field(default_factory=list)
    standards: list[str] = Field(default_factory=list)
    auto_detect_signals: list[str] = Field(default_factory=list)
    llm_rubric_guidance: str = ""


@lru_cache(maxsize=1)
def load_industry_rubrics() -> dict[str, IndustryRubric]:
    """Load and validate all YAML/JSON industry rubrics from app/core/industry_rubrics/."""
    rubrics: dict[str, IndustryRubric] = {}
    if not os.path.isdir(RUBRICS_DIR):
        logger.warning(f"Industry rubrics directory missing: {RUBRICS_DIR}")
        return rubrics

    for fname in sorted(os.listdir(RUBRICS_DIR)):
        fpath = os.path.join(RUBRICS_DIR, fname)
        if not os.path.isfile(fpath):
            continue
        lower = fname.lower()
        try:
            with open(fpath, encoding="utf-8") as fh:
                if lower.endswith((".yaml", ".yml")):
                    raw = yaml.safe_load(fh)
                elif lower.endswith(".json"):
                    raw = json.load(fh)
                else:
                    continue
            if isinstance(raw, dict):
                rubric = IndustryRubric.model_validate(raw)
                rubrics[rubric.id] = rubric
        except Exception as exc:
            logger.error(f"Failed to load rubric '{fname}': {exc}")
    return rubrics


def _clamp_score(value: Any, default: int = 70) -> int:
    try:
        num = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(0, min(100, num))


class ExpertService:
    """Two-stage deterministic + DiffService-verified LLM industry resume auditor."""

    @staticmethod
    def list_fields() -> list[dict[str, Any]]:
        rubrics = load_industry_rubrics()
        return [
            {
                "id": r.id,
                "name": r.name,
                "short_name": r.short_name,
                "version": r.version,
                "description": r.description,
                "preferred_templates": r.preferred_templates,
                "recommended_template": r.recommended_template,
                "standards": r.standards,
                "required_sections": r.required_sections,
                "page_rules": r.page_rules.model_dump(),
            }
            for r in rubrics.values()
        ]

    @staticmethod
    def get_rubric(industry: str) -> IndustryRubric:
        rubrics = load_industry_rubrics()
        key = industry.strip().lower()
        if key not in rubrics:
            raise ValueError(
                f"Unsupported industry field: '{industry}'. Available: {', '.join(sorted(rubrics.keys()))}"
            )
        return rubrics[key]

    @staticmethod
    def detect_industry(
        user: User,
        jd_session: JDSession | None,
        nodes: list[ExperienceNode],
    ) -> str:
        """Infer the best industry rubric from active JD, headline, and experience nodes."""
        rubrics = load_industry_rubrics()
        if not rubrics:
            return "software_engineering"

        pi = dict(user.personal_info or {})
        parts: list[str] = []
        if jd_session is not None:
            parts.append(str(jd_session.jd_text or ""))
            parts.extend(str(k) for k in (jd_session.keywords or []))
            # Weight JD terms higher than historical profile text
            parts.append(str(jd_session.jd_text or ""))
        parts.append(str(pi.get("label") or ""))
        parts.append(str(user.summary or ""))
        for node in nodes[:12]:
            parts.append(str(node.role or ""))
            parts.extend(str(t) for t in (node.tags or []))

        haystack = " ".join(parts).lower()
        best_id = (
            "software_engineering"
            if "software_engineering" in rubrics
            else next(iter(rubrics))
        )
        best_score = 0

        for field_id, rubric in rubrics.items():
            score = 0
            for sig in rubric.auto_detect_signals:
                token = sig.strip().lower()
                if not token:
                    continue
                if re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", haystack):
                    score += 1
            if score > best_score:
                best_score = score
                best_id = field_id

        return best_id

    @staticmethod
    def _infer_template(resume: ResumeOutput) -> str:
        explicit = getattr(resume, "template", None)
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip().lower()
        html = str(resume.final_content or "")
        if "#1e3a8a" in html or "Executive Experience" in html:
            return "executive"
        if "Georgia" in html or "Times New Roman" in html:
            return "classic"
        if "SFMono-Regular" in html or "0.45in 0.5in" in html:
            return "minimal"
        return "modern"

    @staticmethod
    def _extract_html_bullets(html_content: str) -> list[str]:
        exp_match = re.search(
            r'<section[^>]+id=["\']experience["\'][^>]*>(.*?)</section>',
            html_content,
            re.IGNORECASE | re.DOTALL,
        )
        scope = exp_match.group(1) if exp_match else html_content
        items = re.findall(r"<li[^>]*>(.*?)</li>", scope, re.IGNORECASE | re.DOTALL)
        cleaned: list[str] = []
        for raw in items:
            text = html_lib.unescape(re.sub(r"<[^>]+>", " ", raw)).strip()
            text = re.sub(r"\s+", " ", text)
            if text:
                cleaned.append(text)
        return cleaned

    def _load_resume_context(
        self,
        resume_id: str,
        user_id: str,
        industry: str,
        seniority_level: str,
        jd_session_id: str | None,
        db: Session,
    ) -> dict[str, Any]:
        resume = db.query(ResumeOutput).filter(ResumeOutput.id == resume_id).first()
        if not resume:
            raise ValueError(f"Resume not found: {resume_id}")

        user = db.query(User).filter(User.id == resume.user_id).first()
        if not user:
            raise ValueError(f"User not found: {resume.user_id}")

        effective_jd_id = jd_session_id or (
            str(resume.jd_session_id)
            if getattr(resume, "jd_session_id", None)
            else None
        )
        jd_session: JDSession | None = None
        if effective_jd_id:
            jd_session = (
                db.query(JDSession).filter(JDSession.id == effective_jd_id).first()
            )

        nodes: list[ExperienceNode] = []
        if resume.experience_node_ids:
            fetched_nodes = (
                db.query(ExperienceNode)
                .filter(ExperienceNode.id.in_(resume.experience_node_ids))
                .all()
            )
            order_map = {
                str(nid): idx for idx, nid in enumerate(resume.experience_node_ids)
            }
            nodes = sorted(
                fetched_nodes, key=lambda n: order_map.get(str(n.id), len(order_map))
            )
        elif user_id:
            nodes = (
                db.query(ExperienceNode)
                .filter(ExperienceNode.user_id == user.id)
                .limit(10)
                .all()
            )

        refractions_map: dict[str, str] = {}
        active_lens = getattr(resume, "lens", None)
        if active_lens and nodes:
            node_ids = [n.id for n in nodes]
            refs = (
                db.query(Refraction)
                .filter(
                    Refraction.user_id == user.id,
                    Refraction.lens == active_lens,
                    Refraction.source_id.in_(node_ids),
                )
                .all()
            )
            refractions_map = {str(r.source_id): str(r.reframed_text) for r in refs}

        projects: list[Project] = []
        if resume.project_ids:
            projects = (
                db.query(Project).filter(Project.id.in_(resume.project_ids)).all()
            )
        skills = db.query(SkillsProfile).filter(SkillsProfile.user_id == user.id).all()

        norm_seniority = seniority_level.strip().lower()
        if norm_seniority not in VALID_SENIORITIES:
            norm_seniority = "mid"

        detected_industry = self.detect_industry(user, jd_session, nodes)
        chosen_industry = (
            detected_industry
            if industry.strip().lower() in ("", "auto")
            else industry.strip().lower()
        )
        rubric = self.get_rubric(chosen_industry)

        bullets: list[dict[str, str]] = []
        for node in nodes:
            nid = str(node.id)
            raw_text = str(node.raw_text)
            current_text = refractions_map.get(nid, raw_text)
            bullets.append(
                {
                    "node_id": nid,
                    "company": str(node.company),
                    "role": str(node.role),
                    "raw_text": raw_text,
                    "current_text": current_text,
                }
            )

        if not bullets and resume.final_content:
            for idx, txt in enumerate(
                self._extract_html_bullets(str(resume.final_content))
            ):
                bullets.append(
                    {
                        "node_id": f"html-bullet-{idx}",
                        "company": "Resume",
                        "role": "Experience",
                        "raw_text": txt,
                        "current_text": txt,
                    }
                )

        return {
            "resume": resume,
            "user": user,
            "jd_session": jd_session,
            "nodes": nodes,
            "projects": projects,
            "skills": skills,
            "bullets": bullets,
            "rubric": rubric,
            "detected_industry": detected_industry,
            "seniority_level": norm_seniority,
        }

    def run_deterministic_checks(
        self, context: dict[str, Any]
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Stage 1: Instant deterministic industry-standard verification checks."""
        resume: ResumeOutput = context["resume"]
        user: User = context["user"]
        projects: list[Project] = context["projects"]
        skills: list[SkillsProfile] = context["skills"]
        bullets: list[dict[str, str]] = context["bullets"]
        rubric: IndustryRubric = context["rubric"]
        seniority_level: str = context["seniority_level"]

        html_content = str(resume.final_content or "")
        current_template = self._infer_template(resume)
        page_count = resume_service.inspect_page_count(html_content)
        max_pages = rubric.page_rules.seniority_page_overrides.get(
            seniority_level, rubric.page_rules.default_max_pages
        )

        checks: list[dict[str, Any]] = []

        # 1. Page count vs. field standard
        if page_count is None:
            checks.append(
                {
                    "id": "page_count",
                    "label": "Page Length Norm",
                    "passed": True,
                    "severity": "info",
                    "detail": (
                        f"Page renderer unavailable locally; target limit for {rubric.short_name} "
                        f"({seniority_level}) is <= {max_pages} page(s)."
                    ),
                    "action_type": None,
                }
            )
        else:
            page_ok = page_count <= max_pages
            checks.append(
                {
                    "id": "page_count",
                    "label": "Page Length Norm",
                    "passed": page_ok,
                    "severity": "critical" if not page_ok else "info",
                    "detail": (
                        f"Compiled resume is {page_count} page(s), within {rubric.short_name} limit (<= {max_pages})."
                        if page_ok
                        else f"Resume spans {page_count} pages; {rubric.short_name} ({seniority_level}) expects <= {max_pages} page(s)."
                    ),
                    "action_type": None if page_ok else "auto_fit",
                }
            )

        # 2. Required sections check
        edu_entries = _normalize_education_entries(user)
        has_edu_html = bool(
            re.search(r'id=["\']education["\']', html_content, re.IGNORECASE)
        )
        has_exp = len(bullets) > 0 or bool(
            re.search(r'id=["\']experience["\']', html_content, re.IGNORECASE)
        )
        has_skills = len(skills) > 0 or bool(
            re.search(r'id=["\']skills["\']', html_content, re.IGNORECASE)
        )
        has_projects = len(projects) > 0 or bool(
            re.search(r'id=["\']projects["\']', html_content, re.IGNORECASE)
        )

        missing_sections: list[str] = []
        section_notes: list[str] = []
        for req_sec in rubric.required_sections:
            sec = req_sec.lower()
            if sec == "education":
                if not edu_entries:
                    missing_sections.append("Education (missing in Vault)")
                elif not has_edu_html:
                    missing_sections.append("Education (missing in compiled HTML)")
            elif sec == "experience" and not has_exp:
                missing_sections.append("Experience")
            elif sec == "skills" and not has_skills:
                missing_sections.append("Skills")
            elif sec == "projects" and not has_projects:
                missing_sections.append("Projects")

        if missing_sections:
            section_notes.append(
                f"Missing required section(s): {', '.join(missing_sections)}."
            )
        checks.append(
            {
                "id": "required_sections",
                "label": "Required Sections",
                "passed": len(missing_sections) == 0,
                "severity": "critical" if missing_sections else "info",
                "detail": (
                    f"All required sections present ({', '.join(rubric.required_sections)})."
                    if not missing_sections
                    else " ".join(section_notes)
                ),
                "action_type": "edit_vault" if missing_sections else None,
            }
        )

        # 3. Education GPA / stats prominence (e.g., Finance / IB)
        if rubric.require_gpa_or_stats:
            has_stats = any(bool(entry.get("stats")) for entry in edu_entries)
            checks.append(
                {
                    "id": "education_gpa",
                    "label": "Academic GPA / Honors",
                    "passed": has_stats,
                    "severity": "warning" if not has_stats else "info",
                    "detail": (
                        "Education includes GPA / honors stats expected for Finance & Consulting."
                        if has_stats
                        else "Add GPA or academic honors in Education for Finance / Consulting screening."
                    ),
                    "action_type": "edit_vault" if not has_stats else None,
                }
            )

        # 4. Required links (GitHub or Portfolio URL)
        pi = dict(user.personal_info or {})
        github_url = str(pi.get("github") or "").strip()
        portfolio_url = str(pi.get("portfolio") or pi.get("website") or "").strip()
        header_match = re.search(
            r"<header[^>]*>(.*?)</header>", html_content, re.IGNORECASE | re.DOTALL
        )
        header_text = header_match.group(1) if header_match else html_content
        has_github_in_html = (
            "github.com" in header_text.lower() or "GitHub" in header_text
        )
        has_portfolio_in_html = (
            bool(portfolio_url)
            or "Portfolio" in header_text
            or bool(
                re.search(
                    r"dribbble\.com|behance\.net|figma\.com|https?://",
                    header_text,
                    re.I,
                )
            )
        )

        for link_req in rubric.required_links:
            if link_req == "github_or_portfolio":
                ok = bool(github_url or portfolio_url or has_github_in_html)
                checks.append(
                    {
                        "id": "required_links",
                        "label": "GitHub / Portfolio Link",
                        "passed": ok,
                        "severity": "warning" if not ok else "info",
                        "detail": (
                            "Technical profile link (GitHub / Portfolio) detected in header."
                            if ok
                            else "Add a GitHub or portfolio URL to personal info for engineering/ML review."
                        ),
                        "action_type": "edit_vault" if not ok else None,
                    }
                )
            elif link_req == "portfolio":
                ok = bool(portfolio_url or github_url or has_portfolio_in_html)
                checks.append(
                    {
                        "id": "required_links",
                        "label": "Design Portfolio URL",
                        "passed": ok,
                        "severity": "critical" if not ok else "info",
                        "detail": (
                            "Portfolio link present in header."
                            if ok
                            else "Design / UX resumes require a clickable portfolio URL in the header."
                        ),
                        "action_type": "edit_vault" if not ok else None,
                    }
                )

        # 5. Template alignment
        template_ok = current_template in rubric.preferred_templates
        preferred_str = " / ".join(rubric.preferred_templates)
        checks.append(
            {
                "id": "template_alignment",
                "label": "Template Alignment",
                "passed": template_ok,
                "severity": "warning" if not template_ok else "info",
                "detail": (
                    f"Template '{current_template}' matches {rubric.short_name} conventions ({preferred_str})."
                    if template_ok
                    else f"Template '{current_template}' is atypical for {rubric.short_name}; recommend '{rubric.recommended_template}' ({preferred_str})."
                ),
                "action_type": None if template_ok else "switch_template",
            }
        )

        # 6. Metric density & domain metric formatting
        total_bullets = len(bullets)
        quantified_count = 0
        domain_metric_hits = 0
        for b in bullets:
            txt = b["current_text"]
            if diff_service.extract_metrics(txt):
                quantified_count += 1
            if rubric.preferred_metric_patterns and any(
                re.search(pat, txt, re.IGNORECASE)
                for pat in rubric.preferred_metric_patterns
            ):
                domain_metric_hits += 1

        metric_density = (
            round(quantified_count / total_bullets, 3) if total_bullets > 0 else 0.0
        )
        metric_ok = metric_density >= rubric.min_metric_density and (
            not rubric.preferred_metric_patterns or domain_metric_hits > 0
        )
        metric_pct = int(round(metric_density * 100))
        req_pct = int(round(rubric.min_metric_density * 100))
        metric_detail = (
            f"{quantified_count}/{total_bullets} bullets ({metric_pct}%) contain quantified outcomes "
            f"(target >= {req_pct}%)."
        )
        if rubric.preferred_metric_patterns and domain_metric_hits == 0:
            metric_detail += (
                " Missing field-specific deal/revenue symbols (e.g., $, %, bps)."
            )
        checks.append(
            {
                "id": "metric_density",
                "label": "Impact Quantification",
                "passed": metric_ok,
                "severity": "warning" if not metric_ok else "info",
                "detail": metric_detail,
                "action_type": None,
            }
        )

        # 7. Cliché & passive-verb density
        cliche_phrases = [p.lower() for p in rubric.cliche_phrases]
        cliche_hits = 0
        for b in bullets:
            lower_b = b["current_text"].lower()
            if any(phrase in lower_b for phrase in cliche_phrases):
                cliche_hits += 1

        cliche_ratio = (
            round(cliche_hits / total_bullets, 3) if total_bullets > 0 else 0.0
        )
        cliche_ok = cliche_ratio <= rubric.max_cliche_ratio
        cliche_pct = int(round(cliche_ratio * 100))
        checks.append(
            {
                "id": "cliche_density",
                "label": "Active Language & Zero Fluff",
                "passed": cliche_ok,
                "severity": "warning" if not cliche_ok else "info",
                "detail": (
                    f"{cliche_hits}/{total_bullets} bullets ({cliche_pct}%) contain passive/cliché phrasing."
                    if cliche_ok
                    else f"{cliche_hits}/{total_bullets} bullets ({cliche_pct}%) use passive openers or buzzwords (target <= {int(rubric.max_cliche_ratio * 100)}%)."
                ),
                "action_type": None,
            }
        )

        passed_checks = sum(1 for c in checks if c["passed"])
        metrics_summary = {
            "metric_density": metric_density,
            "cliche_ratio": cliche_ratio,
            "quantified_bullets": quantified_count,
            "total_bullets": total_bullets,
            "page_count": page_count,
            "max_pages": max_pages,
            "current_template": current_template,
            "passed_checks": passed_checks,
            "total_checks": len(checks),
        }
        return checks, metrics_summary

    def prepare_expert_context(
        self,
        resume_id: str,
        user_id: str,
        industry: str,
        seniority_level: str,
        jd_session_id: str | None,
        db: Session,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], str]:
        """Run Stage 1 deterministic checks and construct the Stage 2 LLM audit prompt."""
        ctx = self._load_resume_context(
            resume_id=resume_id,
            user_id=user_id,
            industry=industry,
            seniority_level=seniority_level,
            jd_session_id=jd_session_id,
            db=db,
        )
        checks, metrics_summary = self.run_deterministic_checks(ctx)

        rubric: IndustryRubric = ctx["rubric"]
        user: User = ctx["user"]
        jd_session: JDSession | None = ctx["jd_session"]
        bullets: list[dict[str, str]] = ctx["bullets"]
        skills: list[SkillsProfile] = ctx["skills"]

        pi = dict(user.personal_info or {})
        edu_entries = _normalize_education_entries(user)
        edu_str = (
            "; ".join(
                f"{e.get('degree', '')} @ {e.get('institution', '')} ({e.get('stats', '')})".strip()
                for e in edu_entries
            )
            if edu_entries
            else "None recorded"
        )
        skills_str = (
            ", ".join(str(s.skill_name) for s in skills[:30])
            if skills
            else "None recorded"
        )
        jd_context = (
            str(jd_session.jd_text)[:1500]
            if jd_session is not None
            else "General industry benchmark (no target JD attached)"
        )
        standards_block = "\n".join(f"- {s}" for s in rubric.standards)
        det_summary = "\n".join(
            f"- [{'PASS' if c['passed'] else 'FAIL'}] {c['label']}: {c['detail']}"
            for c in checks
        )
        bullets_block = (
            "\n".join(
                f"- node_id={b['node_id']} | {b['company']} ({b['role']}): {b['current_text']}"
                for b in bullets
            )
            or "- No experience bullets available."
        )

        prompt = EXPERT_AUDIT_PROMPT.format(
            industry_name=rubric.name,
            version=rubric.version,
            seniority_level=ctx["seniority_level"],
            standards_block=standards_block,
            guidance=rubric.llm_rubric_guidance.strip(),
            jd_context=jd_context,
            deterministic_summary=det_summary,
            headline=str(pi.get("label") or ""),
            summary=str(user.summary or ""),
            education_text=edu_str,
            skills_text=skills_str,
            bullets_block=bullets_block,
            recommended_template=rubric.recommended_template,
        )
        return ctx, checks, metrics_summary, prompt

    def finalize_review(
        self,
        raw_llm_payload: dict[str, Any],
        ctx: dict[str, Any],
        checks: list[dict[str, Any]],
        metrics_summary: dict[str, Any],
    ) -> dict[str, Any]:
        """Validate LLM audit output, enforce DiffService grounding on rewrites, and build actions."""
        rubric: IndustryRubric = ctx["rubric"]
        resume: ResumeOutput = ctx["resume"]
        skills: list[SkillsProfile] = ctx["skills"]
        bullets: list[dict[str, str]] = ctx["bullets"]
        user_skills = [str(s.skill_name) for s in skills if s.skill_name]

        bullets_by_id = {b["node_id"]: b for b in bullets}
        bullets_by_text = {b["current_text"].strip(): b for b in bullets}
        raw_by_text = {b["raw_text"].strip(): b for b in bullets}

        verified_suggestions: list[dict[str, Any]] = []
        seen_nodes: set[str] = set()
        for item in raw_llm_payload.get("line_suggestions") or []:
            if not isinstance(item, dict):
                continue
            nid = str(item.get("node_id") or "").strip()
            orig_hint = str(item.get("original_bullet") or "").strip()
            rewritten = str(item.get("suggested_rewrite") or "").strip()
            rationale = str(item.get("rationale") or "").strip()

            matched = bullets_by_id.get(nid)
            if matched is None and orig_hint:
                matched = bullets_by_text.get(orig_hint) or raw_by_text.get(orig_hint)
            if matched is None or not rewritten:
                continue
            # Only allow rewrites targeting real persisted ExperienceNode IDs
            if matched["node_id"].startswith("html-bullet-"):
                continue
            if matched["node_id"] in seen_nodes:
                continue

            canonical_orig = matched["current_text"].strip()
            if rewritten == canonical_orig:
                continue

            # Guardrail: verify zero fabricated metrics/tech & full metric preservation
            verification = diff_service.full_verify(
                matched["raw_text"], rewritten, user_skills=user_skills
            )
            if not verification.get("passed", False):
                logger.warning(
                    f"Filtered ungrounded expert rewrite for node {matched['node_id']}: "
                    f"facts={verification.get('facts')}"
                )
                continue

            seen_nodes.add(matched["node_id"])
            verified_suggestions.append(
                {
                    "node_id": matched["node_id"],
                    "company": matched["company"],
                    "role": matched["role"],
                    "original_bullet": canonical_orig,
                    "suggested_rewrite": rewritten,
                    "rationale": rationale
                    or f"Strengthens alignment with {rubric.short_name} standards.",
                    "verified": True,
                }
            )

        raw_sub = raw_llm_payload.get("sub_scores") or {}
        det_pass_ratio = round(
            (metrics_summary["passed_checks"] / max(metrics_summary["total_checks"], 1))
            * 100
        )
        metric_pct = int(round(metrics_summary["metric_density"] * 100))

        def _resolve_sub_score(key: str, fallback: int) -> int:
            raw_val = raw_sub.get(key)
            if raw_val is None:
                return fallback
            clamped = _clamp_score(raw_val, default=fallback)
            # Smaller local models occasionally emit 0 for unpopulated sub-scores; anchor to fallback when non-zero
            if clamped == 0 and fallback > 0:
                return fallback
            return clamped

        prelim_avg = _clamp_score(
            raw_llm_payload.get("industry_score"), default=det_pass_ratio
        )
        sub_scores = {
            "formatting_and_standards": _resolve_sub_score(
                "formatting_and_standards", det_pass_ratio
            ),
            "impact_quantification": _resolve_sub_score(
                "impact_quantification", metric_pct
            ),
            "domain_vocabulary": _resolve_sub_score("domain_vocabulary", prelim_avg),
            "seniority_calibration": _resolve_sub_score(
                "seniority_calibration", prelim_avg
            ),
        }
        avg_sub = round(sum(sub_scores.values()) / 4)
        raw_overall = _clamp_score(
            raw_llm_payload.get("industry_score"), default=avg_sub
        )
        industry_score = avg_sub if raw_overall == 0 and avg_sub > 0 else raw_overall

        rec_template = (
            str(
                raw_llm_payload.get("recommended_template")
                or rubric.recommended_template
            )
            .strip()
            .lower()
        )
        if rec_template not in ("modern", "classic", "minimal", "executive"):
            rec_template = rubric.recommended_template

        actions: list[dict[str, Any]] = []
        current_template = metrics_summary["current_template"]
        if current_template not in rubric.preferred_templates:
            target_tpl = rubric.recommended_template
            actions.append(
                {
                    "action_type": "switch_template",
                    "label": f"Switch to {target_tpl.title()} Template",
                    "description": f"{rubric.name} prefers {' / '.join(rubric.preferred_templates)} styling.",
                    "template": target_tpl,
                }
            )

        page_count = metrics_summary["page_count"]
        max_pages = metrics_summary["max_pages"]
        if page_count is not None and page_count > max_pages:
            actions.append(
                {
                    "action_type": "auto_fit",
                    "label": f"Auto-Fit to {max_pages} Page",
                    "description": f"Trim overflow ({page_count} pages) to meet {rubric.short_name} norm.",
                    "template": current_template,
                }
            )

        for sug in verified_suggestions:
            actions.append(
                {
                    "action_type": "apply_rewrite",
                    "label": f"Apply Rewrite ({sug['company']})",
                    "description": sug["rationale"],
                    "node_id": sug["node_id"],
                    "suggested_rewrite": sug["suggested_rewrite"],
                }
            )

        critical_issues = [
            str(issue).strip()
            for issue in (raw_llm_payload.get("critical_issues") or [])
            if str(issue).strip()
        ]
        for chk in checks:
            if not chk["passed"] and chk["severity"] == "critical":
                if chk["detail"] not in critical_issues:
                    critical_issues.insert(0, chk["detail"])

        return {
            "resume_id": str(resume.id),
            "industry": rubric.id,
            "industry_name": rubric.name,
            "detected_industry": ctx["detected_industry"],
            "seniority_level": ctx["seniority_level"],
            "industry_score": industry_score,
            "sub_scores": sub_scores,
            "summary": str(raw_llm_payload.get("summary") or "").strip()
            or f"Evaluated against {rubric.name} ({ctx['seniority_level']}) standards.",
            "deterministic_checks": checks,
            "metrics_summary": metrics_summary,
            "critical_issues": critical_issues,
            "line_suggestions": verified_suggestions,
            "recommended_template": rec_template,
            "recommended_actions": actions,
        }

    async def review_resume(
        self,
        resume_id: str,
        user_id: str,
        db: Session,
        industry: str = "auto",
        seniority_level: str = "mid",
        jd_session_id: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Run Stage 1 deterministic checks and Stage 2 DiffService-verified LLM audit."""
        ctx, checks, metrics_summary, prompt = self.prepare_expert_context(
            resume_id=resume_id,
            user_id=user_id,
            industry=industry,
            seniority_level=seniority_level,
            jd_session_id=jd_session_id,
            db=db,
        )
        rubric: IndustryRubric = ctx["rubric"]
        raw_payload = await llm_service.generate_json(
            prompt=prompt,
            model=model,
            system_prompt=(
                f"You are an expert hiring bar-raiser in {rubric.name}. "
                "Never fabricate metrics or technologies not grounded in the candidate's experience."
            ),
            temperature=0.25,
        )
        return self.finalize_review(raw_payload, ctx, checks, metrics_summary)

    def stream_review_raw(
        self,
        prompt: str,
        industry_name: str,
        model: str | None = None,
    ) -> AsyncIterator[str]:
        return llm_service.stream_generate(
            prompt=prompt,
            model=model,
            system_prompt=(
                f"You are an expert hiring bar-raiser in {industry_name}. "
                "Never fabricate metrics or technologies not grounded in the candidate's experience."
                "\n\nRespond ONLY with valid JSON. No markdown, no explanation."
            ),
            temperature=0.25,
            response_format={"type": "json_object"},
        )

    @staticmethod
    def parse_json(raw: str) -> dict[str, Any]:
        return parse_json_payload(raw)


expert_service = ExpertService()
