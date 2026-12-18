"""
Unit tests for ResumeService — coherence selection, 1-page overflow & auto_fit, HTML templating, and PDF rendering.
"""

import uuid
from datetime import date, datetime
from unittest.mock import MagicMock, patch

import pytest

from app.db.models import (
    ExperienceNode,
    JDSession,
    Project,
    Refraction,
    ResumeOutput,
    SkillsProfile,
)
from app.services.resume_service import ResumeService, UnsafeURLError, role_recency_key


@pytest.fixture
def resume_svc():
    return ResumeService()


class TestResumeServiceHTML:
    def test_render_html_basic(self, resume_svc):
        mock_user = MagicMock()
        mock_user.email = "sarath@example.com"
        mock_user.summary = "Distributed systems engineer."
        mock_user.personal_info = {
            "name": "Sarath I S",
            "label": "Senior Backend Engineer",
            "phone": "+91 9999999999",
            "location": "Gurgaon, India",
            "linkedin": "https://linkedin.com/in/test",
            "github": "https://github.com/test",
        }

        mock_exp = [
            {
                "company": "Tech Corp",
                "role": "Lead Engineer",
                "duration": "2024 - Present",
                "bullets": [
                    "Engineered distributed queue with 99.99% reliability.",
                    "Reduced p99 latency by 45% using Redis caching.",
                ],
            }
        ]

        mock_project = MagicMock()
        mock_project.name = "Video Processing Engine"
        mock_project.description = "Low-latency video transcoding service."
        mock_project.tags = ["Go", "FFmpeg", "AWS"]

        mock_skill = MagicMock()
        mock_skill.category = "Languages"
        mock_skill.skill_name = "Go"

        html = resume_svc.render_html(
            user=mock_user,
            grouped_experience=mock_exp,
            projects=[mock_project],
            skills=[mock_skill],
            selected_lens="platform",
        )

        assert "SARATH I S" in html.upper()
        assert "Senior Backend Engineer" in html
        assert "sarath@example.com" in html
        assert "Tech Corp" in html
        assert "Lead Engineer" in html
        assert "Engineered distributed queue" in html
        assert "Video Processing Engine" in html
        assert "Technical Skills" in html
        assert "Languages" in html

    def test_render_html_all_templates(self, resume_svc):
        mock_user = MagicMock()
        mock_user.email = "sarath@example.com"
        mock_user.summary = "Distributed systems engineer."
        mock_user.personal_info = {"name": "Sarath I S"}

        mock_exp = [
            {
                "company": "Tech Corp",
                "role": "Lead",
                "bullets": ["Built scale-out infra."],
            }
        ]
        mock_skill = MagicMock()
        mock_skill.category = "Tools"
        mock_skill.skill_name = "Docker"

        for template in ["modern", "classic", "minimal", "executive"]:
            html = resume_svc.render_html(
                user=mock_user,
                grouped_experience=mock_exp,
                projects=[],
                skills=[mock_skill],
                template=template,
            )
            assert "Sarath I S" in html
            assert "Tech Corp" in html
            assert "Built scale-out infra." in html


class TestCoherenceSelector:
    def test_res_01_recency_floor_forces_current_company_bullets(self, resume_svc):
        """RES-01: Top 6 vector matches exclude current company -> selector forces >= 2 bullets from current company."""
        nodes = [
            {
                "node_id": "cur-1",
                "company": "CurrentCo",
                "role": "Staff Eng",
                "duration": "2025 - Present",
                "similarity": 0.40,
            },
            {
                "node_id": "cur-2",
                "company": "CurrentCo",
                "role": "Staff Eng",
                "duration": "2025 - Present",
                "similarity": 0.35,
            },
            {
                "node_id": "cur-3",
                "company": "CurrentCo",
                "role": "Staff Eng",
                "duration": "2025 - Present",
                "similarity": 0.20,
            },
            {
                "node_id": "old1-1",
                "company": "OldCoA",
                "role": "Senior Eng",
                "duration": "2023 - 2025",
                "similarity": 0.95,
            },
            {
                "node_id": "old1-2",
                "company": "OldCoA",
                "role": "Senior Eng",
                "duration": "2023 - 2025",
                "similarity": 0.92,
            },
            {
                "node_id": "old1-3",
                "company": "OldCoA",
                "role": "Senior Eng",
                "duration": "2023 - 2025",
                "similarity": 0.89,
            },
            {
                "node_id": "old1-4",
                "company": "OldCoA",
                "role": "Senior Eng",
                "duration": "2023 - 2025",
                "similarity": 0.85,
            },
            {
                "node_id": "old2-1",
                "company": "OldCoB",
                "role": "Engineer",
                "duration": "2021 - 2023",
                "similarity": 0.80,
            },
            {
                "node_id": "old2-2",
                "company": "OldCoB",
                "role": "Engineer",
                "duration": "2021 - 2023",
                "similarity": 0.78,
            },
        ]

        selected = resume_svc.select_coherent_nodes(nodes, target_limit=6)
        assert len(selected) == 6
        current_selected = [n for n in selected if n["company"] == "CurrentCo"]
        assert len(current_selected) >= 2
        assert {n["node_id"] for n in current_selected} >= {"cur-1", "cur-2"}

    def test_res_02_orphan_elimination_promotes_or_drops(self, resume_svc):
        """RES-02: 1 lonely bullet for an older company is paired or dropped and backfilled."""
        nodes = [
            {
                "node_id": "c1",
                "company": "CurrentCo",
                "role": "Lead",
                "duration": "Jun 2025 - Mar 2026",
                "similarity": 0.92,
            },
            {
                "node_id": "c2",
                "company": "CurrentCo",
                "role": "Lead",
                "duration": "Jun 2025 - Mar 2026",
                "similarity": 0.88,
            },
            {
                "node_id": "c3",
                "company": "CurrentCo",
                "role": "Lead",
                "duration": "Jun 2025 - Mar 2026",
                "similarity": 0.60,
            },
            {
                "node_id": "a1",
                "company": "OldCoA",
                "role": "SDE",
                "duration": "Jan 2024 - May 2025",
                "similarity": 0.85,
            },
            {
                "node_id": "a2",
                "company": "OldCoA",
                "role": "SDE",
                "duration": "Jan 2024 - May 2025",
                "similarity": 0.82,
            },
            {
                "node_id": "b1",
                "company": "OldCoB",
                "role": "Intern",
                "duration": "2022 - 2023",
                "similarity": 0.75,
            },
            {
                "node_id": "b2",
                "company": "OldCoB",
                "role": "Intern",
                "duration": "2022 - 2023",
                "similarity": 0.50,
            },
        ]

        selected = resume_svc.select_coherent_nodes(nodes, target_limit=6)
        assert len(selected) == 6
        counts = {}
        for n in selected:
            counts[n["company"]] = counts.get(n["company"], 0) + 1
        assert all(cnt != 1 for co, cnt in counts.items() if co != "CurrentCo")
        assert counts["OldCoB"] == 2

        nodes_single_orphan = [n for n in nodes if n["node_id"] != "b2"] + [
            {
                "node_id": "a3",
                "company": "OldCoA",
                "role": "SDE",
                "duration": "Jan 2024 - May 2025",
                "similarity": 0.55,
            },
        ]
        selected_b = resume_svc.select_coherent_nodes(
            nodes_single_orphan, target_limit=6
        )
        assert len(selected_b) == 6
        counts_b = {}
        for n in selected_b:
            counts_b[n["company"]] = counts_b.get(n["company"], 0) + 1
        assert "OldCoB" not in counts_b
        assert all(cnt >= 2 for cnt in counts_b.values())

    def test_orphan_pairs_another_orphan_and_tops_up_same_company_role(
        self, resume_svc
    ):
        nodes = [
            {
                "node_id": "c1",
                "company": "CurrentCo",
                "role": "Principal",
                "duration": "2025 - Present",
                "similarity": 0.90,
            },
            {
                "node_id": "c2",
                "company": "CurrentCo",
                "role": "Staff",
                "duration": "2024 - 2025",
                "similarity": 0.80,
            },
            {
                "node_id": "a1",
                "company": "OldCoA",
                "role": "SDE",
                "duration": "2022 - 2024",
                "similarity": 0.88,
            },
            {
                "node_id": "a2",
                "company": "OldCoA",
                "role": "SDE",
                "duration": "2022 - 2024",
                "similarity": 0.86,
            },
            {
                "node_id": "b1",
                "company": "OldCoB",
                "role": "Eng",
                "duration": "2021 - 2022",
                "similarity": 0.84,
            },
            {
                "node_id": "b2",
                "company": "OldCoB",
                "role": "Eng",
                "duration": "2021 - 2022",
                "similarity": 0.70,
            },
            {
                "node_id": "d1",
                "company": "OldCoD",
                "role": "Jr",
                "duration": "2020 - 2021",
                "similarity": 0.82,
            },
        ]
        selected = resume_svc.select_coherent_nodes(nodes, target_limit=6)
        counts = {}
        for n in selected:
            counts[n["company"]] = counts.get(n["company"], 0) + 1
        assert counts.get("OldCoB") == 2
        assert "OldCoD" not in counts

    def test_single_company_degrades_gracefully(self, resume_svc):
        nodes = [
            {
                "node_id": f"n{i}",
                "company": "SoloCorp",
                "role": "SDE",
                "duration": "2024 - Present",
                "similarity": 1.0 - i * 0.1,
            }
            for i in range(8)
        ]
        selected = resume_svc.select_coherent_nodes(nodes, target_limit=6)
        assert [n["node_id"] for n in selected] == [f"n{i}" for i in range(6)]
        assert resume_svc.select_coherent_nodes([], target_limit=6) == []

    def test_role_recency_key_date_variants(self):
        assert role_recency_key({"duration": "2024 - Present"}) > role_recency_key(
            {"duration": "2023 - 2025"}
        )
        assert role_recency_key({"end_date": date(2026, 3, 1)}) > role_recency_key(
            {"end_date": "2025-05-01"}
        )
        assert role_recency_key(
            {"end_date": datetime(2026, 4, 1, 0, 0)}
        ) > role_recency_key({"end_date": "bad-date"})
        assert role_recency_key({"start_date": date(2024, 1, 1)}) > role_recency_key({})
        assert role_recency_key(
            {"created_at": datetime(2025, 1, 1, 0, 0)}
        ) > role_recency_key({})


class TestResumeServicePDFAndOverflow:
    def test_render_pdf_fallback_when_weasyprint_unavailable(self, resume_svc):
        sample_html = (
            "<html><body><h1>Test Resume</h1><p>Sample content</p></body></html>"
        )
        with patch.object(
            resume_svc, "_render_weasyprint_document", side_effect=OSError("no pango")
        ):
            pdf_bytes = resume_svc.render_pdf(sample_html)
            page_count = resume_svc.inspect_page_count(sample_html)

        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 0
        assert pdf_bytes.startswith(b"%PDF-")
        assert page_count is None

    def test_inspect_page_count_propagates_unsafe_url_error(self, resume_svc):
        with pytest.raises(UnsafeURLError):
            resume_svc.inspect_page_count(
                '<html><body><img src="file:///etc/passwd"></body></html>'
            )

    def test_render_pdf_uses_weasyprint_when_available(self, resume_svc):
        mock_doc = MagicMock()
        mock_doc.pages = [MagicMock()]
        mock_doc.write_pdf.return_value = b"%PDF-1.7 fake-weasyprint"
        with patch.object(
            resume_svc, "_render_weasyprint_document", return_value=mock_doc
        ):
            assert resume_svc.inspect_page_count("<h1>Hi</h1>") == 1
            assert resume_svc.render_pdf("<h1>Hi</h1>").startswith(b"%PDF-1.7")

    @pytest.mark.asyncio
    async def test_res_03_one_page_overflow_detection_and_auto_fit(
        self, resume_svc, fake_db
    ):
        """RES-03: Long HTML renders to 2 pages -> page_count=2, is_overflowing=True; auto_fit=True trims to 1."""
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        nodes = []
        for i in range(6):
            n = ExperienceNode(
                id=uuid.uuid4(),
                user_id=user.id,
                company="One Impression" if i < 3 else "Shiprocket",
                role="SDE 2" if i < 3 else "SDE",
                duration="2025 - Present" if i < 3 else "2023 - 2025",
                raw_text=f"Achievement bullet {i} with detailed architecture narrative "
                * 4,
                tags=["Python", "AWS"],
            )
            fake_db.add(n)
            nodes.append(n)

        # Extra vault node omitted from candidate_pool to cover backfill inclusion
        extra_node = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="Shiprocket",
            role="SDE",
            duration="2023 - 2025",
            raw_text="Extra unranked bullet.",
            tags=["Python"],
        )
        fake_db.add(extra_node)

        proj = Project(
            id=uuid.uuid4(),
            user_id=user.id,
            name="Large Project",
            description="Long project description " * 5,
            tags=["Go"],
        )
        fake_db.add(proj)
        fake_db.add(
            SkillsProfile(user_id=user.id, skill_name="Go", category="Languages")
        )

        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Python Go",
            keywords=["Python", "Go"],
            jd_embedding="[0.1]",
        )
        fake_db.add(jd_sess)
        fake_db.add(
            Refraction(
                id=uuid.uuid4(),
                source_id=nodes[0].id,
                source_type="experience_node",
                user_id=user.id,
                lens="platform",
                reframed_text="Reframed platform bullet 0.",
            )
        )

        ranked_pool = [
            {
                "node_id": str(n.id),
                "company": n.company,
                "role": n.role,
                "duration": n.duration,
                "raw_text": n.raw_text,
                "tags": n.tags,
                "similarity": 0.95 - idx * 0.05,
            }
            for idx, n in enumerate(nodes)
        ]

        def fake_inspect(html: str) -> int:
            li_count = html.count("<li>")
            has_tight = "0.35in 0.45in" in html
            if has_tight and li_count <= 4:
                return 1
            return 2

        with (
            patch(
                "app.services.resume_service.jd_service.find_relevant_nodes",
                return_value=ranked_pool,
            ),
            patch.object(resume_svc, "inspect_page_count", side_effect=fake_inspect),
        ):
            overflow_res = await resume_svc.generate_resume_for_jd(
                jd_session_id=str(jd_sess.id),
                user_id=str(user.id),
                db=fake_db,
                lens="platform",
                auto_fit=False,
            )
            assert overflow_res["page_count"] == 2
            assert overflow_res["is_overflowing"] is True
            assert "Reframed platform bullet 0." in overflow_res["final_content"]

            fitted_res = await resume_svc.generate_resume_for_jd(
                jd_session_id=str(jd_sess.id),
                user_id=str(user.id),
                db=fake_db,
                lens="platform",
                auto_fit=True,
            )
            assert fitted_res["page_count"] == 1
            assert fitted_res["is_overflowing"] is False
            assert fitted_res["projects_count"] == 0
            assert fitted_res["nodes_count"] <= 4

    @pytest.mark.asyncio
    async def test_generate_resume_errors_for_missing_entities(
        self, resume_svc, fake_db
    ):
        with pytest.raises(ValueError, match="User not found"):
            await resume_svc.generate_resume_for_jd(
                str(uuid.uuid4()), str(uuid.uuid4()), fake_db
            )
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        with pytest.raises(ValueError, match="JD Session not found"):
            await resume_svc.generate_resume_for_jd(
                str(uuid.uuid4()), str(user.id), fake_db
            )

    def test_re_render_resume_template_and_auto_fit(self, resume_svc, fake_db):
        user = fake_db._tables[next(iter(fake_db._tables))][0]
        n1 = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            duration="2025 - Present",
            raw_text="Scaled platform.",
        )
        n2 = ExperienceNode(
            id=uuid.uuid4(),
            user_id=user.id,
            company="One Impression",
            role="SDE 2",
            duration="2025 - Present",
            raw_text="Cut latency.",
        )
        p1 = Project(
            id=uuid.uuid4(),
            user_id=user.id,
            name="Proj",
            description="Desc",
            tags=["Go"],
        )
        fake_db.add(n1)
        fake_db.add(n2)
        fake_db.add(p1)
        resume = ResumeOutput(
            id=uuid.uuid4(),
            user_id=user.id,
            experience_node_ids=[n1.id, n2.id],
            project_ids=[p1.id],
            final_content="<html><body>Old</body></html>",
        )
        fake_db.add(resume)

        def fake_inspect(html: str) -> int:
            if "0.35in 0.45in" in html and html.count("<li>") <= 1:
                return 1
            return 2

        with patch.object(resume_svc, "inspect_page_count", side_effect=fake_inspect):
            meta = resume_svc.re_render_resume_template_with_meta(
                resume_id=str(resume.id),
                template="executive",
                db=fake_db,
                auto_fit=True,
            )
            assert meta["page_count"] == 1
            assert meta["is_overflowing"] is False
            assert "Executive Experience" in meta["final_content"]

            html_str = resume_svc.re_render_resume_template(
                str(resume.id), "minimal", fake_db
            )
            assert "<html" in html_str.lower()

        with pytest.raises(ValueError, match="Resume not found"):
            resume_svc.re_render_resume_template_with_meta(
                str(uuid.uuid4()), "modern", fake_db
            )
