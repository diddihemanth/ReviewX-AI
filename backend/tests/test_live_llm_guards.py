"""Regression tests ensuring every live-LLM endpoint enforces ENABLE_PUBLIC_LIVE_LLM."""

from pathlib import Path

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter


def test_default_settings_disable_public_live_llm():
    cfg = Settings(_env_file=None)
    assert cfg.enable_public_live_llm is False


def test_docker_compose_defaults_public_live_llm_false():
    compose_path = Path(__file__).resolve().parents[2] / "docker-compose.yml"
    content = compose_path.read_text(encoding="utf-8")
    assert "ENABLE_PUBLIC_LIVE_LLM: ${ENABLE_PUBLIC_LIVE_LLM:-false}" in content


def test_all_live_llm_endpoints_block_anonymous_and_allow_deterministic_and_authorized(client):
    rate_limiter.reset()
    guard_key = "test-authorized-live-key-98765"
    locked_cfg = Settings(
        _env_file=None,
        app_env="production",
        cors_origins="https://reviewx-ai.vercel.app",
        enable_public_live_llm=False,
        public_api_key=guard_key,
        gemini_api_key="",
        llm_rate_limit_per_minute=20,
        sample_project_dir=Path(__file__).resolve().parents[2] / "sample_project" / "app",
    )
    client.app.dependency_overrides[get_settings] = lambda: locked_cfg
    try:
        # Health reports public live-LLM flag without leaking any secret
        health = client.get("/api/health")
        assert health.status_code == 200
        h_body = health.json()
        assert h_body["public_live_llm_enabled"] is False
        assert guard_key not in health.text

        # Index sample repository (deterministic, no LLM)
        repo_res = client.post("/api/repositories/analyze-sample")
        assert repo_res.status_code == 201
        repo_id = repo_res.json()["repository_id"]

        # Create static-only and live benchmark experiments
        presets = client.get("/api/benchmark/presets").json()
        static_cfg = next(p for p in presets if not p["use_llm"])
        live_cfg = next(p for p in presets if p["use_llm"])

        det_exp = client.post(
            "/api/benchmark/experiments",
            json={
                "name": "Static Only Guard Test",
                "dataset_id": "ds-sample-v1",
                "configurations": [static_cfg],
                "run_count": 1,
            },
        ).json()
        live_exp = client.post(
            "/api/benchmark/experiments",
            json={
                "name": "Live Guard Test",
                "dataset_id": "ds-sample-v1",
                "configurations": [live_cfg],
                "run_count": 1,
            },
        ).json()

        # --- Anonymous live-LLM requests MUST return HTTP 403 ---
        assert client.post(
            f"/api/repositories/{repo_id}/review",
            json={"use_llm": True},
        ).status_code == 403

        assert client.post(
            "/api/multi-agent/review",
            json={"use_sample_repository": True, "use_llm": True},
        ).status_code == 403

        assert client.post(
            f"/api/benchmark/experiments/{live_exp['experiment_id']}/run",
        ).status_code == 403

        assert client.get("/api/settings/provider-diagnostics?provider=gemini&probe=true").status_code == 403
        assert client.get("/api/settings/gemini-models").status_code == 403
        assert client.get("/api/benchmark/live-readiness?provider=gemini&probe=true").status_code == 403
        assert client.post("/api/reviews/sample?use_llm=true").status_code == 403

        # --- Wrong X-ReviewX-Key MUST still return HTTP 403 ---
        bad_hdr = {"X-ReviewX-Key": "incorrect-key"}
        assert client.post(
            f"/api/repositories/{repo_id}/review",
            headers=bad_hdr,
            json={"use_llm": True},
        ).status_code == 403
        assert client.post(
            "/api/multi-agent/review",
            headers=bad_hdr,
            json={"use_sample_repository": True, "use_llm": True},
        ).status_code == 403
        assert client.post(
            f"/api/benchmark/experiments/{live_exp['experiment_id']}/run",
            headers=bad_hdr,
        ).status_code == 403

        # --- Deterministic & non-probing paths MUST remain usable without any key ---
        demo_res = client.post("/api/reviews/sample?use_llm=false")
        assert demo_res.status_code == 201
        assert demo_res.json()["llm_used"] is False
        assert demo_res.json()["total_findings"] > 0

        repo_det = client.post(f"/api/repositories/{repo_id}/review", json={"use_llm": False})
        assert repo_det.status_code == 201
        assert repo_det.json()["llm_used"] is False

        ma_det = client.post(
            "/api/multi-agent/review",
            json={"use_sample_repository": True, "use_llm": False},
        )
        assert ma_det.status_code == 201
        assert ma_det.json()["llm_used"] is False

        exp_det = client.post(f"/api/benchmark/experiments/{det_exp['experiment_id']}/run")
        assert exp_det.status_code == 200
        assert exp_det.json()["status"] == "completed"

        assert client.get("/api/settings/provider-diagnostics?provider=gemini&probe=false").status_code == 200
        assert client.get("/api/benchmark/live-readiness?provider=gemini&probe=false").status_code == 200

        # --- Valid X-ReviewX-Key passes access guard without leaking secret ---
        ok_hdr = {"X-ReviewX-Key": guard_key}
        repo_ok = client.post(
            f"/api/repositories/{repo_id}/review",
            headers=ok_hdr,
            json={"use_llm": True},
        )
        assert repo_ok.status_code == 201
        assert guard_key not in repo_ok.text

        ma_ok = client.post(
            "/api/multi-agent/review",
            headers=ok_hdr,
            json={"use_sample_repository": True, "use_llm": True},
        )
        assert ma_ok.status_code == 201
        assert guard_key not in ma_ok.text

        exp_ok = client.post(
            f"/api/benchmark/experiments/{live_exp['experiment_id']}/run",
            headers=ok_hdr,
        )
        assert exp_ok.status_code == 200
        assert guard_key not in exp_ok.text
    finally:
        client.app.dependency_overrides.pop(get_settings, None)
        rate_limiter.reset()
