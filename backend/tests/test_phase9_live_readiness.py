"""Phase 9 tests: provider defaults, Config D live token telemetry,
Config B zero-static isolation, and Python 3.14 raw enum serialization.
"""

from app.benchmarking.live_validator import validate_live_provider
from app.services.llm_service import LLMProvider, ProviderCallResult


def test_live_validator_supports_gemini_and_rejects_removed_providers(test_settings):
    g = validate_live_provider(test_settings, provider_name="gemini")
    o = validate_live_provider(test_settings, provider_name="openai")
    a = validate_live_provider(test_settings, provider_name="anthropic")
    assert g["model"] == test_settings.llm_model
    assert g["ready_for_live"] is False and g["status"] == "missing_credentials"
    assert o["status"] == "unsupported_provider" and o["ready_for_live"] is False
    assert a["status"] == "unsupported_provider" and a["ready_for_live"] is False


def test_config_b_disables_static_and_config_d_records_live_telemetry(client, monkeypatch):
    class _TelemetryStub(LLMProvider):
        provider_name = "stub-live"

        @property
        def is_configured(self) -> bool:
            return True

        @property
        def model_name(self) -> str:
            return "stub-v1"

        def generate_review_json(self, prompt: str) -> str:
            return '{"summary":"clean","findings":[]}'

        def generate_json_with_metadata(self, prompt: str, system_instruction: str | None = None) -> ProviderCallResult:
            _ = (prompt, system_instruction)
            return ProviderCallResult(
                text='{"summary":"clean","findings":[]}',
                prompt_tokens=200,
                completion_tokens=50,
                total_tokens=250,
                usage_is_actual=True,
            )

    monkeypatch.setattr(
        "app.benchmarking.experiment_runner.build_provider_for_agent",
        lambda settings, provider_name=None, model_name=None: _TelemetryStub(settings),
    )

    emp = client.get("/api/benchmark/presets/empirical").json()

    # Config B (Single LLM Only): must emit 0 static findings when LLM returns []
    eb = client.post(
        "/api/benchmark/experiments",
        json={"name": "P9 Config B Isolation", "dataset_id": "ds-sample-v1", "configurations": [emp[1]], "run_count": 1},
    ).json()
    rb = client.post(f"/api/benchmark/experiments/{eb['experiment_id']}/run").json()
    assert rb["status"] == "completed"
    mb = rb["aggregates"][0]["metrics"]
    assert mb["tp"] == 0 and mb["fp"] == 0 and mb["fn"] == 21

    # Config D (Repo Intel + Single LLM): must record real token usage & AI latency from metrics.llm_telemetry
    ed = client.post(
        "/api/benchmark/experiments",
        json={"name": "P9 Config D Telemetry", "dataset_id": "ds-sample-v1", "configurations": [emp[3]], "run_count": 1},
    ).json()
    rd = client.post(f"/api/benchmark/experiments/{ed['experiment_id']}/run").json()
    assert rd["status"] == "completed"
    cld = rd["aggregates"][0]["cost_latency"]
    assert cld["token_usage_source"] == "provider_reported"
    assert cld["input_tokens"] == 200 and cld["output_tokens"] == 50 and cld["total_tokens"] == 250
    assert cld["ai_only_duration_ms"] >= 1

    # Rule analysis severity keys must be raw enum values (never 'Severity.LOW' / 'Severity.HIGH')
    ra = client.get(f"/api/benchmark/experiments/{ed['experiment_id']}/rule-analysis").json()
    for r in ra["rules"]:
        for sev_key in r["severity_distribution"]:
            assert not sev_key.startswith("Severity."), f"Raw enum leaked: {sev_key}"
