"""
Integration tests for Experience Vault CRUD endpoints and refraction cache invalidation.
"""

import io
from unittest.mock import AsyncMock, patch

from docx import Document as DocxDocument
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.db.models import ExperienceNode, Project, Refraction, SkillsProfile


def _make_sample_pdf(text: str | None) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        stream = DecodedStreamObject()
        safe = text.replace("(", "").replace(")", "")
        stream.set_data(f"BT /F1 12 Tf 50 750 Td ({safe}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _make_sample_docx(text: str) -> bytes:
    doc = DocxDocument()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_vault_get(api_client):
    response = api_client.get("/api/v1/ingest/vault")
    assert response.status_code == 200
    data = response.json()
    assert "user" in data
    assert "nodes" in data
    assert "skills" in data
    assert "projects" in data


def test_vault_experience_node_crud(api_client):
    with patch(
        "app.api.v1.ingest.embedding_service.embed_text", return_value=[0.1] * 768
    ):
        create_payload = {
            "company": "Test Innovators Inc",
            "role": "Staff Platform Engineer",
            "duration": "2025 - Present",
            "raw_text": "Architected low-latency microservices handling 250k RPS.",
            "tags": ["Kubernetes", "gRPC", "Go"],
        }
        create_res = api_client.post("/api/v1/ingest/nodes", json=create_payload)
        assert create_res.status_code == 200
        node = create_res.json()
        node_id = node["id"]
        assert node["company"] == "Test Innovators Inc"
        assert node["role"] == "Staff Platform Engineer"

        update_payload = {
            "raw_text": "Architected distributed low-latency microservices handling 500k RPS.",
            "tags": ["Kubernetes", "gRPC", "Go", "Kafka"],
        }
        update_res = api_client.put(
            f"/api/v1/ingest/nodes/{node_id}", json=update_payload
        )
        assert update_res.status_code == 200
        updated_node = update_res.json()
        assert "500k RPS" in updated_node["raw_text"]
        assert "Kafka" in updated_node["tags"]

        delete_res = api_client.delete(f"/api/v1/ingest/nodes/{node_id}")
        assert delete_res.status_code == 200
        assert delete_res.json()["status"] == "deleted"


def test_vlt_01_cache_invalidation_on_raw_text_edit(api_client, fake_db):
    """VLT-01: Editing node raw_text deletes all cached refractions for source_id."""
    user = api_client.get("/api/v1/ingest/vault").json()["user"]
    with (
        patch(
            "app.api.v1.ingest.embedding_service.embed_text", return_value=[0.1] * 768
        ),
        patch(
            "app.services.refraction_service.embedding_service.embed_text",
            return_value=[0.1] * 768,
        ),
        patch(
            "app.services.refraction_service.llm_service.generate",
            new=AsyncMock(return_value="Scaled Kubernetes services to 250k RPS."),
        ),
    ):
        node_res = api_client.post(
            "/api/v1/ingest/nodes",
            json={
                "company": "Acme",
                "role": "Engineer",
                "raw_text": "Scaled Kubernetes services to 250k RPS.",
                "tags": ["Kubernetes"],
            },
        )
        assert node_res.status_code == 200
        node_id = node_res.json()["id"]

        # Cache refractions for two different lenses
        for lens in ("platform", "infrastructure"):
            ref_res = api_client.post(
                "/api/v1/refraction/",
                json={
                    "experience_node_id": node_id,
                    "lens": lens,
                    "user_id": user["id"],
                },
            )
            assert ref_res.status_code == 200

        assert (
            fake_db.query(Refraction).filter(Refraction.source_id == node_id).count()
            == 2
        )

        # Edit raw_text -> must invalidate all cached refractions for this node
        upd_res = api_client.put(
            f"/api/v1/ingest/nodes/{node_id}",
            json={"raw_text": "Scaled Kubernetes services to 500k RPS."},
        )
        assert upd_res.status_code == 200
        assert (
            fake_db.query(Refraction).filter(Refraction.source_id == node_id).count()
            == 0
        )


def test_vlt_02_no_invalidation_on_metadata_only_edit(api_client, fake_db):
    """VLT-02: Changing only tags/company/role preserves cached refractions."""
    user = api_client.get("/api/v1/ingest/vault").json()["user"]
    with (
        patch(
            "app.api.v1.ingest.embedding_service.embed_text", return_value=[0.1] * 768
        ),
        patch(
            "app.services.refraction_service.embedding_service.embed_text",
            return_value=[0.1] * 768,
        ),
        patch(
            "app.services.refraction_service.llm_service.generate",
            new=AsyncMock(return_value="Scaled Kubernetes services to 250k RPS."),
        ),
    ):
        node_res = api_client.post(
            "/api/v1/ingest/nodes",
            json={
                "company": "Acme",
                "role": "Engineer",
                "raw_text": "Scaled Kubernetes services to 250k RPS.",
                "tags": ["Kubernetes"],
            },
        )
        node_id = node_res.json()["id"]

        ref_res = api_client.post(
            "/api/v1/refraction/",
            json={
                "experience_node_id": node_id,
                "lens": "platform",
                "user_id": user["id"],
            },
        )
        assert ref_res.status_code == 200
        assert (
            fake_db.query(Refraction).filter(Refraction.source_id == node_id).count()
            == 1
        )

        # Update only tags (raw_text omitted or unchanged)
        upd_res = api_client.put(
            f"/api/v1/ingest/nodes/{node_id}",
            json={"tags": ["Kubernetes", "Go"]},
        )
        assert upd_res.status_code == 200
        assert (
            fake_db.query(Refraction).filter(Refraction.source_id == node_id).count()
            == 1
        )

        # Deleting the node must cascade-delete cached refractions
        del_res = api_client.delete(f"/api/v1/ingest/nodes/{node_id}")
        assert del_res.status_code == 200
        assert (
            fake_db.query(Refraction).filter(Refraction.source_id == node_id).count()
            == 0
        )


def test_vault_skill_crud(api_client):
    create_res = api_client.post(
        "/api/v1/ingest/skills",
        json={"skill_name": "Distributed Consensus", "category": "Core Architecture"},
    )
    assert create_res.status_code == 200
    skill = create_res.json()
    skill_id = skill["id"]
    assert skill["skill_name"] == "Distributed Consensus"

    delete_res = api_client.delete(f"/api/v1/ingest/skills/{skill_id}")
    assert delete_res.status_code == 200
    assert delete_res.json()["status"] == "deleted"


def test_vault_project_crud(api_client):
    with patch(
        "app.api.v1.ingest.embedding_service.embed_text", return_value=[0.1] * 768
    ):
        create_res = api_client.post(
            "/api/v1/ingest/projects",
            json={
                "name": "Global Vector Cache",
                "description": "Multi-region tiered cache for dense vector embeddings.",
                "tags": ["Redis", "Rust", "VectorDB"],
            },
        )
        assert create_res.status_code == 200
        proj = create_res.json()
        proj_id = proj["id"]
        assert proj["name"] == "Global Vector Cache"

        update_res = api_client.put(
            f"/api/v1/ingest/projects/{proj_id}",
            json={"name": "Global Distributed Vector Cache"},
        )
        assert update_res.status_code == 200
        assert update_res.json()["name"] == "Global Distributed Vector Cache"

        delete_res = api_client.delete(f"/api/v1/ingest/projects/{proj_id}")
        assert delete_res.status_code == 200
        assert delete_res.json()["status"] == "deleted"


def test_vlt_03_resume_importer_and_commit_profile(api_client, fake_db):
    """VLT-03: parse-resume validates PDF/DOCX, rejects .exe/>5MB/scanned PDF, and commit-profile persists."""
    sample_pdf = _make_sample_pdf(
        "Sarath I S Senior Backend Engineer at Acme Corp scaling Go and Kubernetes to 500K users with 40% lower latency."
    )
    sample_docx = _make_sample_docx(
        "Sarath I S Senior Platform Engineer at Beta Inc building Terraform pipelines with 99.99% uptime."
    )
    blank_pdf = _make_sample_pdf(None)

    mock_llm_draft = {
        "personal_info": {
            "name": "Sarath I S",
            "label": "Senior Backend Engineer",
            "email": "sarath@example.com",
        },
        "summary": "Distributed systems engineer.",
        "experience": [
            {
                "company": "Acme Corp",
                "role": "Senior Backend Engineer",
                "duration": "2024 - Present",
                "bullets": [
                    {
                        "text": "Scaled Go and Kubernetes to 500K users with 40% lower latency.",
                        "tags": ["Go", "Kubernetes"],
                    }
                ],
            }
        ],
        "projects": [
            {
                "name": "Vector Engine",
                "description": "Built fast pgvector retrieval.",
                "tags": ["PostgreSQL"],
            }
        ],
        "skills": {"languages": ["Go", "Python"]},
    }

    with patch(
        "app.services.resume_parser_service.llm_service.generate_json",
        new=AsyncMock(return_value=mock_llm_draft),
    ):
        # 1. Valid PDF upload -> structured draft returned without mutating DB
        res_pdf = api_client.post(
            "/api/v1/ingest/parse-resume",
            files={"file": ("resume.pdf", sample_pdf, "application/pdf")},
        )
        assert res_pdf.status_code == 200
        draft = res_pdf.json()
        assert draft["personal_info"]["name"] == "Sarath I S"
        assert len(draft["experience"]) == 1
        assert fake_db.query(ExperienceNode).count() == 0

        # 2. Valid DOCX upload -> structured draft returned
        res_docx = api_client.post(
            "/api/v1/ingest/parse-resume",
            files={
                "file": (
                    "resume.docx",
                    sample_docx,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert res_docx.status_code == 200

    # 3. Disallowed .exe file -> 400
    res_exe = api_client.post(
        "/api/v1/ingest/parse-resume",
        files={"file": ("payload.exe", b"MZ...", "application/x-msdownload")},
    )
    assert res_exe.status_code == 400

    # 4. Invalid MIME type for .pdf -> 400
    res_bad_mime = api_client.post(
        "/api/v1/ingest/parse-resume",
        files={"file": ("resume.pdf", sample_pdf, "text/plain")},
    )
    assert res_bad_mime.status_code == 400

    # 5. Oversized >5MB file -> 413
    oversized = b"%PDF-1.4\n" + (b"0" * (5 * 1024 * 1024 + 100))
    res_big = api_client.post(
        "/api/v1/ingest/parse-resume",
        files={"file": ("big.pdf", oversized, "application/pdf")},
    )
    assert res_big.status_code == 413

    # 6. Scanned / blank PDF (< 50 chars) -> 422
    res_blank = api_client.post(
        "/api/v1/ingest/parse-resume",
        files={"file": ("scanned.pdf", blank_pdf, "application/pdf")},
    )
    assert res_blank.status_code == 422
    assert "scanned" in res_blank.json()["detail"].lower()

    # 7. Commit reviewed draft -> persists idempotently with batch embeddings
    with patch(
        "app.scripts.ingest.embedding_service.embed_texts", return_value=[[0.1] * 768]
    ):
        commit_res = api_client.post("/api/v1/ingest/commit-profile", json=draft)
    assert commit_res.status_code == 200
    commit_data = commit_res.json()
    assert commit_data["status"] == "committed"
    assert commit_data["created"]["experience_nodes"] == 1
    assert commit_data["created"]["projects"] == 1
    assert commit_data["created"]["skills"] == 2
    assert fake_db.query(ExperienceNode).count() == 1
    assert fake_db.query(Project).count() == 1
    assert fake_db.query(SkillsProfile).count() == 2

    # 8. Re-committing is idempotent (does not duplicate rows)
    with patch(
        "app.scripts.ingest.embedding_service.embed_texts", return_value=[[0.2] * 768]
    ):
        commit_res_2 = api_client.post("/api/v1/ingest/commit-profile", json=draft)
    assert commit_res_2.status_code == 200
    assert fake_db.query(ExperienceNode).count() == 1
    assert fake_db.query(Project).count() == 1
    assert fake_db.query(SkillsProfile).count() == 2
