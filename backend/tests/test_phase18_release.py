"""Phase 18 release tests: per-IP rate limiting, public live-LLM access guard, deterministic demo."""

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter


def test_sliding_window_rate_limiter_enforces_limit():
    lim = SlidingWindowRateLimiter()
    assert lim.allow("ip1", limit=2, window_seconds=60.0) is True
    assert lim.allow("ip1", limit=2, window_seconds=60.0) is True
    assert lim.allow("ip1", limit=2, window_seconds=60.0) is False
    # Different IP has independent bucket
    assert lim.allow("ip2", limit=2, window_seconds=60.0) is True


def test_public_live_llm_guard_blocks_anonymous_and_allows_demo(client):
    rate_limiter.reset()
    locked_cfg = Settings(
        _env_file=None,
        app_env="production",
        cors_origins="https://reviewx.example.com",
        enable_public_live_llm=False,
        public_api_key="super-secret-demo-token-12345",
        gemini_api_key="",
        llm_rate_limit_per_minute=2,
    )
    client.app.dependency_overrides[get_settings] = lambda: locked_cfg
    try:
        # 1. Anonymous live LLM request is blocked with HTTP 403 (never consumes Gemini quota)
        r_blocked = client.post(
            "/api/reviews/code",
            json={"project_name": "anon", "filename": "a.py", "code": "x = 1\n", "use_llm": True},
        )
        assert r_blocked.status_code == 403
        assert "restricted" in r_blocked.json()["detail"].lower()

        # 2. Wrong header key still blocked
        r_wrong = client.post(
            "/api/reviews/code",
            headers={"X-ReviewX-Key": "wrong-key"},
            json={"project_name": "wrong", "filename": "a.py", "code": "x = 1\n", "use_llm": True},
        )
        assert r_wrong.status_code == 403

        # 3. Deterministic demo (use_llm=false) ALWAYS works without any key
        r_demo = client.post("/api/reviews/sample?use_llm=false")
        assert r_demo.status_code == 201
        assert r_demo.json()["llm_used"] is False

        # 4. Valid X-ReviewX-Key passes access guard (missing Gemini key cleanly yields static-only warning)
        r_ok = client.post(
            "/api/reviews/code",
            headers={"X-ReviewX-Key": "super-secret-demo-token-12345"},
            json={"project_name": "auth", "filename": "a.py", "code": "x = 1\n", "use_llm": True},
        )
        assert r_ok.status_code == 201
        assert "super-secret-demo-token-12345" not in r_ok.text
    finally:
        client.app.dependency_overrides.pop(get_settings, None)
        rate_limiter.reset()


def test_llm_rate_limit_returns_429(client):
    rate_limiter.reset()
    cfg = Settings(
        _env_file=None,
        enable_public_live_llm=True,
        gemini_api_key="",
        llm_rate_limit_per_minute=1,
    )
    client.app.dependency_overrides[get_settings] = lambda: cfg
    try:
        r1 = client.post(
            "/api/reviews/code",
            json={"project_name": "rl1", "filename": "a.py", "code": "x = 1\n", "use_llm": True},
        )
        assert r1.status_code == 201
        r2 = client.post(
            "/api/reviews/code",
            json={"project_name": "rl2", "filename": "a.py", "code": "x = 1\n", "use_llm": True},
        )
        assert r2.status_code == 429
        assert r2.headers.get("retry-after") == "60"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)
        rate_limiter.reset()
