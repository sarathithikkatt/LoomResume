"""
Unit and API router tests covering health, JD, refraction, resume, agents, chat,
LLMService, EmbeddingService, and ingestion helpers.
"""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import settings
from app.core.security import create_access_token
from app.db.models import ExperienceNode, JDSession, ResumeOutput, User
from app.scripts.ingest import (
    load_profile,
    run_ingestion,
)
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService, parse_json_payload
from app.services.refraction_service import RefractionService


class TestHealthAndIngestRouterEdges:
    def test_health_ok_and_error(self, api_client, fake_db):
        fake_db.execute_handler = lambda stmt, params: MagicMock()
        res_ok = api_client.get("/api/v1/health/")
        assert res_ok.status_code == 200
        assert res_ok.json() == {"status": "ok", "database": "connected"}

        def fail_exec(stmt, params):
            raise RuntimeError("db down")

        fake_db.execute_handler = fail_exec
        res_err = api_client.get("/api/v1/health/")
        assert res_err.status_code == 200
        assert res_err.json()["status"] == "error"

    def test_ingest_trigger_and_profile_update_and_404s(self, api_client, fake_db):
        with patch(
            "app.api.v1.ingest.run_ingestion",
            return_value={"created": {"experience_nodes": 1}},
        ):
            res = api_client.post("/api/v1/ingest/", json={})
            assert res.status_code == 200
            assert res.json()["status"] == "success"

        with patch(
            "app.api.v1.ingest.run_ingestion", side_effect=FileNotFoundError("missing")
        ):
            res_404 = api_client.post(
                "/api/v1/ingest/", json={"profile_path": "/bad.json"}
            )
            assert res_404.status_code == 404

        prof = api_client.put(
            "/api/v1/ingest/profile",
            json={
                "name": "Updated Name",
                "label": "Principal Engineer",
                "phone": "123",
                "location": "NYC",
                "linkedin": "https://linkedin.com/in/u",
                "github": "https://github.com/u",
                "summary": "New summary",
            },
        )
        assert prof.status_code == 200
        assert prof.json()["summary"] == "New summary"
        assert prof.json()["personal_info"]["name"] == "Updated Name"

        # 404 paths
        missing_id = str(uuid.uuid4())
        assert (
            api_client.put(
                f"/api/v1/ingest/nodes/{missing_id}", json={"role": "X"}
            ).status_code
            == 404
        )
        assert (
            api_client.delete(f"/api/v1/ingest/nodes/{missing_id}").status_code == 404
        )
        assert (
            api_client.delete(f"/api/v1/ingest/skills/{missing_id}").status_code == 404
        )
        assert (
            api_client.put(
                f"/api/v1/ingest/projects/{missing_id}", json={"name": "X"}
            ).status_code
            == 404
        )
        assert (
            api_client.delete(f"/api/v1/ingest/projects/{missing_id}").status_code
            == 404
        )

        # Empty vault branch
        fake_db._tables[User].clear()
        empty_vault = api_client.get("/api/v1/ingest/vault")
        assert empty_vault.status_code == 200
        assert empty_vault.json()["user"] is None


class TestJDRouterAndRefractionRouter:
    def test_jd_analyze_score_and_matches_endpoints(self, api_client, fake_db):
        user = fake_db.query(User).first()
        with (
            patch(
                "app.services.jd_service.llm_service.generate_json",
                new=AsyncMock(
                    return_value={
                        "keywords": ["k8s"],
                        "technologies": ["Go"],
                        "role_level": "Senior",
                    }
                ),
            ),
            patch(
                "app.services.jd_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
        ):
            analyze_res = api_client.post(
                "/api/v1/jd/analyze",
                json={
                    "jd_text": "Senior Go and k8s engineer",
                    "user_email": user.email,
                },
            )
            assert analyze_res.status_code == 200
            session_id = analyze_res.json()["session_id"]

        fake_db.execute_handler = lambda stmt, params: MagicMock(fetchall=lambda: [])
        score_res = api_client.get(f"/api/v1/jd/{session_id}/score?user_id={user.id}")
        assert score_res.status_code == 200
        assert "overall_score" in score_res.json()

        matches_res = api_client.get(
            f"/api/v1/jd/{session_id}/matches?user_id={user.id}"
        )
        assert matches_res.status_code == 200
        assert matches_res.json()["matches"] == []

        assert (
            api_client.get(
                f"/api/v1/jd/{uuid.uuid4()}/score?user_id={user.id}"
            ).status_code
            == 404
        )

    def test_refraction_batch_and_diff_endpoints(self, api_client, fake_db):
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
            jd_embedding="[0.1]",
        )
        fake_db.add(jd_sess)

        with (
            patch(
                "app.services.jd_service.jd_service.find_relevant_nodes",
                return_value=[{"node_id": str(node.id), "similarity": 0.9}],
            ),
            patch(
                "app.services.refraction_service.llm_service.generate",
                new=AsyncMock(
                    return_value="Optimized Redis caching achieving 50% higher efficiency."
                ),
            ),
            patch(
                "app.services.refraction_service.embedding_service.embed_text",
                return_value=[0.1] * 768,
            ),
        ):
            batch_res = api_client.post(
                f"/api/v1/refraction/jd/{jd_sess.id}",
                json={"user_id": str(user.id), "top_k": 1},
            )
            assert batch_res.status_code == 200
            data = batch_res.json()
            assert data["successful_refractions"] == 1
            ref_id = data["refractions"][0]["refraction_id"]

            diff_res = api_client.get(f"/api/v1/refraction/{ref_id}/diff")
            assert diff_res.status_code == 200
            assert diff_res.json()["passed"] is True

        assert (
            api_client.get(f"/api/v1/refraction/{uuid.uuid4()}/diff").status_code == 404
        )
        assert (
            api_client.post(
                "/api/v1/refraction/",
                json={
                    "experience_node_id": str(node.id),
                    "lens": "invalid_lens",
                    "user_id": str(user.id),
                },
            ).status_code
            == 400
        )


class TestResumeAgentsAndChatRouters:
    def test_resume_endpoints_and_ownership_guard(
        self, api_client, fake_db, monkeypatch
    ):
        user = fake_db.query(User).first()
        node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="Acme",
            role="SDE",
            duration="2025 - Present",
            raw_text="Built FastAPI services.",
        )
        fake_db.add(node)
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="FastAPI",
            keywords=["FastAPI"],
            jd_embedding=None,
        )
        fake_db.add(jd_sess)

        with patch(
            "app.services.resume_service.resume_service.inspect_page_count",
            return_value=1,
        ):
            gen_res = api_client.post(
                "/api/v1/resume/generate",
                json={
                    "jd_session_id": str(jd_sess.id),
                    "user_id": str(user.id),
                    "template": "modern",
                },
            )
            assert gen_res.status_code == 200
            resume_id = gen_res.json()["resume_id"]
            assert gen_res.json()["page_count"] == 1
            assert gen_res.json()["is_overflowing"] is False

            get_res = api_client.get(f"/api/v1/resume/{resume_id}")
            assert get_res.status_code == 200

            swap_res = api_client.post(
                f"/api/v1/resume/{resume_id}/template",
                json={"template": "classic", "auto_fit": False},
            )
            assert swap_res.status_code == 200

        with patch(
            "app.services.resume_service.resume_service._render_weasyprint_document",
            side_effect=OSError("no pango"),
        ):
            pdf_res = api_client.get(f"/api/v1/resume/{resume_id}/pdf")
            assert pdf_res.status_code == 200
            assert pdf_res.content.startswith(b"%PDF-")

        # Cross-user ownership blocked with 403 when AUTH_ENABLED=True
        monkeypatch.setattr(settings, "AUTH_ENABLED", True)
        other_token = create_access_token(str(uuid.uuid4()))
        forbidden = api_client.get(
            f"/api/v1/resume/{resume_id}",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert forbidden.status_code == 403

    def test_agents_and_chat_endpoints(self, api_client, fake_db):
        user = fake_db.query(User).first()
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Kafka",
            keywords=["Kafka"],
            jd_embedding=None,
        )
        fake_db.add(jd_sess)

        with patch(
            "app.services.agent_service.llm_service.generate_json",
            new=AsyncMock(
                return_value={
                    "project_name": "Kafka Hub",
                    "questions": [
                        {"topic": "Kafka", "question": "Q", "what_to_look_for": "A"}
                    ],
                }
            ),
        ):
            gap_res = api_client.post(
                "/api/v1/agents/gap-project",
                json={"jd_session_id": str(jd_sess.id), "user_id": str(user.id)},
            )
            assert gap_res.status_code == 200
            assert gap_res.json()["project_blueprint"]["project_name"] == "Kafka Hub"

            int_res = api_client.post(
                "/api/v1/agents/mock-interview",
                json={"jd_session_id": str(jd_sess.id), "user_id": str(user.id)},
            )
            assert int_res.status_code == 200
            assert len(int_res.json()["interview_questions"]) == 1

        assert (
            api_client.post(
                "/api/v1/agents/gap-project",
                json={"jd_session_id": str(uuid.uuid4()), "user_id": str(user.id)},
            ).status_code
            == 404
        )

        with patch(
            "app.services.chat_service.llm_service.generate",
            new=AsyncMock(return_value="Loom reply"),
        ):
            chat_res = api_client.post("/api/v1/chat/", json={"message": "Hello"})
            assert chat_res.status_code == 200
            assert chat_res.json()["response"] == "Loom reply"


class TestCoreServicesAndIngestScript:
    @pytest.mark.asyncio
    async def test_llm_service_generate_stream_and_json(self):
        svc = LLMService()
        mock_resp = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='```json\n{"ok": true}\n```')
                )
            ]
        )

        async def mock_stream():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="chunk1"))]
            )
            yield SimpleNamespace(choices=[])
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="chunk2"))]
            )

        with patch(
            "app.services.llm_service.litellm.acompletion",
            new=AsyncMock(return_value=mock_resp),
        ):
            data = await svc.generate_json(
                "prompt", model="ollama/llama3.1:8b", system_prompt="sys"
            )
            assert data == {"ok": True}

        with patch(
            "app.services.llm_service.litellm.acompletion",
            new=AsyncMock(return_value=mock_stream()),
        ):
            chunks = [
                c
                async for c in svc.stream_generate(
                    "prompt", model="gpt-4o", system_prompt="sys"
                )
            ]
            assert chunks == ["chunk1", "chunk2"]

        assert parse_json_payload('prefix ```{"a": 1}``` suffix') == {"a": 1}
        assert parse_json_payload('Here is JSON: {"b": 2} thanks') == {"b": 2}
        # Trailing comma + missing comma repair
        assert parse_json_payload('{"items": [{"a": 1}\n{"b": 2,},]}') == {
            "items": [{"a": 1}, {"b": 2}]
        }
        with pytest.raises(ValueError, match="Expected JSON object"):
            parse_json_payload("[1, 2, 3]")

        # generate_json retries once on malformed JSON and passes response_format
        bad_resp = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="not json {"))]
        )
        good_resp = SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"fixed": true}'))
            ]
        )
        with patch(
            "app.services.llm_service.litellm.acompletion",
            new=AsyncMock(side_effect=[bad_resp, good_resp]),
        ) as mock_comp:
            repaired_data = await svc.generate_json(
                "prompt", model="ollama/llama3.1:8b"
            )
            assert repaired_data == {"fixed": True}
            assert mock_comp.call_count == 2
            assert mock_comp.call_args.kwargs["response_format"] == {
                "type": "json_object"
            }

    def test_embedding_service_ollama_and_openai(self, monkeypatch):
        monkeypatch.setattr(settings, "EMBEDDING_PROVIDER", "ollama")
        monkeypatch.setattr(settings, "OPENAI_API_KEY", None)
        ollama_svc = EmbeddingService()
        assert ollama_svc.available is True
        assert ollama_svc.dimensions == 768

        mock_http_resp = MagicMock()
        mock_http_resp.json.return_value = {"embeddings": [[0.1, 0.2]]}
        with patch(
            "app.services.embedding_service.httpx.post", return_value=mock_http_resp
        ):
            assert ollama_svc.embed_text("hi") == [0.1, 0.2]
            assert ollama_svc.embed_texts(["a", "b"]) == [[0.1, 0.2], [0.1, 0.2]]

        with patch(
            "app.services.embedding_service.httpx.post",
            side_effect=RuntimeError("offline"),
        ):
            assert ollama_svc.embed_text("hi") is None
            assert ollama_svc.embed_texts(["a"]) == [None]

    def test_refraction_auto_select_lens_and_script_ingest(self, fake_db, tmp_path):
        ref_svc = RefractionService()
        assert (
            ref_svc._auto_select_lens(["Terraform", "k8s", "AWS"]) == "infrastructure"
        )
        assert (
            ref_svc._auto_select_lens(["completely_unknown_xyz"]) == "business_impact"
        )

        profile_file = tmp_path / "profile.json"
        profile_file.write_text(
            '{"personal_info": {"email": "sarath@example.com", "name": "Sarath"}, '
            '"summary": "Bio", "experience": [{"company": "Co", "role": "R", "bullets": [{"text": "B1", "tags": ["Go"]}]}], '
            '"projects": [{"name": "P1", "description": "D1", "tags": ["Go"]}], '
            '"skills": {"lang": ["Go"]}}',
            encoding="utf-8",
        )
        loaded = load_profile(str(profile_file))
        assert loaded["summary"] == "Bio"

        with (
            patch("app.scripts.ingest.SessionLocal", return_value=fake_db),
            patch(
                "app.scripts.ingest.embedding_service.embed_texts",
                return_value=[[0.1] * 768],
            ),
        ):
            summary = run_ingestion(str(profile_file))
            assert summary["created"]["experience_nodes"] == 1
            assert summary["created"]["projects"] == 1
            assert summary["created"]["skills"] == 1


class TestRouterErrorAndBranchCoverage:
    def test_ingest_full_branches_and_errors(self, api_client, fake_db, monkeypatch):
        with patch("app.api.v1.ingest.run_ingestion", side_effect=RuntimeError("boom")):
            assert api_client.post("/api/v1/ingest/", json={}).status_code == 500

        with patch(
            "app.api.v1.ingest.embedding_service.embed_text", return_value=[0.1] * 768
        ):
            node = api_client.post(
                "/api/v1/ingest/nodes",
                json={
                    "company": "A",
                    "role": "B",
                    "duration": "2024",
                    "raw_text": "Text",
                    "tags": ["Go"],
                },
            ).json()
            upd = api_client.put(
                f"/api/v1/ingest/nodes/{node['id']}",
                json={
                    "company": "A2",
                    "role": "B2",
                    "duration": "2025",
                    "tags": ["Go", "Rust"],
                },
            )
            assert upd.status_code == 200
            assert upd.json()["company"] == "A2"

            proj = api_client.post(
                "/api/v1/ingest/projects",
                json={"name": "P", "description": "D1", "tags": ["Go"]},
            ).json()
            pupd = api_client.put(
                f"/api/v1/ingest/projects/{proj['id']}",
                json={"description": "D2", "tags": ["Go", "AWS"]},
            )
            assert pupd.status_code == 200
            assert pupd.json()["description"] == "D2"

        # Empty email with empty DB raises 400 on commit-profile
        fake_db._tables[User].clear()
        res_no_email = api_client.post(
            "/api/v1/ingest/commit-profile",
            json={"personal_info": {"name": "X", "email": ""}, "summary": "S"},
        )
        assert res_no_email.status_code == 400

        # Missing default user returns 404 on CRUD mutations
        assert (
            api_client.post(
                "/api/v1/ingest/nodes",
                json={"company": "A", "role": "B", "raw_text": "T"},
            ).status_code
            == 404
        )
        assert (
            api_client.post(
                "/api/v1/ingest/skills", json={"skill_name": "Go"}
            ).status_code
            == 404
        )
        assert (
            api_client.post(
                "/api/v1/ingest/projects",
                json={"name": "P", "description": "D"},
            ).status_code
            == 404
        )
        assert (
            api_client.put("/api/v1/ingest/profile", json={"name": "X"}).status_code
            == 404
        )

        # Commit profile with authenticated user_id
        u = User(id=uuid.uuid4(), email="auth@example.com", personal_info={})
        fake_db.add(u)
        monkeypatch.setattr(settings, "AUTH_ENABLED", True)
        token = create_access_token(str(u.id))
        with patch("app.scripts.ingest.embedding_service.embed_texts", return_value=[]):
            c_res = api_client.post(
                "/api/v1/ingest/commit-profile",
                headers={"Authorization": f"Bearer {token}"},
                json={
                    "personal_info": {"name": "Auth User", "email": ""},
                    "summary": "Sum",
                },
            )
            assert c_res.status_code == 200
            assert c_res.json()["user_email"] == "auth@example.com"

    def test_jd_refraction_resume_agents_chat_error_branches(self, api_client, fake_db):
        user = fake_db.query(User).first()
        missing_id = str(uuid.uuid4())

        # JD errors
        with patch(
            "app.api.v1.jd.jd_service.analyze_jd",
            new=AsyncMock(side_effect=ValueError("User missing")),
        ):
            assert (
                api_client.post(
                    "/api/v1/jd/analyze", json={"jd_text": "x", "user_email": "x@y.com"}
                ).status_code
                == 404
            )
        with patch(
            "app.api.v1.jd.jd_service.analyze_jd",
            new=AsyncMock(side_effect=RuntimeError("llm down")),
        ):
            assert (
                api_client.post(
                    "/api/v1/jd/analyze", json={"jd_text": "x", "user_email": "x@y.com"}
                ).status_code
                == 500
            )
        with patch(
            "app.api.v1.jd.jd_service.score_match", side_effect=RuntimeError("db err")
        ):
            assert (
                api_client.get(
                    f"/api/v1/jd/{missing_id}/score?user_id={user.id}"
                ).status_code
                == 500
            )
        with patch(
            "app.api.v1.jd.jd_service.find_relevant_nodes",
            side_effect=RuntimeError("db err"),
        ):
            assert (
                api_client.get(
                    f"/api/v1/jd/{missing_id}/matches?user_id={user.id}"
                ).status_code
                == 500
            )

        # Refraction errors
        with patch(
            "app.api.v1.refraction.refraction_service.refract",
            new=AsyncMock(side_effect=RuntimeError("err")),
        ):
            assert (
                api_client.post(
                    "/api/v1/refraction/",
                    json={
                        "experience_node_id": missing_id,
                        "lens": "platform",
                        "user_id": str(user.id),
                    },
                ).status_code
                == 500
            )
        with patch(
            "app.api.v1.refraction.refraction_service.refract_for_jd",
            new=AsyncMock(side_effect=ValueError("bad")),
        ):
            assert (
                api_client.post(
                    f"/api/v1/refraction/jd/{missing_id}",
                    json={"user_id": str(user.id)},
                ).status_code
                == 400
            )
        with patch(
            "app.api.v1.refraction.refraction_service.refract_for_jd",
            new=AsyncMock(side_effect=RuntimeError("err")),
        ):
            assert (
                api_client.post(
                    f"/api/v1/refraction/jd/{missing_id}",
                    json={"user_id": str(user.id)},
                ).status_code
                == 500
            )
        assert (
            api_client.post(
                f"/api/v1/refraction/jd/{missing_id}/stream",
                json={"user_id": str(user.id), "lens": "platform"},
            ).status_code
            == 404
        )
        jd_sess = JDSession(
            id=uuid.uuid4(), user_id=user.id, jd_text="Go", keywords=["Go"]
        )
        fake_db.add(jd_sess)
        assert (
            api_client.post(
                f"/api/v1/refraction/jd/{jd_sess.id}/stream",
                json={"user_id": str(user.id), "lens": "invalid"},
            ).status_code
            == 400
        )
        with patch(
            "app.api.v1.refraction.refraction_service.get_diff",
            side_effect=RuntimeError("err"),
        ):
            assert (
                api_client.get(f"/api/v1/refraction/{missing_id}/diff").status_code
                == 500
            )

        # Resume 404 & 500 branches
        with patch(
            "app.api.v1.resume.resume_service.generate_resume_for_jd",
            new=AsyncMock(side_effect=ValueError("nf")),
        ):
            assert (
                api_client.post(
                    "/api/v1/resume/generate",
                    json={"jd_session_id": missing_id, "user_id": str(user.id)},
                ).status_code
                == 404
            )
        with patch(
            "app.api.v1.resume.resume_service.generate_resume_for_jd",
            new=AsyncMock(side_effect=RuntimeError("err")),
        ):
            assert (
                api_client.post(
                    "/api/v1/resume/generate",
                    json={"jd_session_id": missing_id, "user_id": str(user.id)},
                ).status_code
                == 500
            )
        assert (
            api_client.post(
                f"/api/v1/resume/{missing_id}/template", json={"template": "modern"}
            ).status_code
            == 404
        )
        assert api_client.get(f"/api/v1/resume/{missing_id}").status_code == 404
        assert api_client.get(f"/api/v1/resume/{missing_id}/pdf").status_code == 404

        res_rec = ResumeOutput(
            id=uuid.uuid4(), user_id=user.id, final_content="<h1>X</h1>"
        )
        fake_db.add(res_rec)
        with patch(
            "app.api.v1.resume.resume_service.re_render_resume_template_with_meta",
            side_effect=RuntimeError("err"),
        ):
            assert (
                api_client.post(
                    f"/api/v1/resume/{res_rec.id}/template", json={"template": "modern"}
                ).status_code
                == 500
            )
        with patch(
            "app.api.v1.resume.resume_service.render_pdf",
            side_effect=RuntimeError("err"),
        ):
            assert api_client.get(f"/api/v1/resume/{res_rec.id}/pdf").status_code == 500
            assert (
                api_client.post(
                    "/api/v1/resume/render-pdf", json={"html_content": "<h1>X</h1>"}
                ).status_code
                == 500
            )

        # Agents & Chat error branches
        with patch(
            "app.api.v1.agents.agent_service.architect_gap_filler_project",
            new=AsyncMock(side_effect=RuntimeError("err")),
        ):
            assert (
                api_client.post(
                    "/api/v1/agents/gap-project",
                    json={"jd_session_id": missing_id, "user_id": str(user.id)},
                ).status_code
                == 500
            )
        with patch(
            "app.api.v1.agents.agent_service.generate_mock_interview",
            new=AsyncMock(side_effect=ValueError("nf")),
        ):
            assert (
                api_client.post(
                    "/api/v1/agents/mock-interview",
                    json={"jd_session_id": missing_id, "user_id": str(user.id)},
                ).status_code
                == 404
            )
        with patch(
            "app.api.v1.agents.agent_service.generate_mock_interview",
            new=AsyncMock(side_effect=RuntimeError("err")),
        ):
            assert (
                api_client.post(
                    "/api/v1/agents/mock-interview",
                    json={"jd_session_id": missing_id, "user_id": str(user.id)},
                ).status_code
                == 500
            )
        assert (
            api_client.post(
                "/api/v1/agents/gap-project/stream",
                json={"jd_session_id": missing_id, "user_id": str(user.id)},
            ).status_code
            == 404
        )
        assert (
            api_client.post(
                "/api/v1/agents/mock-interview/stream",
                json={"jd_session_id": missing_id, "user_id": str(user.id)},
            ).status_code
            == 404
        )

        with patch(
            "app.api.v1.chats.chat_service.chat",
            new=AsyncMock(side_effect=RuntimeError("err")),
        ):
            assert (
                api_client.post("/api/v1/chat/", json={"message": "hi"}).status_code
                == 500
            )

        async def broken_stream(*args, **kwargs):
            if False:
                yield ""
            raise RuntimeError("stream err")

        with patch(
            "app.api.v1.chats.chat_service.stream_chat", return_value=broken_stream()
        ):
            s_resp = api_client.post("/api/v1/chat/stream", json={"message": "hi"})
            assert "event: error" in s_resp.text
