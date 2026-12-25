"""Phase 17 production readiness tests: DB URL normalization, security headers, readiness, CORS guard."""

import pytest

from app.core.config import Settings
from app.database.connection import normalize_database_url


def test_normalize_database_url_handles_postgres_variants():
    assert normalize_database_url("postgres://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_database_url("postgresql://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_database_url("postgresql+psycopg://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValueError, match="Wildcard CORS_ORIGINS"):
        Settings(_env_file=None, app_env="production", cors_origins="*")


def test_readiness_endpoint_and_security_headers(client):
    res = client.get("/api/ready")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert "strict-origin-when-cross-origin" in (res.headers.get("referrer-policy") or "")
    assert "camera=()" in (res.headers.get("permissions-policy") or "")
    assert "gemini_api_key" not in body
    assert "AIza" not in res.text
