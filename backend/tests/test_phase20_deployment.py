"""Phase 20 production deployment & CORS integration tests."""

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings
from app.main import create_app


def test_cors_origin_list_normalizes_slashes_and_duplicates():
    settings = Settings(
        _env_file=None,
        app_env="production",
        cors_origins=" https://reviewx-ai.vercel.app/ , https://reviewx-ai.vercel.app , http://localhost:5173/ ",
    )
    assert settings.cors_origin_list == [
        "https://reviewx-ai.vercel.app",
        "http://localhost:5173",
    ]


def test_cors_preflight_allows_configured_vercel_origin_and_blocks_others(monkeypatch):
    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        cors_origins="https://reviewx-ai.vercel.app/",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: prod_settings)
    app = create_app()
    test_client = TestClient(app)

    allowed = test_client.options(
        "/api/dashboard/stats",
        headers={
            "Origin": "https://reviewx-ai.vercel.app",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://reviewx-ai.vercel.app"

    blocked = test_client.options(
        "/api/dashboard/stats",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.status_code == 400
    assert blocked.headers.get("access-control-allow-origin") is None


def test_api_routes_use_single_api_prefix_and_core_endpoints_exist():
    app = create_app()
    paths = set(app.openapi()["paths"].keys())

    for expected in (
        "/api/health",
        "/api/ready",
        "/api/dashboard/stats",
        "/api/settings/status",
        "/api/settings/provider-diagnostics",
        "/api/reviews/history",
        "/api/reviews/code",
        "/api/reviews/upload",
        "/api/reviews/repository",
        "/api/reviews/sample",
    ):
        assert expected in paths, f"Missing expected endpoint: {expected}"

    duplicated = [p for p in paths if "/api/api" in p]
    assert duplicated == [], f"Found duplicated /api prefix routes: {duplicated}"


def test_production_still_rejects_wildcard_cors():
    with pytest.raises(ValueError, match="Wildcard CORS_ORIGINS"):
        Settings(_env_file=None, app_env="production", cors_origins="*")


def test_readiness_and_dashboard_local_responses(client):
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    assert "environment" in body
    assert "database_url" not in body

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    stats = client.get("/api/dashboard/stats")
    assert stats.status_code == 200
    assert "total_reviews" in stats.json()
    assert "recent_reviews" in stats.json()

    settings_res = client.get("/api/settings/status")
    assert settings_res.status_code == 200
    assert "llm_provider" in settings_res.json()
