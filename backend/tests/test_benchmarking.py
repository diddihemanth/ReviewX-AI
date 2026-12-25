"""Comprehensive unit & integration tests for Phase 4 Benchmarking & Research Platform."""

from app.benchmarking.cost_estimator import estimate_cost
from app.benchmarking.dataset_manager import (
    ensure_sample_dataset_registered,
    load_reviewer_files,
    validate_dataset_manifest,
)
from app.benchmarking.ground_truth_matcher import match_predictions_to_ground_truth
from app.benchmarking.metrics_calculator import compute_metrics
from app.benchmarking.schemas import (
    DatasetDefectSpec,
    MatchingConfig,
    MatchingRuleType,
    PredictedFindingRecord,
)
from app.benchmarking.statistical_analysis import (
    compute_run_consistency,
    paired_comparison,
    summarize_values,
)


def _gt(did: str, file_path: str, ls: int, le: int, cat: str = "Logic Error", sev: str = "High", cross: bool = False):
    return DatasetDefectSpec(
        defect_id=did,
        file_path=file_path,
        line_start=ls,
        line_end=le,
        severity=sev,
        category=cat,
        title=f"Defect {did}",
        is_cross_file=cross,
    )


def _pred(fid: str, file_path: str, ls: int, le: int, cat: str = "Logic Error", sev: str = "High", rejected: bool = False):
    return PredictedFindingRecord(
        finding_id=fid,
        file_path=file_path,
        line_start=ls,
        line_end=le,
        category=cat,
        severity=sev,
        title=f"Prediction {fid}",
        rejected_by_verification=rejected,
    )


def test_matcher_one_to_one_duplicates_and_ambiguity():
    gts = [
        _gt("GT-1", "app/a.py", 10, 10, "Security Vulnerability"),
        _gt("GT-2", "app/a.py", 30, 30, "Logic Error"),
    ]
    preds = [
        _pred("P-1", "app/a.py", 10, 10, "Security Vulnerability"),
        _pred("P-2", "app/a.py", 11, 11, "Security Vulnerability"),  # Duplicate for GT-1!
        _pred("P-3", "app/a.py", 30, 30, "Code Quality"),  # Ambiguous category mismatch
        _pred("P-4", "app/a.py", 50, 50, "Logic Error"),  # False positive
        _pred("P-5", "app/a.py", 60, 60, "Code Quality", rejected=True),  # Rejected by verification
    ]
    res = match_predictions_to_ground_truth(preds, gts, MatchingConfig(rule_type=MatchingRuleType.LINE_WINDOW, line_tolerance=2))
    assert res.matched_gt_ids == {"GT-1", "GT-2"}
    assert res.duplicate_pred_ids == ["P-2"]
    assert res.false_positive_ids == ["P-4"]
    assert len(res.ambiguous_items) == 1
    assert res.missed_gt_ids == []


def test_metrics_zero_denominators_and_honest_tn():
    gts = [_gt("GT-1", "a.py", 1, 1, cross=False), _gt("GT-2", "b.py", 1, 1, cross=True)]
    preds = []
    match = match_predictions_to_ground_truth(preds, gts, MatchingConfig())
    m = compute_metrics(matching=match, predictions=preds, ground_truth=gts, negative_examples_count=0)
    assert m.tp == 0 and m.fn == 2 and m.fp == 0
    assert m.precision == 0.0 and m.recall == 0.0 and m.f1 == 0.0
    assert m.tn is None and m.specificity is None and m.false_positive_rate is None

    # With documented negative examples, TN/Specificity/FPR are computed accurately
    m_neg = compute_metrics(matching=match, predictions=[_pred("P1", "a.py", 1, 1)], ground_truth=gts, negative_examples_count=10)
    assert m_neg.tn == 10 and m_neg.specificity == 1.0 and m_neg.false_positive_rate == 0.0


def test_dataset_validation_and_ground_truth_isolation(test_settings):
    # Reviewer files must strictly exclude ground_truth.json
    reviewer_files = load_reviewer_files("sample_project/app", test_settings)
    assert len(reviewer_files) == 7
    assert all("ground_truth" not in f.path.lower() for f in reviewer_files)

    # Duplicate IDs, missing file, and invalid line bounds are rejected
    bad_manifest = {
        "defects": [
            {"id": "D1", "file": "app/auth.py", "line_range": "1-2", "severity": "High", "category": "Security Vulnerability"},
            {"id": "D1", "file": "app/auth.py", "line_range": "3-4", "severity": "High", "category": "Security Vulnerability"},
            {"id": "D2", "file": "app/missing.py", "line_range": "1", "severity": "Low", "category": "Code Quality"},
            {"id": "D3", "file": "app/auth.py", "line_range": "1-999", "severity": "Low", "category": "Code Quality"},
        ]
    }
    report, _, _ = validate_dataset_manifest("sample_project/app", bad_manifest, test_settings)
    assert report.valid is False
    assert any("Duplicate" in e for e in report.errors)
    assert any("missing file" in e for e in report.errors)
    assert any("exceeds" in e for e in report.errors)


def test_cost_estimator_honesty():
    assert estimate_cost(model="gemini-2.5-flash", input_tokens=0, output_tokens=0, token_usage_source="unavailable", execution_nature="deterministic")[:2] == (0.0, 0.0)
    assert estimate_cost(model="gemini-2.5-flash", input_tokens=1000, output_tokens=500, token_usage_source="estimated", execution_nature="mock")[:2] == (None, None)
    est, act, _ = estimate_cost(model="gemini-2.5-flash", input_tokens=1_000_000, output_tokens=1_000_000, token_usage_source="provider_reported", execution_nature="live")
    assert est == act and est == 0.75
    est2, act2, _ = estimate_cost(model="gemini-2.5-flash", input_tokens=1_000_000, output_tokens=0, token_usage_source="estimated", execution_nature="live")
    assert est2 == 0.15 and act2 is None


def test_statistical_analysis_helpers():
    s = summarize_values([0.8, 0.85, 0.9, 0.85], seed=7)
    assert s.sample_size == 4
    assert s.ci_95_low is not None and s.ci_95_high is not None
    assert s.analysis_type == "exploratory"
    assert compute_run_consistency([{"A", "B"}, {"A", "B"}]) == 1.0
    assert compute_run_consistency([{"A", "B"}, {"A", "C"}]) == round(1 / 3, 4)
    pc = paired_comparison("A", [0.7, 0.72], "B", [0.85, 0.88])
    assert pc["delta_mean_f1"] > 0 and pc["statistically_significant"] is False


def test_full_experiment_lifecycle_leaderboard_separation_and_exports(client, db_session, test_settings):
    ensure_sample_dataset_registered(db_session, test_settings)

    datasets = client.get("/api/benchmark/datasets").json()
    assert any(d["dataset_id"] == "ds-sample-v1" and d["total_defect_count"] == 21 for d in datasets)

    presets = client.get("/api/benchmark/presets").json()
    assert [p["preset"] for p in presets] == ["A", "B", "C", "D", "E"]

    # Configure A, C (deterministic) + B, E (opt-in mock) to verify full lifecycle + strict separation
    chosen = []
    for p in presets:
        if p["preset"] in ("A", "C", "D", "E"):
            p["use_mock_when_unconfigured"] = p["use_llm"]
            chosen.append(p)

    create_resp = client.post(
        "/api/benchmark/experiments",
        json={
            "name": "Lifecycle Integration Test",
            "dataset_id": "ds-sample-v1",
            "configurations": chosen,
            "run_count": 2,
            "random_seed": 42,
        },
    )
    assert create_resp.status_code == 201
    exp_id = create_resp.json()["experiment_id"]
    assert create_resp.json()["status"] == "draft"

    run_resp = client.post(f"/api/benchmark/experiments/{exp_id}/run")
    assert run_resp.status_code == 200
    detail = run_resp.json()
    assert detail["status"] == "completed"
    assert detail["execution_nature"] == "mock"
    assert detail["runs_completed"] == 8  # 4 configs * 2 repeated runs

    # Verify E (with verification) achieved higher precision / fewer FP than D (without verification)
    by_preset = {a["preset"]: a for a in detail["aggregates"]}
    assert by_preset["C"]["metrics"]["cross_file_recall"] == 1.0
    assert by_preset["A"]["metrics"]["cross_file_recall"] == 0.0
    assert by_preset["E"]["metrics"]["f1"] >= by_preset["D"]["metrics"]["f1"]

    # Strict fairness: live leaderboard MUST NOT contain mock entries!
    live_lb = client.get("/api/benchmark/leaderboard?dataset_id=ds-sample-v1&dataset_version=1.0.0&execution_nature=live").json()
    assert live_lb["entries"] == []
    mock_lb = client.get("/api/benchmark/leaderboard?dataset_id=ds-sample-v1&dataset_version=1.0.0&execution_nature=mock").json()
    assert len(mock_lb["entries"]) >= 2

    # Error analysis & report exports (Markdown, CSV, JSON)
    ea = client.get(f"/api/benchmark/experiments/{exp_id}/error-analysis")
    assert ea.status_code == 200
    assert len(ea.json()["verification_rejections"]) >= 1

    md = client.get(f"/api/benchmark/experiments/{exp_id}/report?format=markdown")
    csv_r = client.get(f"/api/benchmark/experiments/{exp_id}/report?format=csv")
    js_r = client.get(f"/api/benchmark/experiments/{exp_id}/report?format=json")
    assert md.status_code == 200 and "Reproducibility Information" in md.text
    assert csv_r.status_code == 200 and "experiment_id" in csv_r.text
    assert js_r.status_code == 200 and "error_analysis" in js_r.text

    # Partial failure test: live LLM without key and without mock opt-in fails cleanly without crashing A
    pf_create = client.post(
        "/api/benchmark/experiments",
        json={
            "name": "Partial Failure Test",
            "dataset_id": "ds-sample-v1",
            "configurations": [
                presets[0],  # A: deterministic (succeeds)
                {**presets[1], "use_mock_when_unconfigured": False},  # B: live unconfigured (fails cleanly)
            ],
            "run_count": 1,
        },
    ).json()
    pf_run = client.post(f"/api/benchmark/experiments/{pf_create['experiment_id']}/run").json()
    assert pf_run["status"] == "partially_completed"
    assert pf_run["runs_completed"] == 1 and pf_run["runs_failed"] == 1

    stats = client.get("/api/benchmark/statistics").json()
    assert stats["total_experiments"] == 2
    assert stats["live_scorecards"] == 0
