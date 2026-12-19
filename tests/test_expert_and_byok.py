"""
Tests for Phase 1-4 features:
- Education persistence & HTML rendering + template hot-swap refraction preservation
- Decoupled fastembed local embeddings & startup dimension guard
- Per-request BYOK X-LLM-* header isolation
- Multi-field Industry Expert rubrics, Stage 1 deterministic checks, Stage 2 DiffService guardrails, and SSE
- Docker/pyproject configuration checks
"""

from __future__ import annotations

import os
import tomllib
import uuid
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from app.core.config import settings
from app.core.database import validate_embedding_dimensions
from app.core.llm_context import LLMRequestConfig, use_llm_config
from app.core.security import create_access_token
from app.db.models import (
    ExperienceNode,
    JDSession,
    Refraction,
    ResumeOutput,
    SkillsProfile,
    User,
)
from app.services.embedding_service import EmbeddingService
from app.services.expert_service import ExpertService, load_industry_rubrics
from app.services.llm_service import LLMService
from app.services.refraction_service import RefractionService
from app.services.resume_service import ResumeService


class TestPhase1EducationAndHotSwap:
    def test_education_vault_crud_and_html_render(self, api_client, fake_db):
        edu_payload = {
            "degree": "M.S. Financial Engineering",
            "institution": "Columbia University",
            "duration": "2020 - 2022",
            "stats": "GPA: 3.92 / 4.0",
            "awards": ["Dean's Fellowship"],
        }
        res = api_client.put(
            "/api/v1/ingest/profile",
            json={"education": edu_payload},
        )
        assert res.status_code == 200
        assert res.json()["education"] == edu_payload

        vault_res = api_client.get("/api/v1/ingest/vault")
        assert vault_res.status_code == 200
        assert vault_res.json()["user"]["education"] == edu_payload

        user = fake_db.query(User).first()
        user.personal_info = {
            "name": "Alice <script>alert(1)</script>",
            "linkedin": "javascript:alert(1)",
            "github": "https://github.com/alice",
        }
        svc = ResumeService()
        html = svc.render_html(
            user=user,
            grouped_experience=[
                {
                    "company": "Goldman & Sachs",
                    "role": "Analyst",
                    "duration": "2022 - Present",
                    "bullets": ["Built pricing engine cutting latency by 30%."],
                }
            ],
            projects=[],
            skills=[],
            template="classic",
        )
        assert '<section id="education">' in html
        assert "M.S. Financial Engineering" in html
        assert "Columbia University" in html
        assert "GPA: 3.92 / 4.0" in html
        # XSS escaping & href validation
        assert "<script>" not in html
        assert "javascript:alert(1)" not in html
        assert 'href="https://github.com/alice"' in html

    @pytest.mark.asyncio
    async def test_template_hot_swap_preserves_refracted_bullets(self, fake_db):
        user = fake_db.query(User).first()
        n1 = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            duration="2025 - Present",
            raw_text="Raw ECS migration bullet reducing deploy time by 50%.",
            tags=["AWS", "ECS"],
        )
        n2 = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            duration="2025 - Present",
            raw_text="Raw SQS bullet reducing incidents by 50%.",
            tags=["SQS"],
        )
        fake_db.add(n1)
        fake_db.add(n2)
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Platform engineer with AWS ECS",
            keywords=["AWS", "ECS"],
            jd_embedding="[0.1]",
        )
        fake_db.add(jd_sess)
        fake_db.add(
            Refraction(
                id=uuid.uuid4(),
                source_id=n1.id,
                source_type="experience_node",
                user_id=user.id,
                lens="platform",
                reframed_text="REFRACTED PLATFORM BULLET: Architected ECS platform reducing deploy time by 50%.",
            )
        )

        svc = ResumeService()
        ranked = [
            {
                "node_id": str(n1.id),
                "company": n1.company,
                "role": n1.role,
                "duration": n1.duration,
                "raw_text": n1.raw_text,
                "similarity": 0.95,
            },
            {
                "node_id": str(n2.id),
                "company": n2.company,
                "role": n2.role,
                "duration": n2.duration,
                "raw_text": n2.raw_text,
                "similarity": 0.90,
            },
        ]

        with (
            patch(
                "app.services.resume_service.jd_service.find_relevant_nodes",
                return_value=ranked,
            ),
            patch.object(svc, "inspect_page_count", return_value=1),
        ):
            gen = await svc.generate_resume_for_jd(
                jd_session_id=str(jd_sess.id),
                user_id=str(user.id),
                db=fake_db,
                lens="platform",
                template="modern",
            )
            assert gen["jd_session_id"] == str(jd_sess.id)
            assert gen["lens"] == "platform"
            assert gen["template"] == "modern"
            assert "REFRACTED PLATFORM BULLET" in gen["final_content"]

            swapped = svc.re_render_resume_template_with_meta(
                resume_id=gen["resume_id"],
                template="classic",
                db=fake_db,
                auto_fit=False,
            )
            assert swapped["template"] == "classic"
            assert swapped["lens"] == "platform"
            assert swapped["jd_session_id"] == str(jd_sess.id)
            assert "REFRACTED PLATFORM BULLET" in swapped["final_content"]
            assert "Raw ECS migration bullet" not in swapped["final_content"]


class TestPhase2EmbeddingsAndBYOK:
    def test_local_fastembed_default_and_openai_http_fallback(self, monkeypatch):
        monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "local")
        local_svc = EmbeddingService()
        assert local_svc.available is True
        assert local_svc.provider_name == "local"
        assert local_svc.dimensions == 768

        fake_vec = MagicMock()
        fake_vec.tolist.return_value = [0.25] * 768
        fake_model = MagicMock()
        fake_model.embed.return_value = [fake_vec]

        with patch.object(local_svc, "_get_local_model", return_value=fake_model):
            emb = local_svc.embed_text("Distributed systems")
            assert emb is not None
            assert len(emb) == 768
            assert emb[0] == 0.25

        # Opt-in OpenAI override works via HTTP even without langchain-openai
        monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "openai")
        monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-embed")
        openai_svc = EmbeddingService()
        openai_svc._openai_client = None
        assert openai_svc.provider_name == "openai"
        assert openai_svc.dimensions == 1536

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": [{"index": 0, "embedding": [0.5] * 1536}]
        }
        with patch("app.services.embedding_service.httpx.post", return_value=mock_resp):
            emb_oai = openai_svc.embed_text("hello")
            assert emb_oai is not None
            assert len(emb_oai) == 1536

    def test_startup_guard_checks_active_provider_dimensions(self, monkeypatch):
        mock_emb_svc = MagicMock(
            available=True, dimensions=1536, provider_name="openai"
        )
        monkeypatch.setattr(settings, "EMBEDDING_DIMENSIONS", 768)
        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchall.return_value = [
            ("experience_nodes", "embedding", 768, "vector(768)"),
        ]

        @contextmanager
        def _fake_conn():
            yield mock_conn

        with (
            patch(
                "app.services.embedding_service.embedding_service",
                mock_emb_svc,
            ),
            pytest.raises(RuntimeError, match="1536.*768"),
        ):
            validate_embedding_dimensions(conn=mock_conn)

    @pytest.mark.asyncio
    async def test_llm_service_per_call_byok_without_global_mutation(self, monkeypatch):
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        svc = LLMService()
        mock_resp = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))]
        )

        with (
            use_llm_config(
                LLMRequestConfig(
                    model="my-local-qwen",
                    api_key="sk-byok-secret",
                    api_base="http://localhost:1234/v1",
                )
            ),
            patch(
                "app.services.llm_service.litellm.acompletion",
                new=AsyncMock(return_value=mock_resp),
            ) as mock_comp,
        ):
            out = await svc.generate("Hello")
            assert out == "OK"
            assert mock_comp.call_args.kwargs["model"] == "my-local-qwen"
            assert mock_comp.call_args.kwargs["api_key"] == "sk-byok-secret"
            assert mock_comp.call_args.kwargs["api_base"] == "http://localhost:1234/v1"
            assert mock_comp.call_args.kwargs["custom_llm_provider"] == "openai"
            assert "OPENAI_API_KEY" not in os.environ

    def test_byok_headers_wired_across_all_llm_routes(self, api_client, fake_db):
        user = fake_db.query(User).first()
        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="Acme",
            role="SDE",
            raw_text="Scaled Redis by 50%.",
            tags=["Redis"],
        )
        fake_db.add(node)
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Redis",
            keywords=["Redis"],
            jd_embedding=None,
        )
        fake_db.add(jd_sess)

        captured: list[dict] = []

        async def fake_acompletion(**kwargs):
            captured.append(kwargs)
            content = (
                '{"keywords": ["Redis"], "technologies": ["Redis"], "role_level": "Senior"}'
                if "response_format" in kwargs
                else "Scaled Redis infrastructure by 50%."
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
            )

        headers = {
            "X-LLM-Model": "gpt-4o-mini",
            "X-LLM-Api-Key": "sk-user-key-123",
            "X-LLM-Base-Url": "https://openrouter.ai/api/v1",
        }

        with (
            patch(
                "app.services.llm_service.litellm.acompletion",
                side_effect=fake_acompletion,
            ),
            patch(
                "app.services.jd_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
            patch(
                "app.services.refraction_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
        ):
            r_jd = api_client.post(
                "/api/v1/jd/analyze",
                headers=headers,
                json={"jd_text": "Need Redis", "user_email": user.email},
            )
            assert r_jd.status_code == 200

            r_ref = api_client.post(
                "/api/v1/refraction/",
                headers=headers,
                json={
                    "experience_node_id": str(node.id),
                    "lens": "platform",
                    "user_id": str(user.id),
                },
            )
            assert r_ref.status_code == 200

            r_gap = api_client.post(
                "/api/v1/agents/gap-project",
                headers=headers,
                json={"jd_session_id": str(jd_sess.id), "user_id": str(user.id)},
            )
            assert r_gap.status_code == 200

            r_chat = api_client.post(
                "/api/v1/chat/",
                headers=headers,
                json={"message": "Hi"},
            )
            assert r_chat.status_code == 200

        assert len(captured) >= 4
        for call_kwargs in captured:
            assert call_kwargs["model"] == "gpt-4o-mini"
            assert call_kwargs["api_key"] == "sk-user-key-123"
            assert call_kwargs["api_base"] == "https://openrouter.ai/api/v1"

    def test_clean_reframed_text_strips_preamble_and_bullet(self):
        cleaned = RefractionService._clean_reframed_text(
            "Here is the reframed bullet point:\n\n• Scaled ECS by 40%."
        )
        assert cleaned == "Scaled ECS by 40%."


class TestPhase4IndustryExpert:
    def test_fields_endpoint_and_rubrics_loaded(self, api_client):
        rubrics = load_industry_rubrics()
        assert len(rubrics) == 8
        resp = api_client.get("/api/v1/experts/fields")
        assert resp.status_code == 200
        ids = {f["id"] for f in resp.json()["fields"]}
        assert ids == {
            "software_engineering",
            "finance",
            "product_management",
            "data_science",
            "sales_growth",
            "healthcare",
            "design",
            "academia",
        }

    def test_deterministic_checks_across_finance_design_and_academia(self, fake_db):
        user = fake_db.query(User).first()
        user.education = None
        user.personal_info = {
            "name": "Candidate",
            "label": "Investment Banking Analyst",
        }

        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="Bank",
            role="Analyst",
            raw_text="Responsible for financial modeling without numbers.",
            tags=["Valuation"],
        )
        fake_db.add(node)
        resume = ResumeOutput(
            id=uuid.uuid4(),
            user_id=user.id,
            template="modern",
            experience_node_ids=[node.id],
            final_content="<html><body><header></header><section id='experience'><li>Responsible for financial modeling without numbers.</li></section></body></html>",
        )
        fake_db.add(resume)

        svc = ExpertService()
        # Finance: 2 pages + modern template + missing education + cliche + 0% metrics
        with patch(
            "app.services.expert_service.resume_service.inspect_page_count",
            return_value=2,
        ):
            ctx, checks, meta, _ = svc.prepare_expert_context(
                resume_id=str(resume.id),
                user_id=str(user.id),
                industry="finance",
                seniority_level="senior",
                jd_session_id=None,
                db=fake_db,
            )
        checks_by_id = {c["id"]: c for c in checks}
        assert checks_by_id["page_count"]["passed"] is False
        assert checks_by_id["required_sections"]["passed"] is False
        assert checks_by_id["template_alignment"]["passed"] is False
        assert checks_by_id["metric_density"]["passed"] is False
        assert checks_by_id["cliche_density"]["passed"] is False
        assert meta["current_template"] == "modern"

        # Academia allows 2 pages and classic template
        user.education = {"degree": "Ph.D.", "institution": "MIT"}
        resume.template = "classic"
        resume.final_content = "<html><body><section id='education'></section><section id='experience'></section></body></html>"
        with patch(
            "app.services.expert_service.resume_service.inspect_page_count",
            return_value=2,
        ):
            _, acad_checks, _, _ = svc.prepare_expert_context(
                resume_id=str(resume.id),
                user_id=str(user.id),
                industry="academia",
                seniority_level="senior",
                jd_session_id=None,
                db=fake_db,
            )
        acad_by_id = {c["id"]: c for c in acad_checks}
        assert acad_by_id["page_count"]["passed"] is True
        assert acad_by_id["required_sections"]["passed"] is True
        assert acad_by_id["template_alignment"]["passed"] is True

    @pytest.mark.asyncio
    async def test_expert_review_filters_hallucinated_rewrites_and_streams(
        self, api_client, fake_db, monkeypatch
    ):
        user = fake_db.query(User).first()
        user.education = {
            "degree": "B.Tech",
            "institution": "CCE",
            "stats": "CGPA: 8.5",
        }
        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            raw_text="Scaled ECS microservices to 500K users reducing latency by 40%.",
            tags=["AWS", "ECS"],
        )
        fake_db.add(node)
        fake_db.add(SkillsProfile(user_id=user.id, skill_name="ECS", category="Cloud"))
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Seeking Investment Banking Associate for M&A valuation and DCF.",
            keywords=["valuation", "m&a", "ebitda"],
            jd_embedding=None,
        )
        fake_db.add(jd_sess)
        resume = ResumeOutput(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_session_id=jd_sess.id,
            template="modern",
            experience_node_ids=[node.id],
            final_content="<html><body><header></header><section id='experience'></section><section id='education'></section></body></html>",
        )
        fake_db.add(resume)

        # LLM proposes 1 grounded rewrite and 1 hallucinated rewrite (invents $10M & Kubernetes)
        bad_and_good = {
            "industry_score": 76,
            "sub_scores": {
                "formatting_and_standards": 70,
                "impact_quantification": 90,
                "domain_vocabulary": 65,
                "seniority_calibration": 80,
            },
            "summary": "Strong metrics; switch to classic serif layout for Finance.",
            "critical_issues": [
                "Using modern sans-serif instead of classic serif template."
            ],
            "line_suggestions": [
                {
                    "node_id": str(node.id),
                    "original_bullet": node.raw_text,
                    "suggested_rewrite": "Architected ECS microservices supporting 500K users while cutting latency by 40%.",
                    "rationale": "Stronger ownership verb while keeping metrics exact.",
                },
                {
                    "node_id": str(uuid.uuid4()),
                    "original_bullet": "Non-existent bullet",
                    "suggested_rewrite": "Saved $10M using Kubernetes.",
                    "rationale": "Hallucinated node",
                },
            ],
            "recommended_template": "classic",
        }

        with (
            patch(
                "app.services.expert_service.resume_service.inspect_page_count",
                return_value=1,
            ),
            patch(
                "app.services.expert_service.llm_service.generate_json",
                new=AsyncMock(return_value=bad_and_good),
            ),
        ):
            res = api_client.post(
                "/api/v1/experts/review",
                json={
                    "resume_id": str(resume.id),
                    "industry": "auto",
                    "seniority_level": "senior",
                },
            )
            assert res.status_code == 200
            data = res.json()
            assert data["detected_industry"] == "finance"
            assert data["industry"] == "finance"
            assert data["recommended_template"] == "classic"
            assert len(data["line_suggestions"]) == 1
            assert data["line_suggestions"][0]["verified"] is True
            action_types = [a["action_type"] for a in data["recommended_actions"]]
            assert "switch_template" in action_types
            assert "apply_rewrite" in action_types

        # Test hallucinated rewrite targeting real node is blocked by DiffService.full_verify
        hallucinated_real_node = {
            **bad_and_good,
            "line_suggestions": [
                {
                    "node_id": str(node.id),
                    "original_bullet": node.raw_text,
                    "suggested_rewrite": "Migrated Kubernetes clusters saving $999K and improving latency by 40%.",
                    "rationale": "Hallucinated tech and metric",
                }
            ],
        }
        with (
            patch(
                "app.services.expert_service.resume_service.inspect_page_count",
                return_value=1,
            ),
            patch(
                "app.services.expert_service.llm_service.generate_json",
                new=AsyncMock(return_value=hallucinated_real_node),
            ),
        ):
            res2 = api_client.post(
                "/api/v1/experts/review",
                json={"resume_id": str(resume.id), "industry": "software_engineering"},
            )
            assert res2.status_code == 200
            assert res2.json()["line_suggestions"] == []

        # Stream endpoint emits stage1_complete and complete
        async def fake_stream(*args, **kwargs):
            import json as _json

            yield _json.dumps(bad_and_good)

        with (
            patch(
                "app.services.expert_service.resume_service.inspect_page_count",
                return_value=1,
            ),
            patch(
                "app.services.expert_service.expert_service.stream_review_raw",
                side_effect=fake_stream,
            ),
        ):
            s_resp = api_client.post(
                "/api/v1/experts/review/stream",
                json={"resume_id": str(resume.id), "industry": "finance"},
            )
            assert s_resp.status_code == 200
            assert "event: stage1_complete" in s_resp.text
            assert "event: complete" in s_resp.text

        # Ownership enforcement when AUTH_ENABLED=True
        monkeypatch.setattr(settings, "AUTH_ENABLED", True)
        other_token = create_access_token(str(uuid.uuid4()))
        forbidden = api_client.post(
            "/api/v1/experts/review",
            headers={"Authorization": f"Bearer {other_token}"},
            json={"resume_id": str(resume.id)},
        )
        assert forbidden.status_code == 403


class TestPhase3DockerAndPackagingConfigs:
    def test_pyproject_dependency_pruning(self):
        with open("pyproject.toml", "rb") as fh:
            data = tomllib.load(fh)
        core = " ".join(data["project"]["dependencies"])
        assert "langchain-openai" not in core
        assert "langchain-postgres" not in core
        assert "fastembed" in core
        assert "PyYAML" in core
        opt = data["project"]["optional-dependencies"]
        assert "dev" in opt
        assert "openai" in opt

    def test_docker_compose_profiles_and_next_standalone(self):
        with open("docker-compose.yml", encoding="utf-8") as fh:
            compose = yaml.safe_load(fh)
        services = compose["services"]
        assert {"db", "backend", "frontend", "ollama", "ollama-init"} <= set(
            services.keys()
        )
        assert "profiles" not in services["db"]
        assert "profiles" not in services["backend"]
        assert "profiles" not in services["frontend"]
        assert services["ollama"]["profiles"] == ["local-llm"]
        assert services["ollama-init"]["profiles"] == ["local-llm"]

        with open("frontend/next.config.ts", encoding="utf-8") as fh:
            next_cfg = fh.read()
        assert 'output: "standalone"' in next_cfg
