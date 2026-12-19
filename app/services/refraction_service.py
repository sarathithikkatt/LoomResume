"""
Role Refraction engine with anti-hallucination guardrails.

Reframes experience narratives through different "lenses" (platform, infrastructure,
leadership, business_impact, data_engineering, security) while ensuring factual accuracy
via diff verification and structured retry feedback.
"""

import re
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import ExperienceNode, JDSession, Refraction, SkillsProfile
from app.services.diff_service import diff_service
from app.services.embedding_service import embedding_service
from app.services.llm_service import llm_service

logger = get_logger(__name__)

# ── Lens Prompts ────────────────────────────────────────────────────

LENS_PROMPTS = {
    "platform": (
        "You are reframing a work experience bullet point through a PLATFORM ENGINEERING lens. "
        "Emphasize: scalability, system design, API architecture, infrastructure as code, "
        "developer experience, and platform reliability. "
    ),
    "infrastructure": (
        "You are reframing a work experience bullet point through an INFRASTRUCTURE lens. "
        "Emphasize: cloud architecture, deployment pipelines, monitoring, SRE practices, "
        "cost optimization, and operational excellence. "
    ),
    "leadership": (
        "You are reframing a work experience bullet point through a LEADERSHIP lens. "
        "Emphasize: team management, mentorship, cross-functional collaboration, "
        "decision-making, stakeholder communication, and strategic impact. "
    ),
    "business_impact": (
        "You are reframing a work experience bullet point through a BUSINESS IMPACT lens. "
        "Emphasize: revenue impact, cost savings, user growth, efficiency gains, "
        "market positioning, and measurable business outcomes. "
    ),
    "data_engineering": (
        "You are reframing a work experience bullet point through a DATA ENGINEERING lens. "
        "Emphasize: data pipelines, ETL/ELT, data modeling, analytics infrastructure, "
        "data quality, and data-driven decision making. "
    ),
    "security": (
        "You are reframing a work experience bullet point through a SECURITY lens. "
        "Emphasize: security architecture, compliance, threat modeling, access control, "
        "vulnerability management, and security best practices. "
    ),
}

REFRACTION_PROMPT = """{lens_prompt}

CRITICAL RULES:
1. PRESERVE all factual information verbatim: keep ALL numbers, percentages, currencies, multipliers, and scale units in their EXACT original formatting (e.g., keep '500K+' as '500K+', '40%' as '40%'; do NOT convert '50%' to 'half' or '500,000' to '500K')
2. PRESERVE company names, technology names, and dates
3. Do NOT invent new metrics, numbers, achievements, or technologies not present in the original
4. Do NOT drop any key achievements or numbers from the original
5. Reframe the NARRATIVE perspective, not the FACTS
6. Keep approximately the same length as the original

Original text:
---
{original_text}
---

Reframed text (respond with ONLY the reframed bullet point, no explanation):"""

MAX_RETRIES = 2


class RefractionService:
    """Reframes experience narratives through different lenses with anti-hallucination checks."""

    @staticmethod
    def _clean_reframed_text(raw: str) -> str:
        """Strip conversational LLM preambles and redundant leading bullet markers."""
        text = raw.strip()
        text = re.sub(
            r"^(?:here\s+is\s+(?:the\s+)?reframed\s+(?:bullet(?:\s+point)?|text)\s*:?\s*|reframed\s+(?:bullet(?:\s+point)?|text)\s*:?\s*)",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip()
        text = re.sub(r"^(?:[•\-\*]\s+)+", "", text).strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
            text = text[1:-1].strip()
        return text

    @staticmethod
    def _build_retry_feedback(attempt: int, verification: dict[str, Any]) -> str:
        facts = verification.get("facts", {})
        truncation = verification.get("truncation", {})
        lines = [
            f"\n\nRETRY {attempt}/{MAX_RETRIES}: Your previous attempt failed verification. "
            "Fix every issue listed below:"
        ]
        if facts.get("dropped_metrics"):
            lines.append(
                f"- Dropped metrics (MUST restore verbatim): {facts['dropped_metrics']}"
            )
        if facts.get("dropped_techs"):
            lines.append(
                f"- Dropped technologies (MUST preserve): {facts['dropped_techs']}"
            )
        if facts.get("fabricated_metrics"):
            lines.append(
                f"- Fabricated metrics (REMOVE, not in original): {facts['fabricated_metrics']}"
            )
        if facts.get("fabricated_tech"):
            lines.append(
                f"- Fabricated technologies (REMOVE, not in original or verified skills): {facts['fabricated_tech']}"
            )
        if truncation.get("is_truncated"):
            lines.append(
                "- Output was truncated or incomplete. Keep full length and end cleanly with punctuation."
            )
        return "\n".join(lines)

    async def refract(
        self,
        experience_node_id: str,
        lens: str,
        user_id: str,
        db: Session,
        model: str | None = None,
        on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> dict[str, Any]:
        """
        Refract a single experience node through a specified lens.

        Args:
            experience_node_id: UUID of the ExperienceNode
            lens: One of the supported lenses (platform, infrastructure, etc.)
            user_id: UUID of the user
            db: Database session
            model: Optional LLM model string

        Returns:
            Dict with refracted text, diff analysis, verification details, and fallback status
        """
        lens = lens.lower().strip()
        if lens not in LENS_PROMPTS:
            raise ValueError(
                f"Unsupported lens: '{lens}'. Supported: {', '.join(LENS_PROMPTS.keys())}"
            )

        node = (
            db.query(ExperienceNode)
            .filter(
                ExperienceNode.id == experience_node_id,
                ExperienceNode.user_id == user_id,
            )
            .first()
        )
        if not node:
            raise ValueError(f"ExperienceNode not found: {experience_node_id}")

        original_text = str(node.raw_text)

        skill_rows = (
            db.query(SkillsProfile.skill_name)
            .filter(SkillsProfile.user_id == user_id)
            .all()
        )
        user_skills = [str(row[0]) for row in skill_rows if row[0]]

        verification: dict[str, Any] = {}
        reframed_text = original_text
        attempts_used = 0
        previous_verification: dict[str, Any] | None = None

        for attempt in range(MAX_RETRIES + 1):
            attempts_used = attempt + 1
            if on_progress is not None:
                await on_progress(
                    {
                        "node_id": str(experience_node_id),
                        "attempt": attempts_used,
                        "max_attempts": MAX_RETRIES + 1,
                        "status": "retrying" if attempt > 0 else "generating",
                    }
                )
            prompt = REFRACTION_PROMPT.format(
                lens_prompt=LENS_PROMPTS[lens],
                original_text=original_text,
            )

            if attempt > 0 and previous_verification is not None:
                prompt += self._build_retry_feedback(attempt, previous_verification)

            raw_reframed = await llm_service.generate(
                prompt=prompt,
                model=model,
                temperature=round(0.50 - (attempt * 0.15), 2),
            )
            reframed_text = self._clean_reframed_text(raw_reframed)

            verification = diff_service.full_verify(
                original_text, reframed_text, user_skills=user_skills
            )

            if verification["passed"]:
                logger.info(
                    f"Refraction passed on attempt {attempts_used}: "
                    f"similarity={verification['diff']['similarity_ratio']}"
                )
                break

            previous_verification = verification
            logger.warning(
                f"Refraction attempt {attempts_used} failed verification: "
                f"dropped_metrics={verification['facts']['dropped_metrics']}, "
                f"fabricated_metrics={verification['facts']['fabricated_metrics']}, "
                f"fabricated_tech={verification['facts']['fabricated_tech']}, "
                f"truncated={verification['truncation']['is_truncated']}"
            )

        # If all retries exhausted and verification still failed, do NOT persist hallucinated text
        if not verification.get("passed", False):
            reason = self._format_fallback_reason(verification)
            logger.warning(
                f"Refraction fell back to raw_text for node {experience_node_id}: {reason}"
            )
            return {
                "refraction_id": None,
                "source_id": str(experience_node_id),
                "lens": lens,
                "original_text": original_text,
                "reframed_text": original_text,
                "verification": verification,
                "attempts": attempts_used,
                "used_fallback": True,
                "fallback_reason": reason,
            }

        emb = embedding_service.embed_text(reframed_text)

        existing = (
            db.query(Refraction)
            .filter(
                Refraction.source_id == experience_node_id,
                Refraction.lens == lens,
            )
            .first()
        )

        if existing:
            existing.reframed_text = reframed_text
            existing.embedding = str(emb) if emb else None
            refraction = existing
        else:
            refraction = Refraction(
                source_id=experience_node_id,
                source_type="experience_node",
                user_id=user_id,
                lens=lens,
                reframed_text=reframed_text,
                embedding=str(emb) if emb else None,
            )
            db.add(refraction)

        db.flush()

        result: dict[str, Any] = {
            "refraction_id": str(refraction.id),
            "source_id": str(experience_node_id),
            "lens": lens,
            "original_text": original_text,
            "reframed_text": reframed_text,
            "verification": verification,
            "attempts": attempts_used,
            "used_fallback": False,
            "fallback_reason": None,
        }

        db.commit()
        return result

    @staticmethod
    def _format_fallback_reason(verification: dict[str, Any]) -> str:
        facts = verification.get("facts", {})
        truncation = verification.get("truncation", {})
        reasons: list[str] = []
        if facts.get("dropped_metrics"):
            reasons.append(f"dropped metrics: {', '.join(facts['dropped_metrics'])}")
        if facts.get("dropped_techs"):
            reasons.append(f"dropped tech: {', '.join(facts['dropped_techs'])}")
        if facts.get("fabricated_metrics"):
            reasons.append(
                f"fabricated metrics: {', '.join(facts['fabricated_metrics'])}"
            )
        if facts.get("fabricated_tech"):
            reasons.append(f"fabricated tech: {', '.join(facts['fabricated_tech'])}")
        if truncation.get("is_truncated"):
            reasons.append("truncated output")
        detail = "; ".join(reasons) if reasons else "verification check failed"
        return f"Kept original text after retries exhausted ({detail})"

    async def refract_for_jd(
        self,
        jd_session_id: str,
        user_id: str,
        db: Session,
        lens: str | None = None,
        top_k: int = 5,
        model: str | None = None,
    ) -> dict[str, Any]:
        """
        Find the top matching experience nodes for a JD and refract each one.

        If no lens is specified, auto-selects based on JD keywords.
        """
        from app.services.jd_service import (
            jd_service,  # deferred to avoid circular import
        )

        jd_session = db.query(JDSession).filter(JDSession.id == jd_session_id).first()
        if not jd_session:
            raise ValueError(f"JD session not found: {jd_session_id}")

        if not lens:
            lens = self._auto_select_lens(list(jd_session.keywords or []))

        matches = jd_service.find_relevant_nodes(
            jd_session_id=jd_session_id,
            user_id=user_id,
            db=db,
            top_k=top_k,
        )

        if not matches:
            return {
                "jd_session_id": jd_session_id,
                "lens": lens,
                "total_matches": 0,
                "successful_refractions": 0,
                "refractions": [],
                "message": "No matching experience nodes found",
            }

        refractions: list[dict[str, Any]] = []
        for match in matches:
            try:
                result = await self.refract(
                    experience_node_id=match["node_id"],
                    lens=lens,
                    user_id=user_id,
                    db=db,
                    model=model,
                )
                result["match_similarity"] = match["similarity"]
                refractions.append(result)
            except Exception as e:
                logger.error(f"Refraction failed for node {match['node_id']}: {e}")
                refractions.append(
                    {
                        "source_id": match["node_id"],
                        "error": str(e),
                        "match_similarity": match["similarity"],
                    }
                )

        return {
            "jd_session_id": jd_session_id,
            "lens": lens,
            "total_matches": len(matches),
            "successful_refractions": sum(1 for r in refractions if "error" not in r),
            "refractions": refractions,
        }

    def _auto_select_lens(self, keywords: list[str]) -> str:
        """Auto-select the best lens based on JD keywords."""
        keyword_set = {k.lower() for k in keywords}

        lens_signals = {
            "platform": {
                "api",
                "platform",
                "sdk",
                "developer",
                "scalability",
                "microservices",
                "service",
            },
            "infrastructure": {
                "aws",
                "gcp",
                "azure",
                "cloud",
                "docker",
                "kubernetes",
                "k8s",
                "terraform",
                "ci/cd",
                "devops",
                "sre",
            },
            "leadership": {
                "lead",
                "manage",
                "mentor",
                "team",
                "director",
                "principal",
                "staff",
                "stakeholder",
            },
            "business_impact": {
                "revenue",
                "growth",
                "roi",
                "kpi",
                "conversion",
                "retention",
                "business",
            },
            "data_engineering": {
                "data",
                "pipeline",
                "etl",
                "analytics",
                "warehouse",
                "spark",
                "airflow",
                "bigquery",
            },
            "security": {
                "security",
                "compliance",
                "soc2",
                "gdpr",
                "encryption",
                "iam",
                "vulnerability",
            },
        }

        scores: dict[str, int] = {}
        for lens_name, signals in lens_signals.items():
            scores[lens_name] = len(keyword_set & signals)

        best_lens = max(scores, key=lambda name: scores[name])
        if scores[best_lens] == 0:
            best_lens = "business_impact"

        logger.info(f"Auto-selected lens: {best_lens} (scores: {scores})")
        return best_lens

    def get_diff(self, refraction_id: str, db: Session) -> dict[str, Any]:
        """Get the diff between original and refracted text for a given refraction."""
        refraction = db.query(Refraction).filter(Refraction.id == refraction_id).first()
        if not refraction:
            raise ValueError(f"Refraction not found: {refraction_id}")

        node = (
            db.query(ExperienceNode)
            .filter(ExperienceNode.id == refraction.source_id)
            .first()
        )
        if not node:
            raise ValueError(f"Source node not found: {refraction.source_id}")

        skill_rows = (
            db.query(SkillsProfile.skill_name)
            .filter(SkillsProfile.user_id == node.user_id)
            .all()
        )
        user_skills = [str(row[0]) for row in skill_rows if row[0]]

        return diff_service.full_verify(
            str(node.raw_text),
            str(refraction.reframed_text),
            user_skills=user_skills,
        )


# Module-level singleton
refraction_service = RefractionService()
