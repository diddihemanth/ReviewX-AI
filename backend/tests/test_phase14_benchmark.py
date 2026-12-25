"""Phase 14 regression tests for live Gemini BugsInPy benchmarking safety and integrity."""

import json
import httpx

from app.benchmarking.cost_estimator import estimate_cost
from app.benchmarking.dataset_manager import ensure_sample_dataset_registered, load_reviewer_files
from app.benchmarking.experiment_runner import (
    cancel_experiment,
    create_experiment,
    run_experiment,
)
from app.benchmarking.ground_truth_matcher import match_predictions_to_ground_truth
from app.benchmarking.metrics_calculator import compute_metrics
from app.benchmarking.schemas import (
    ConfigPreset,
    DatasetDefectSpec,
    ExperimentCreateRequest,
    MatchingConfig,
    MatchingRuleType,
    PredictedFindingRecord,
    ReviewerConfigSpec,
)
from app.models.benchmark import Dataset, Experiment, ExperimentRun
from app.services.llm_service import ProviderCallResult


def _sample_single_cfg(**overrides) -> ReviewerConfigSpec:
    data = dict(
        config_id="t-B",
        preset=ConfigPreset.B_SINGLE_LLM,
        label="Gemini Only",
        use_static_analysis=False,
        use_repository_context=False,
        use_multi_agent=False,
        use_llm=True,
        provider="gemini",
        model="gemini-3.5-flash-lite",
        use_mock_when_unconfigured=False,
    )
    data.update(overrides)
    return ReviewerConfigSpec(**data)


def test_live_eval_never_falls_back_to_mock_when_key_missing(db_session, test_settings):
    ds = ensure_sample_dataset_registered(db_session, test_settings)
    cfg = _sample_single_cfg(use_mock_when_unconfigured=False)
    req = ExperimentCreateRequest(
        name="Phase14 No Mock Fallback",
        dataset_id=ds.dataset_id,
        configurations=[cfg],
        run_count=1,
    )
    exp = create_experiment(db_session, req, test_settings)
    done = run_experiment(db_session, exp.experiment_id, test_settings)
    assert done.status == "failed"
    assert done.execution_nature == "live"
    assert done.runs_completed == 0
    assert done.runs_failed == 1
    assert any("mock fallback is disabled" in f.lower() for f in done.failure_details)


def test_reviewer_files_isolated_from_ground_truth(db_session, test_settings):
    ds = ensure_sample_dataset_registered(db_session, test_settings)
    row = db_session.query(Dataset).filter(Dataset.id == ds.dataset_id).first()
    files = load_reviewer_files(row.source_root, test_settings)
    assert files
    for f in files:
        assert "ground_truth" not in f.path.lower()


def test_experiment_dataset_checksum_and_cancellation(db_session, test_settings):
    ds = ensure_sample_dataset_registered(db_session, test_settings)
    req = ExperimentCreateRequest(
        name="Phase14 Checksum & Cancel",
        dataset_id=ds.dataset_id,
        configurations=[
            ReviewerConfigSpec(
                config_id="t-A",
                preset=ConfigPreset.A_STATIC,
                label="Static",
                use_static_analysis=True,
                use_llm=False,
                provider="deterministic",
                model="ast-v1",
            )
        ],
        run_count=1,
    )
    exp = create_experiment(db_session, req, test_settings)
    assert exp.dataset_checksum == ds.checksum
    assert len(exp.dataset_checksum) == 64
    assert cancel_experiment(db_session, exp.experiment_id) is True
    row = db_session.query(Experiment).filter(Experiment.id == exp.experiment_id).first()
    assert row.status == "cancelled"


def test_experiment_resume_skips_completed_runs(db_session, test_settings):
    ds = ensure_sample_dataset_registered(db_session, test_settings)
    req = ExperimentCreateRequest(
        name="Phase14 Resume Test",
        dataset_id=ds.dataset_id,
        configurations=[
            ReviewerConfigSpec(
                config_id="t-A",
                preset=ConfigPreset.A_STATIC,
                label="Static",
                use_static_analysis=True,
                use_llm=False,
                provider="deterministic",
                model="ast-v1",
            ),
            _sample_single_cfg(use_mock_when_unconfigured=False),
        ],
        run_count=1,
    )
    exp = create_experiment(db_session, req, test_settings)
    first = run_experiment(db_session, exp.experiment_id, test_settings)
    assert first.status == "partially_completed"
    assert first.runs_completed == 1
    assert first.runs_failed == 1
    first_completed_id = (
        db_session.query(ExperimentRun)
        .filter(ExperimentRun.experiment_id == exp.experiment_id, ExperimentRun.status == "completed")
        .first()
        .id
    )

    # Resume with skip_completed=True: original completed run ID must be preserved
    resumed = run_experiment(db_session, exp.experiment_id, test_settings, skip_completed=True)
    assert resumed.status == "partially_completed"
    completed_ids = [
        r.id
        for r in db_session.query(ExperimentRun)
        .filter(ExperimentRun.experiment_id == exp.experiment_id, ExperimentRun.status == "completed")
        .all()
    ]
    assert first_completed_id in completed_ids
    assert len(completed_ids) == 1


def test_transient_retry_only_retries_retryable_errors(db_session, test_settings, monkeypatch):
    ds = ensure_sample_dataset_registered(db_session, test_settings)
    live_cfg = test_settings.model_copy(update={"gemini_api_key": "AIzaSyTESTKEYRETRY123456"})
    calls = {"n": 0}

    class _FlakyProvider:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"
        is_configured = True

        def generate_json_with_metadata(self, prompt: str, system_instruction=None):
            calls["n"] += 1
            if calls["n"] == 1:
                req = httpx.Request("POST", "https://example.test")
                raise httpx.HTTPStatusError("rate limited", request=req, response=httpx.Response(429, request=req))
            return ProviderCallResult(
                text=json.dumps({"summary": "ok", "findings": []}),
                prompt_tokens=100,
                completion_tokens=20,
                total_tokens=120,
                usage_is_actual=True,
            )

    import app.benchmarking.experiment_runner as er_mod
    monkeypatch.setattr(er_mod, "build_provider_for_agent", lambda *a, **kw: _FlakyProvider())
    monkeypatch.setattr(er_mod.time, "sleep", lambda _s: None)

    req = ExperimentCreateRequest(
        name="Phase14 Retry Test",
        dataset_id=ds.dataset_id,
        configurations=[_sample_single_cfg(max_retries=2)],
        run_count=1,
    )
    exp = create_experiment(db_session, req, live_cfg)
    done = run_experiment(db_session, exp.experiment_id, live_cfg)
    assert done.status == "completed"
    assert calls["n"] == 2
    assert done.aggregates[0].cost_latency.token_usage_source == "provider_reported"
    assert done.aggregates[0].cost_latency.input_tokens == 100
    assert done.aggregates[0].cost_latency.output_tokens == 20


def test_matching_duplicates_metrics_and_honest_cost():
    gt = [
        DatasetDefectSpec(
            defect_id="GT-1",
            title="Zero division",
            description="div by 0",
            category="Runtime Exception",
            severity="High",
            file_path="a.py",
            line_start=10,
            line_end=10,
        )
    ]
    preds = [
        PredictedFindingRecord(
            finding_id="P-1", file_path="a.py", line_start=10, line_end=10,
            category="Runtime Exception", severity="High", title="Zero division",
        ),
        PredictedFindingRecord(
            finding_id="P-2", file_path="a.py", line_start=10, line_end=10,
            category="Runtime Exception", severity="High", title="Duplicate zero division",
        ),
        PredictedFindingRecord(
            finding_id="P-3", file_path="a.py", line_start=50, line_end=50,
            category="Logic Error", severity="Low", title="False alarm",
        ),
    ]
    m_res = match_predictions_to_ground_truth(
        preds, gt, MatchingConfig(rule_type=MatchingRuleType.LINE_WINDOW, line_tolerance=2)
    )
    assert len(m_res.matched_gt_ids) == 1
    assert len(m_res.duplicate_pred_ids) == 1
    assert len(m_res.false_positive_ids) == 1
    metrics = compute_metrics(matching=m_res, predictions=preds, ground_truth=gt, negative_examples_count=0)
    assert metrics.tp == 1
    assert metrics.fp == 1
    assert metrics.fn == 0
    assert metrics.tn is None
    assert metrics.specificity is None
    assert metrics.false_positive_rate is None
    assert metrics.precision == 0.5
    assert metrics.recall == 1.0

    # No fabricated cost when model has no verified pricing entry
    est, act, note = estimate_cost(
        model="gemini-3.5-flash-lite",
        input_tokens=1000,
        output_tokens=200,
        token_usage_source="provider_reported",
        execution_nature="live",
    )
    assert est is None and act is None
    assert "no reference pricing" in note.lower()


def test_multi_agent_live_fails_when_all_agents_fail(db_session, test_settings, monkeypatch):
    ds = ensure_sample_dataset_registered(db_session, test_settings)
    live_cfg = test_settings.model_copy(update={"gemini_api_key": "AIzaSyTESTKEYMA123456"})

    class _AlwaysFailProvider:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"
        is_configured = True

        def generate_json_with_metadata(self, prompt: str, system_instruction=None):
            req = httpx.Request("POST", "https://example.test")
            raise httpx.HTTPStatusError("unauthorized", request=req, response=httpx.Response(401, request=req))

    import app.benchmarking.experiment_runner as er_mod
    monkeypatch.setattr(er_mod, "build_provider_for_agent", lambda *a, **kw: _AlwaysFailProvider())

    cfg = ReviewerConfigSpec(
        config_id="t-E",
        preset=ConfigPreset.E_MULTI_AGENT_VERIFY,
        label="Multi-Agent Live",
        use_static_analysis=True,
        use_repository_context=True,
        use_multi_agent=True,
        enable_verification=True,
        enable_test_generation=False,
        execution_mode="sequential",
        use_llm=True,
        provider="gemini",
        model="gemini-3.5-flash-lite",
        use_mock_when_unconfigured=False,
    )
    req = ExperimentCreateRequest(
        name="Phase14 MA Honest Failure",
        dataset_id=ds.dataset_id,
        configurations=[cfg],
        run_count=1,
    )
    exp = create_experiment(db_session, req, live_cfg)
    done = run_experiment(db_session, exp.experiment_id, live_cfg)
    assert done.status == "failed"
    assert done.runs_completed == 0
    assert done.runs_failed == 1
    assert any("all live gemini reviewer agents failed" in f.lower() for f in done.failure_details)
