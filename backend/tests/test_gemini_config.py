"""Deterministic tests for Gemini API configuration, .env loading,
error categorization, diagnostics endpoint, and zero credential leakage.
"""

import json
import os

import httpx

from app.benchmarking.live_validator import validate_live_provider
from app.core import config as cfg_mod
from app.core.config import Settings
from app.services.llm_service import (
    GeminiProvider,
    classify_provider_error,
    run_llm_review,
)
from app.utils.file_handler import ExtractedFile


def _ef(code: str = "def f(x):\n    return 1 / 0\n") -> list[ExtractedFile]:
    return [ExtractedFile(path="app/demo.py", content=code, size_bytes=len(code), line_count=len(code.splitlines()))]


def test_gemini_missing_and_present_key_detection(test_settings):
    missing = GeminiProvider(test_settings)
    assert missing.is_configured is False

    present_cfg = test_settings.model_copy(update={"gemini_api_key": "AIzaSyTESTKEYVALUE123456"})
    present = GeminiProvider(present_cfg)
    assert present.is_configured is True
    assert present.model_name == test_settings.llm_model

    # Backward-compatible GOOGLE_API_KEY alias works only when GEMINI_API_KEY is empty
    alias_cfg = Settings(
        _env_file=None,
        gemini_api_key="",
        google_api_key="AIzaSyALIASKEYVALUE999999",
    )
    assert alias_cfg.gemini_api_key == "AIzaSyALIASKEYVALUE999999"
    assert alias_cfg.has_api_key("gemini") is True


def test_env_loading_from_root_and_other_cwd_never_overwrites_nonempty(tmp_path, monkeypatch):
    fake_root = tmp_path / "proj"
    fake_backend = fake_root / "backend"
    other_cwd = tmp_path / "somewhere_else"
    fake_backend.mkdir(parents=True)
    other_cwd.mkdir(parents=True)

    (fake_root / ".env").write_text("GEMINI_API_KEY=ROOT_KEY_123456\n", encoding="utf-8")
    (fake_backend / ".env").write_text("GEMINI_API_KEY=\nOPENAI_API_KEY=BACKEND_OPENAI_789\n", encoding="utf-8")

    monkeypatch.setattr(cfg_mod, "DEFAULT_ENV_FILE", fake_root / ".env")
    monkeypatch.setattr(cfg_mod, "BACKEND_ENV_FILE", fake_backend / ".env")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.chdir(other_cwd)

    loaded = cfg_mod.load_environment_files()
    assert loaded == ["root/.env", "backend/.env"]
    # Root key loaded regardless of cwd, and NOT overwritten by empty backend value!
    assert os.environ["GEMINI_API_KEY"] == "ROOT_KEY_123456"
    # Non-empty backend key loaded when unset
    assert os.environ["OPENAI_API_KEY"] == "BACKEND_OPENAI_789"


def test_error_classification_redacts_secrets():
    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent")
    secret = "AIzaSyTOPSECRETKEY999888"

    cat401, msg401, ret401 = classify_provider_error(
        httpx.HTTPStatusError(f"bad key {secret}", request=req, response=httpx.Response(401, request=req)),
        secret_hint=secret,
    )
    assert cat401 == "invalid_credentials" and ret401 is False and secret not in msg401

    cat429, _msg429, ret429 = classify_provider_error(
        httpx.HTTPStatusError("quota", request=req, response=httpx.Response(429, request=req)),
    )
    assert cat429 == "rate_limited" and ret429 is True

    cat_to, _msg_to, ret_to = classify_provider_error(httpx.ReadTimeout("timed out", request=req))
    assert cat_to == "timeout" and ret_to is True


def test_gemini_provider_mocked_success_and_failure_modes(test_settings, monkeypatch):
    cfg = test_settings.model_copy(update={"gemini_api_key": "AIzaSyFAKEKEYFORUNITTEST", "llm_max_retries": 1})
    provider = GeminiProvider(cfg)

    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.request = httpx.Request("POST", "https://example.test")

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=self.request, response=self)

        def json(self):
            return self._payload

    # 1. Successful mocked Gemini response with usageMetadata
    gemini_json = json.dumps(
        {
            "summary": "Found literal division by zero.",
            "findings": [
                {
                    "title": "Division by zero",
                    "explanation": "Expression divides by literal 0.",
                    "severity": "Critical",
                    "category": "Runtime Exception",
                    "file_path": "app/demo.py",
                    "line_start": 2,
                    "line_end": 2,
                    "why_problematic": "Always raises ZeroDivisionError.",
                    "suggested_fix": "Avoid dividing by zero.",
                    "confidence": 0.99,
                    "verification_status": "verified",
                }
            ],
        }
    )

    class _OkClient:
        def __init__(self, timeout=None):
            _ = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            assert headers and headers.get("x-goog-api-key") == "AIzaSyFAKEKEYFORUNITTEST"
            return _FakeResp(
                200,
                {
                    "candidates": [{"content": {"parts": [{"text": gemini_json}]}}],
                    "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 40, "totalTokenCount": 120},
                },
            )

    monkeypatch.setattr(httpx, "Client", _OkClient)
    meta = provider.generate_json_with_metadata("review this")
    assert meta.usage_is_actual is True and meta.total_tokens == 120

    validated, llm_used, pname, _mname, warnings, _red = run_llm_review(_ef(), cfg)
    assert llm_used is True and pname == "gemini" and validated is not None
    assert len(validated.findings) == 1

    # 2. Invalid key (401) fails fast with 1 attempt (no wasted retries) and clear partial warning
    calls = {"n": 0}

    class _AuthFailClient:
        def __init__(self, timeout=None):
            _ = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            calls["n"] += 1
            return _FakeResp(401, {"error": {"message": "API key not valid"}})

    monkeypatch.setattr(httpx, "Client", _AuthFailClient)
    val_fail, used_fail, _p, _m, warns_fail, _r = run_llm_review(_ef(), cfg)
    assert val_fail is None and used_fail is False
    assert calls["n"] == 1  # Non-retryable!
    assert any("invalid_credentials" in w for w in warns_fail)
    assert all("AIzaSyFAKEKEYFORUNITTEST" not in w for w in warns_fail)

    # 3. Diagnostics endpoint probe reports invalid_credentials cleanly without leaking key
    diag = validate_live_provider(cfg, provider_name="gemini", probe_connectivity=True)
    assert diag["reachable"] is False and diag["last_error_category"] == "invalid_credentials"
    assert "AIzaSyFAKEKEYFORUNITTEST" not in json.dumps(diag)


def test_provider_diagnostics_endpoint_and_static_only_review(client):
    diag = client.get("/api/settings/provider-diagnostics?provider=gemini")
    assert diag.status_code == 200
    body = diag.json()
    assert body["configured"] is False
    assert body["static_only_mode"] is True
    assert body["last_error_category"] == "missing_credentials"
    assert "gemini_api_key" not in json.dumps(body).lower()

    # Static-only review clearly reports llm_used=False
    rev = client.post(
        "/api/reviews/code",
        json={"code": "def g(x):\n    return 1 / 0\n", "use_llm": True},
    )
    assert rev.status_code == 201
    rbody = rev.json()
    assert rbody["llm_used"] is False
    assert any("not configured" in w for w in rbody["warnings"])


def test_gemini_model_normalization_and_404_405_quota_classification(test_settings, monkeypatch, client):
    from app.services.llm_service import list_gemini_models

    # Normalize accidental 'models/' prefix
    prefixed = GeminiProvider(test_settings.model_copy(update={"llm_model": "models/gemini-3.5-flash-lite"}))
    assert prefixed.model_name == "gemini-3.5-flash-lite"

    req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent")

    # HTTP 404 preserves Google's deprecation / replacement message cleanly
    r404 = httpx.Response(
        404,
        request=req,
        json={"error": {"message": "This model models/gemini-2.5-flash is no longer available to new users. Please use models/gemini-3.5-flash-lite."}},
    )
    cat404, msg404, ret404 = classify_provider_error(httpx.HTTPStatusError("404", request=req, response=r404))
    assert cat404 == "model_not_found" and ret404 is False
    assert "gemini-3.5-flash-lite" in msg404

    # HTTP 405 -> unsupported_api_method
    r405 = httpx.Response(405, request=req, json={"error": {"message": "Method not supported for generateContent"}})
    cat405, _msg405, ret405 = classify_provider_error(httpx.HTTPStatusError("405", request=req, response=r405))
    assert cat405 == "unsupported_api_method" and ret405 is False

    # HTTP 429 quota exceeded -> quota_exceeded (non-retryable)
    r429q = httpx.Response(429, request=req, json={"error": {"message": "Quota exceeded for billing account"}})
    cat429q, _msg429q, ret429q = classify_provider_error(httpx.HTTPStatusError("429", request=req, response=r429q))
    assert cat429q == "quota_exceeded" and ret429q is False

    # list_gemini_models() parses generateContent models without exposing secret
    cfg = test_settings.model_copy(update={"gemini_api_key": "AIzaSyLISTTESTKEY123456", "llm_model": "gemini-3.5-flash-lite"})

    class _ListClient:
        def __init__(self, timeout=None):
            _ = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers=None):
            assert headers and headers["x-goog-api-key"] == "AIzaSyLISTTESTKEY123456"
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={
                    "models": [
                        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
                        {"name": "models/embedding-001", "supportedGenerationMethods": ["embedContent"]},
                    ]
                },
            )

    monkeypatch.setattr(httpx, "Client", _ListClient)
    listed = list_gemini_models(cfg)
    assert listed["available_models"] == ["gemini-3.5-flash-lite"]
    assert listed["configured_model_listed"] is True
    assert "AIzaSyLISTTESTKEY123456" not in json.dumps(listed)

    # Endpoint returns safely when key is missing (test client fixture)
    ep = client.get("/api/settings/gemini-models")
    assert ep.status_code == 200
    assert ep.json()["error_category"] == "missing_credentials"
