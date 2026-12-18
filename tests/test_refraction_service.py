"""
Unit tests for RefractionService — retry feedback, temperature step-down, and fallback behavior.
"""

import uuid
from unittest.mock import AsyncMock, patch

import pytest

from app.db.models import ExperienceNode, Refraction, SkillsProfile
from app.services.refraction_service import RefractionService


class TestRefractionService:
    @pytest.mark.asyncio
    async def test_retry_injects_structured_feedback_and_steps_down_temp(self, fake_db):
        user = fake_db.query(
            type(fake_db._tables[next(iter(fake_db._tables))][0])
        ).first()
        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            raw_text="Migrated services to ECS, cutting deployment time by 50%.",
            tags=["AWS", "ECS"],
        )
        fake_db.add(node)
        fake_db.add(SkillsProfile(user_id=user.id, skill_name="ECS", category="Cloud"))

        calls: list[dict] = []

        async def mock_generate(
            prompt: str, model=None, temperature: float = 0.7, **kwargs
        ):
            calls.append({"prompt": prompt, "temperature": temperature})
            if len(calls) == 1:
                # Drops 50% and fabricates $200K + Kubernetes
                return "Migrated services to ECS and Kubernetes, saving $200K in deployment costs."
            # Second attempt preserves 50% and ECS without fabrication
            return (
                "Architected platform migration to ECS, cutting deployment time by 50%."
            )

        svc = RefractionService()
        with (
            patch(
                "app.services.refraction_service.llm_service.generate",
                side_effect=mock_generate,
            ),
            patch(
                "app.services.refraction_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
        ):
            res = await svc.refract(
                experience_node_id=str(node.id),
                lens="platform",
                user_id=str(user.id),
                db=fake_db,
            )

        assert len(calls) == 2
        assert calls[0]["temperature"] == 0.5
        assert calls[1]["temperature"] == 0.35
        assert "50%" in calls[1]["prompt"]
        assert "$200k" in calls[1]["prompt"]
        assert "kubernetes" in calls[1]["prompt"]
        assert res["used_fallback"] is False
        assert res["refraction_id"] is not None
        assert res["attempts"] == 2
        assert res["verification"]["passed"] is True
        assert fake_db.query(Refraction).count() == 1

    @pytest.mark.asyncio
    async def test_all_retries_exhausted_keeps_raw_text_and_skips_persist(
        self, fake_db
    ):
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            raw_text="Scaled ECS platform by 40%.",
            tags=["ECS"],
        )
        fake_db.add(node)

        temps: list[float] = []

        async def always_hallucinate(
            prompt: str, model=None, temperature: float = 0.7, **kwargs
        ):
            temps.append(temperature)
            return "Scaled Kubernetes platform and saved $999K."

        svc = RefractionService()
        with (
            patch(
                "app.services.refraction_service.llm_service.generate",
                side_effect=always_hallucinate,
            ),
            patch(
                "app.services.refraction_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
        ):
            res = await svc.refract(
                experience_node_id=str(node.id),
                lens="platform",
                user_id=str(user.id),
                db=fake_db,
            )

        assert temps == [0.5, 0.35, 0.2]
        assert res["attempts"] == 3
        assert res["used_fallback"] is True
        assert res["refraction_id"] is None
        assert res["reframed_text"] == node.raw_text
        assert res["verification"]["passed"] is False
        assert res["fallback_reason"] is not None
        # Hallucinated output must NOT be saved to refractions
        assert fake_db.query(Refraction).count() == 0

    @pytest.mark.asyncio
    async def test_refract_allows_tech_in_skills_profile(self, fake_db):
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="Shiprocket",
            role="SDE",
            raw_text="Deployed containerized workloads on ECS with 99.9% uptime.",
            tags=["ECS"],
        )
        fake_db.add(node)
        fake_db.add(
            SkillsProfile(user_id=user.id, skill_name="Docker", category="Cloud")
        )

        svc = RefractionService()
        with (
            patch(
                "app.services.refraction_service.llm_service.generate",
                new=AsyncMock(
                    return_value="Operated Docker workloads on ECS maintaining 99.9% uptime."
                ),
            ),
            patch(
                "app.services.refraction_service.embedding_service.embed_text",
                return_value=[0.2] * 768,
            ),
        ):
            res = await svc.refract(
                experience_node_id=str(node.id),
                lens="infrastructure",
                user_id=str(user.id),
                db=fake_db,
            )

        assert res["used_fallback"] is False
        assert res["verification"]["passed"] is True
        assert res["verification"]["facts"]["fabricated_tech"] == []
