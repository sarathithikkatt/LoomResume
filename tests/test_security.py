"""
Security tests for SSRF prevention in HTML->PDF rendering and optional JWT/API-key auth.
"""

import types
import uuid
from unittest.mock import MagicMock, patch

import pytest

from app.core.config import settings
from app.core.security import create_access_token
from app.db.models import User
from app.services.resume_service import UnsafeURLError, resume_service, safe_url_fetcher


class TestSSRFPrevention:
    def test_sec_01_ssrf_file_read_blocked(self, api_client):
        """SEC-01: <img src="file:///etc/passwd"> is blocked and returns 400."""
        resp = api_client.post(
            "/api/v1/resume/render-pdf",
            json={
                "html_content": '<html><body><img src="file:///etc/passwd"></body></html>'
            },
        )
        assert resp.status_code == 400
        assert "file" in resp.json()["detail"].lower()

    def test_sec_02_ssrf_external_http_blocked(self, api_client):
        """SEC-02: <link rel="stylesheet" href="http://169.254.169.254/latest/meta-data/"> is blocked."""
        resp = api_client.post(
            "/api/v1/resume/render-pdf",
            json={
                "html_content": (
                    '<html><head><link rel="stylesheet" '
                    'href="http://169.254.169.254/latest/meta-data/"></head><body>Hi</body></html>'
                )
            },
        )
        assert resp.status_code == 400
        assert "http" in resp.json()["detail"].lower()

    def test_css_url_and_https_blocked_while_data_uri_allowed(self, api_client):
        blocked_css = api_client.post(
            "/api/v1/resume/render-pdf",
            json={
                "html_content": (
                    '<html><head><style>body { background: url("https://evil.test/track.png"); }</style></head>'
                    "<body>Hi</body></html>"
                )
            },
        )
        assert blocked_css.status_code == 400

        assert getattr(safe_url_fetcher, "_fail_on_errors", False) is True
        with pytest.raises(UnsafeURLError):
            safe_url_fetcher("https://example.com/font.woff2")

        # Simulate WeasyPrint 70 URLFetcher API when default_url_fetcher is absent
        fake_resp = object()
        fake_fetcher_cls = MagicMock()
        fake_fetcher_cls.return_value.fetch.return_value = fake_resp
        fake_weasy = types.ModuleType("weasyprint")
        fake_urls = types.ModuleType("weasyprint.urls")
        fake_urls.URLFetcher = fake_fetcher_cls  # type: ignore[attr-defined]
        fake_weasy.urls = fake_urls  # type: ignore[attr-defined]
        with patch.dict(
            "sys.modules", {"weasyprint": fake_weasy, "weasyprint.urls": fake_urls}
        ):
            assert safe_url_fetcher("data:image/png;base64,iVBORw0KGgo=") is fake_resp

        # Simulate WeasyPrint 70 FatalURLFetchingError(BaseException) wrapping UnsafeURLError
        class FakeFatalError(BaseException):
            pass

        def fake_html_ctor(*_args, **_kwargs):
            inst = MagicMock()
            fatal = FakeFatalError("Error fetching file:///etc/passwd")
            fatal.__cause__ = UnsafeURLError("Blocked disallowed URL scheme 'file'")
            inst.render.side_effect = fatal
            return inst

        fake_weasy.HTML = fake_html_ctor  # type: ignore[attr-defined]
        with (
            patch.dict("sys.modules", {"weasyprint": fake_weasy}),
            patch("app.services.resume_service.validate_html_resource_urls"),
            pytest.raises(UnsafeURLError, match="file"),
        ):
            resume_service._render_weasyprint_document("<html></html>")

        # data: URI passes validation (uses fallback or WeasyPrint)
        allowed = api_client.post(
            "/api/v1/resume/render-pdf",
            json={
                "html_content": (
                    '<html><body><img src="data:image/png;base64,iVBORw0KGgo=">'
                    '<a href="https://github.com/test">GitHub</a></body></html>'
                )
            },
        )
        assert allowed.status_code == 200
        assert allowed.content.startswith(b"%PDF-")


class TestAuthMiddleware:
    def test_sec_03_auth_enforcement_and_user_resolution(
        self, api_client, fake_db, monkeypatch
    ):
        """SEC-03: When AUTH_ENABLED=true, missing/invalid bearer token returns 401; valid token resolves user_id."""
        vault_user = fake_db.query(User).first()
        other_user = User(
            id=uuid.uuid4(),
            email="other@example.com",
            personal_info={"name": "Other User"},
            summary="Other summary.",
        )
        fake_db.add(other_user)

        monkeypatch.setattr(settings, "AUTH_ENABLED", True)
        monkeypatch.setattr(
            settings, "JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long"
        )

        # 1. Missing token -> 401
        unauth_resp = api_client.get("/api/v1/ingest/vault")
        assert unauth_resp.status_code == 401

        # 2. Invalid token -> 401
        bad_resp = api_client.get(
            "/api/v1/ingest/vault",
            headers={"Authorization": "Bearer not-a-valid-jwt"},
        )
        assert bad_resp.status_code == 401

        # 3. Valid token resolves user_id automatically (even if spoofed user_id is in query)
        token = create_access_token(user_id=str(other_user.id), email=other_user.email)
        ok_resp = api_client.get(
            "/api/v1/ingest/vault",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["user"]["id"] == str(other_user.id)
        assert ok_resp.json()["user"]["id"] != str(vault_user.id)

        # 4. Spoofed query param user_id is ignored when authenticated
        with patch(
            "app.api.v1.jd.jd_service.find_relevant_nodes", return_value=[]
        ) as mock_find:
            jd_resp = api_client.get(
                f"/api/v1/jd/{uuid.uuid4()}/matches?user_id={vault_user.id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert jd_resp.status_code == 200
            assert mock_find.call_args.kwargs["user_id"] == str(other_user.id)

    def test_api_key_auth_when_configured(self, api_client, fake_db, monkeypatch):
        user = fake_db.query(User).first()
        monkeypatch.setattr(settings, "AUTH_ENABLED", True)
        monkeypatch.setattr(settings, "API_KEY", "secret-api-key")

        resp_missing = api_client.get(
            "/api/v1/ingest/vault",
            headers={"X-API-Key": "wrong-key"},
        )
        assert resp_missing.status_code == 401

        resp_ok = api_client.get(
            "/api/v1/ingest/vault",
            headers={"X-API-Key": "secret-api-key"},
        )
        assert resp_ok.status_code == 200
        assert resp_ok.json()["user"]["id"] == str(user.id)
