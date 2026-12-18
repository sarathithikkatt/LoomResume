"""
Unit tests for JDService and canonical tech alias normalization.
"""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.aliases import canonical_key_map, canonical_key_set, normalize_tech_token
from app.db.models import ExperienceNode, JDSession, Project, SkillsProfile
from app.services.jd_service import JDService


class TestAliases:
    def test_normalize_common_abbreviations(self):
        assert normalize_tech_token("k8s") == "kubernetes"
        assert normalize_tech_token("Postgres") == "postgresql"
        assert normalize_tech_token("pg") == "postgresql"
        assert normalize_tech_token("React.js") == "react"
        assert normalize_tech_token("reactjs") == "react"
        assert normalize_tech_token("OTel") == "opentelemetry"
        assert normalize_tech_token("Vue.js") == "vue"
        assert normalize_tech_token("express.js") == "express.js"
        assert normalize_tech_token("CustomFramework.js") == "customframework.js"
        assert normalize_tech_token("   ") == ""

    def test_canonical_key_map_preserves_first_display_casing(self):
        mapping = canonical_key_map(["k8s", "Kubernetes", "Postgres", "React.js", ""])
        assert mapping == {
            "kubernetes": "k8s",
            "postgresql": "Postgres",
            "react": "React.js",
        }
        assert canonical_key_set(["Kubernetes", "PostgreSQL", "React", " "]) == {
            "kubernetes",
            "postgresql",
            "react",
        }


class TestJDService:
    def test_jd_01_alias_normalization_zero_missing_keywords(self, fake_db):
        """JD-01: JD asks for k8s, Postgres, React.js; vault has Kubernetes, PostgreSQL, React."""
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        fake_db.add(
            ExperienceNode(
                id=uuid.uuid4(),
                user_id=user.id,
                company="One Impression",
                role="SDE 2",
                raw_text="Operated clusters.",
                tags=["Kubernetes"],
            )
        )
        fake_db.add(
            Project(
                id=uuid.uuid4(),
                user_id=user.id,
                name="Dashboard",
                description="Built frontend.",
                tags=["React"],
            )
        )
        fake_db.add(
            SkillsProfile(
                user_id=user.id,
                skill_name="PostgreSQL",
                category="Database",
            )
        )
        session = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need k8s, Postgres, React.js",
            keywords=["k8s", "Postgres", "React.js"],
            jd_embedding=None,
        )
        fake_db.add(session)

        svc = JDService()
        score = svc.score_match(str(session.id), str(user.id), fake_db)

        assert score["keyword_score"] == 100.0
        assert score["missing_keywords"] == []
        # Preserves original JD casing for display badges
        assert score["present_keywords"] == ["k8s", "Postgres", "React.js"]

    def test_score_match_with_vector_results_and_missing_keywords(self, fake_db):
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        fake_db.add(
            SkillsProfile(user_id=user.id, skill_name="Python", category="Lang")
        )
        session = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Seeking Python and Terraform engineer",
            keywords=["Python", "Terraform"],
            jd_embedding="[0.1, 0.2]",
        )
        fake_db.add(session)

        exp_row = SimpleNamespace(
            id=uuid.uuid4(),
            company="Shiprocket",
            role="SDE",
            raw_text="Built Python pipelines.",
            similarity=0.8,
        )
        proj_row = SimpleNamespace(
            id=uuid.uuid4(),
            name="CLI Tool",
            description="CLI in Python.",
            similarity=0.6,
        )

        def _exec(stmt, params):  # noqa: ARG001
            sql = str(stmt)
            res = MagicMock()
            if "FROM experience_nodes" in sql:
                res.fetchall.return_value = [exp_row]
            elif "FROM projects" in sql:
                res.fetchall.return_value = [proj_row]
            else:
                res.fetchall.return_value = []
            return res

        fake_db.execute_handler = _exec

        svc = JDService()
        score = svc.score_match(str(session.id), str(user.id), fake_db)

        assert score["semantic_score"] == 80.0
        assert score["keyword_score"] == 50.0
        assert score["overall_score"] == 68.0
        assert score["present_keywords"] == ["Python"]
        assert score["missing_keywords"] == ["Terraform"]
        assert len(score["top_matches"]) == 2

    def test_score_match_missing_session_raises(self, fake_db):
        svc = JDService()
        with pytest.raises(ValueError, match="JD session not found"):
            svc.score_match(str(uuid.uuid4()), str(uuid.uuid4()), fake_db)

    @pytest.mark.asyncio
    async def test_analyze_jd_success_and_missing_user(self, fake_db):
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        svc = JDService()
        with (
            patch(
                "app.services.jd_service.llm_service.generate_json",
                new=AsyncMock(
                    return_value={
                        "keywords": ["Distributed Systems"],
                        "technologies": ["Go", "k8s"],
                        "soft_skills": ["Mentorship"],
                        "years_experience": "4+ years",
                        "role_level": "Senior",
                        "domain": "platform",
                    }
                ),
            ),
            patch(
                "app.services.jd_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
        ):
            res = await svc.analyze_jd(
                "Senior role with Go and k8s", user.email, fake_db
            )
            assert res["role_level"] == "Senior"
            assert "session_id" in res
            assert res["technologies"] == ["Go", "k8s"]

        with pytest.raises(ValueError, match="User not found"):
            await svc.analyze_jd("Some JD", "nobody@example.com", fake_db)

    def test_find_relevant_nodes_empty_and_results(self, fake_db):
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        svc = JDService()
        assert svc.find_relevant_nodes(str(uuid.uuid4()), str(user.id), fake_db) == []

        session = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Go",
            keywords=["Go"],
            jd_embedding="[0.1, 0.2]",
        )
        fake_db.add(session)

        row = SimpleNamespace(
            id=uuid.uuid4(),
            company="Acme",
            role="Backend",
            duration="2025 - Present",
            raw_text="Wrote Go services.",
            tags=["Go"],
            similarity=0.91234,
        )
        res_mock = MagicMock()
        res_mock.fetchall.return_value = [row]
        fake_db.execute_handler = lambda stmt, params: res_mock

        matches = svc.find_relevant_nodes(
            str(session.id), str(user.id), fake_db, top_k=5
        )
        assert len(matches) == 1
        assert matches[0]["duration"] == "2025 - Present"
        assert matches[0]["similarity"] == 0.9123
