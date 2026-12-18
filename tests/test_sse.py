"""
Tests for Server-Sent Events (SSE) streaming routes across refraction, agents, and chat.
"""

import json
import uuid
from unittest.mock import AsyncMock, patch

from app.db.models import JDSession, User


def _parse_sse_events(body_text: str) -> list[dict]:
    events: list[dict] = []
    for frame in body_text.strip().split("\n\n"):
        if not frame.strip():
            continue
        ev_type = None
        data_lines: list[str] = []
        for line in frame.splitlines():
            if line.startswith("event:"):
                ev_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if data_lines:
            payload = json.loads("\n".join(data_lines))
            events.append({"event": ev_type, "data": payload})
    return events


class TestSSEStreaming:
    def test_sse_01_batch_refraction_stream_lifecycle(self, api_client, fake_db):
        """SSE-01: POST /refraction/jd/{id}/stream emits node_started, node_complete, and done in order."""
        user = fake_db.query(User).first()
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Kubernetes and Go",
            keywords=["Kubernetes", "Go"],
            jd_embedding="[0.1]",
        )
        fake_db.add(jd_sess)

        node_1 = str(uuid.uuid4())
        node_2 = str(uuid.uuid4())
        matches = [
            {
                "node_id": node_1,
                "company": "One Impression",
                "role": "SDE 2",
                "similarity": 0.91,
            },
            {
                "node_id": node_2,
                "company": "Shiprocket",
                "role": "SDE",
                "similarity": 0.85,
            },
        ]

        async def mock_refract(
            experience_node_id: str,
            lens: str,
            user_id: str,  # noqa: ARG001
            db,  # noqa: ARG001
            model=None,  # noqa: ARG001
            on_progress=None,
        ):
            if on_progress is not None:
                await on_progress(
                    {
                        "node_id": experience_node_id,
                        "attempt": 1,
                        "status": "generating",
                    }
                )
            return {
                "refraction_id": str(uuid.uuid4()),
                "source_id": experience_node_id,
                "lens": lens,
                "original_text": "Raw text",
                "reframed_text": f"Reframed {experience_node_id}",
                "verification": {"passed": True},
                "attempts": 1,
                "used_fallback": False,
            }

        with (
            patch(
                "app.api.v1.refraction.jd_service.find_relevant_nodes",
                return_value=matches,
            ),
            patch(
                "app.api.v1.refraction.refraction_service.refract",
                side_effect=mock_refract,
            ),
        ):
            resp = api_client.post(
                f"/api/v1/refraction/jd/{jd_sess.id}/stream",
                json={"user_id": str(user.id), "lens": "platform", "top_k": 2},
            )

        assert resp.status_code == 200
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"
        assert "text/event-stream" in resp.headers["content-type"]

        events = _parse_sse_events(resp.text)
        event_names = [e["event"] for e in events]
        assert event_names[0] == "started"
        assert event_names[-1] == "done"

        node_started_ids = [
            e["data"]["node_id"] for e in events if e["event"] == "node_started"
        ]
        node_complete_ids = [
            e["data"]["node_id"] for e in events if e["event"] == "node_complete"
        ]
        assert node_started_ids == [node_1, node_2]
        assert node_complete_ids == [node_1, node_2]

        # Ensure node_started precedes node_complete for each node
        assert event_names.index("node_started") < event_names.index("node_complete")
        assert events[-1]["data"]["successful_refractions"] == 2

    def test_sse_partial_batch_failure_continues_stream(self, api_client, fake_db):
        user = fake_db.query(User).first()
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Python",
            keywords=["Python"],
            jd_embedding="[0.1]",
        )
        fake_db.add(jd_sess)

        node_1 = str(uuid.uuid4())
        node_2 = str(uuid.uuid4())
        matches = [
            {"node_id": node_1, "company": "CoA", "role": "R1", "similarity": 0.9},
            {"node_id": node_2, "company": "CoB", "role": "R2", "similarity": 0.8},
        ]

        async def mock_refract(experience_node_id: str, **kwargs):  # noqa: ARG001
            if experience_node_id == node_1:
                raise RuntimeError("Transient LLM failure")
            return {
                "refraction_id": str(uuid.uuid4()),
                "source_id": experience_node_id,
                "lens": "platform",
                "original_text": "Raw",
                "reframed_text": "Reframed",
                "verification": {"passed": True},
                "attempts": 1,
                "used_fallback": False,
            }

        with (
            patch(
                "app.api.v1.refraction.jd_service.find_relevant_nodes",
                return_value=matches,
            ),
            patch(
                "app.api.v1.refraction.refraction_service.refract",
                side_effect=mock_refract,
            ),
        ):
            resp = api_client.post(
                f"/api/v1/refraction/jd/{jd_sess.id}/stream",
                json={"user_id": str(user.id), "lens": "platform"},
            )

        events = _parse_sse_events(resp.text)
        names = [e["event"] for e in events]
        assert "error" in names
        assert "node_complete" in names
        assert names[-1] == "done"
        assert events[-1]["data"]["successful_refractions"] == 1

    def test_sse_agents_and_chat_streams(self, api_client, fake_db):
        user = fake_db.query(User).first()
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Kafka",
            keywords=["Kafka"],
            jd_embedding=None,
        )
        fake_db.add(jd_sess)

        async def fake_stream_chunks(chunks: list[str]):
            for c in chunks:
                yield c

        # 1. Chat stream
        with patch(
            "app.api.v1.chats.chat_service.stream_chat",
            return_value=fake_stream_chunks(["Hello ", "world!"]),
        ):
            chat_resp = api_client.post(
                "/api/v1/chat/stream",
                json={"chat_id": "s1", "message": "Hi"},
            )
        assert chat_resp.status_code == 200
        chat_events = _parse_sse_events(chat_resp.text)
        assert [e["event"] for e in chat_events] == [
            "started",
            "chunk",
            "chunk",
            "complete",
            "done",
        ]
        assert chat_events[-2]["data"]["response"] == "Hello world!"

        # 2. Gap-project stream
        gap_json = ['{"project_name": "Kafka Relay", ', '"tagline": "Fast event bus"}']
        with (
            patch(
                "app.api.v1.agents.agent_service.prepare_gap_project_context",
                return_value=(["Kafka"], "prompt"),
            ),
            patch(
                "app.api.v1.agents.agent_service.stream_gap_project_raw",
                return_value=fake_stream_chunks(gap_json),
            ),
        ):
            gap_resp = api_client.post(
                "/api/v1/agents/gap-project/stream",
                json={"jd_session_id": str(jd_sess.id), "user_id": str(user.id)},
            )
        assert gap_resp.status_code == 200
        gap_events = _parse_sse_events(gap_resp.text)
        assert gap_events[0]["event"] == "started"
        assert gap_events[-2]["event"] == "complete"
        assert (
            gap_events[-2]["data"]["project_blueprint"]["project_name"] == "Kafka Relay"
        )

        # 3. Mock-interview stream
        interview_json = [
            '{"questions": [{"topic": "Kafka", "question": "How?", "what_to_look_for": "Partitions"}]}'
        ]
        with (
            patch(
                "app.api.v1.agents.agent_service.prepare_mock_interview_context",
                return_value=(["Kafka"], "prompt"),
            ),
            patch(
                "app.api.v1.agents.agent_service.stream_mock_interview_raw",
                return_value=fake_stream_chunks(interview_json),
            ),
        ):
            int_resp = api_client.post(
                "/api/v1/agents/mock-interview/stream",
                json={"jd_session_id": str(jd_sess.id), "user_id": str(user.id)},
            )
        assert int_resp.status_code == 200
        int_events = _parse_sse_events(int_resp.text)
        assert int_events[-2]["event"] == "complete"
        assert len(int_events[-2]["data"]["interview_questions"]) == 1

    def test_sse_client_disconnect_cancels_stream(self, api_client, fake_db):
        user = fake_db.query(User).first()
        jd_sess = JDSession(
            id=uuid.uuid4(),
            user_id=user.id,
            jd_text="Need Go",
            keywords=["Go"],
            jd_embedding=None,
        )
        fake_db.add(jd_sess)

        matches = [
            {
                "node_id": str(uuid.uuid4()),
                "company": "CoA",
                "role": "R1",
                "similarity": 0.9,
            },
        ]

        with (
            patch(
                "app.api.v1.refraction.jd_service.find_relevant_nodes",
                return_value=matches,
            ),
            patch(
                "starlette.requests.Request.is_disconnected",
                new=AsyncMock(return_value=True),
            ),
            patch("app.api.v1.refraction.refraction_service.refract") as mock_refract,
        ):
            resp = api_client.post(
                f"/api/v1/refraction/jd/{jd_sess.id}/stream",
                json={"user_id": str(user.id), "lens": "platform"},
            )
            assert resp.status_code == 200
            mock_refract.assert_not_called()
