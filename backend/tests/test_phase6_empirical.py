"""Comprehensive automated tests for Phase 6 empirical validation, BugsInPy adapter,
ground-truth isolation, rejected-output preservation, agent contributions, and prompt ablation.
"""

import io
import zipfile

from app.benchmarking.bugfix_gt_adapter import (
    assert_no_evaluator_leakage,
    extract_ground_truth_from_patch,
)
from app.benchmarking.dataset_acquisition import parse_bugsinpy_kv
from app.benchmarking.ground_truth_matcher import match_predictions_to_ground_truth
from app.benchmarking.schemas import (
    DatasetDefectSpec,
    MatchingConfig,
    MatchingRuleType,
    PredictedFindingRecord,
)
from app.core.config import PROJECT_ROOT
from app.models.benchmark import BenchmarkPrediction, ExperimentRun
from app.services.llm_service import LLMProvider, ProviderCallResult, format_files_for_prompt
from app.utils.file_handler import ExtractedFile


SAMPLE_BUGGY_CODE = """def compute_discount(price, pct):
    if pct < 0:
        return 0
    return price * (pct / 100.0)


def helper_ok(x):
    return x + 1
"""

SAMPLE_FIXED_CODE = """def compute_discount(price, pct):
    if pct < 0:
        return 0
    FIXED_SENTINEL_MARKER_991 = price * (1.0 - pct / 100.0)
    return FIXED_SENTINEL_MARKER_991


def helper_ok(x):
    return x + 1
"""

SAMPLE_PATCH = """diff --git a/pkg/pricing.py b/pkg/pricing.py
--- a/pkg/pricing.py
+++ b/pkg/pricing.py
@@ -1,5 +1,6 @@
 def compute_discount(price, pct):
     if pct < 0:
         return 0
-    return price * (pct / 100.0)
+    FIXED_SENTINEL_MARKER_991 = price * (1.0 - pct / 100.0)
+    return FIXED_SENTINEL_MARKER_991
diff --git a/tests/test_pricing.py b/tests/test_pricing.py
--- a/tests/test_pricing.py
+++ b/tests/test_pricing.py
@@ -1,2 +1,3 @@
 def test_discount():
+    assert True
     pass
"""


def test_bugsinpy_kv_and_patch_gt_extraction_with_ambiguity():
    kv = parse_bugsinpy_kv(
        'buggy_commit_id="aaa111"\nfixed_commit_id="bbb222"\npython_version="3.11"\n# comment\n'
    )
    assert kv["buggy_commit_id"] == "aaa111"
    assert kv["fixed_commit_id"] == "bbb222"
    assert kv["python_version"] == "3.11"

    ext = extract_ground_truth_from_patch(
        SAMPLE_PATCH,
        defect_id_prefix="BIP-DEMO-1",
        buggy_sources={"pkg/pricing.py": SAMPLE_BUGGY_CODE},
        description="Returns discount amount instead of discounted price",
    )
    assert ext.test_files_skipped == ["tests/test_pricing.py"]
    assert len(ext.candidates) == 1
    cand = ext.candidates[0]
    assert cand.file_path == "pkg/pricing.py"
    assert cand.line_start == 4 and cand.line_end == 4
    assert cand.modified_function == "compute_discount"
    assert cand.ambiguous is False
    assert cand.exclude_from_strict is False

    # Pure addition patch must be flagged ambiguous & excluded from strict line scoring
    pure_add = """--- a/pkg/pricing.py
+++ b/pkg/pricing.py
@@ -1,3 +1,4 @@
 def compute_discount(price, pct):
+    if price is None: return 0
     if pct < 0:
"""
    add_ext = extract_ground_truth_from_patch(pure_add, buggy_sources={"pkg/pricing.py": SAMPLE_BUGGY_CODE})
    assert add_ext.ambiguous_count == 1
    assert add_ext.excluded_from_strict_count == 1
    assert add_ext.candidates[0].ambiguous is True
    assert "Pure-addition" in add_ext.candidates[0].ambiguity_reason

    # Whitespace/comment-only removal must also be flagged ambiguous
    comment_diff = """--- a/pkg/pricing.py
+++ b/pkg/pricing.py
@@ -1,3 +1,3 @@
 def compute_discount(price, pct):
-    # old comment
+    # new comment
     if pct < 0:
"""
    cmt_ext = extract_ground_truth_from_patch(comment_diff)
    assert cmt_ext.ambiguous_count == 1
    assert cmt_ext.candidates[0].exclude_from_strict is True


def test_strict_non_leakage_isolation():
    buggy_files = [ExtractedFile(path="pkg/pricing.py", content=SAMPLE_BUGGY_CODE, size_bytes=len(SAMPLE_BUGGY_CODE), line_count=9)]
    prompt_text, _, _ = format_files_for_prompt(buggy_files)
    violations = assert_no_evaluator_leakage(
        prompt_text,
        forbidden_fixed_snippets=["FIXED_SENTINEL_MARKER_991"],
        forbidden_defect_ids=["BIP-DEMO-1"],
        forbidden_commit_ids=["bbb222fixedcommit"],
        forbidden_gt_titles=["Returns discount amount instead of discounted price"],
    )
    assert violations == []

    # Leakage detector MUST catch injected fixed snippet or diff marker
    bad_prompt = prompt_text + "\n@@ -1,3 +1,4 @@\nFIXED_SENTINEL_MARKER_991"
    caught = assert_no_evaluator_leakage(bad_prompt, forbidden_fixed_snippets=["FIXED_SENTINEL_MARKER_991"])
    assert len(caught) >= 2


def test_function_level_matching_preserves_one_to_one():
    gts = [
        DatasetDefectSpec(
            defect_id="G1",
            file_path="pkg/pricing.py",
            line_start=4,
            line_end=4,
            severity="High",
            category="Logic Error",
            title="Discount error",
            modified_function="compute_discount",
        )
    ]
    preds = [
        PredictedFindingRecord(
            finding_id="P1",
            file_path="pkg/pricing.py",
            line_start=1,
            line_end=2,
            category="Logic Error",
            severity="High",
            title="Bug inside compute_discount",
            description="Wrong return value in compute_discount.",
        ),
        PredictedFindingRecord(
            finding_id="P2",
            file_path="pkg/pricing.py",
            line_start=2,
            line_end=3,
            category="Logic Error",
            severity="Medium",
            title="Duplicate note on compute_discount",
        ),
    ]
    res = match_predictions_to_ground_truth(
        preds, gts, MatchingConfig(rule_type=MatchingRuleType.FUNCTION_LEVEL, line_tolerance=2)
    )
    assert res.matched_gt_ids == {"G1"}
    # Matcher greedily credits the closer overlapping prediction (P2 on L2-3 vs G1 on L4)
    assert res.matched_pred_to_gt == {"P2": "G1"}
    assert res.duplicate_pred_ids == ["P1"]
    assert res.false_positive_ids == []


def test_bugsinpy_import_immutability_and_isolation_guards(client):
    # Create an isolated temporary fixture strictly inside workspace and clean up afterwards
    base = PROJECT_ROOT / "datasets" / "_phase6_test_tmp"
    buggy_dir = base / "buggy" / "pkg"
    fixed_dir = base / "fixed" / "pkg"
    try:
        buggy_dir.mkdir(parents=True, exist_ok=True)
        fixed_dir.mkdir(parents=True, exist_ok=True)
        (buggy_dir / "pricing.py").write_text(SAMPLE_BUGGY_CODE, encoding="utf-8")
        (fixed_dir / "pricing.py").write_text(SAMPLE_FIXED_CODE, encoding="utf-8")

        # Reject acquisition when fixed_source_root is inside buggy_source_root
        bad_iso = client.post(
            "/api/benchmark/datasets/import-bugsinpy",
            json={
                "name": "Bad Isolation Fixture",
                "version": "1.0.0",
                "project_name": "demo",
                "bug_id": "1",
                "buggy_source_root": "datasets/_phase6_test_tmp/buggy",
                "fixed_source_root": "datasets/_phase6_test_tmp/buggy",
                "patch_text": SAMPLE_PATCH,
                "is_synthetic": True,
            },
        )
        assert bad_iso.status_code == 400

        # Reject path traversal
        bad_path = client.post(
            "/api/benchmark/datasets/import-bugsinpy",
            json={
                "name": "Traversal Fixture",
                "project_name": "demo",
                "bug_id": "2",
                "buggy_source_root": "../../etc",
                "patch_text": SAMPLE_PATCH,
            },
        )
        assert bad_path.status_code == 400

        # Valid synthetic BugsInPy-format snapshot import
        ok = client.post(
            "/api/benchmark/datasets/import-bugsinpy",
            json={
                "name": "Phase 6 Test Snapshot",
                "version": "1.0.0",
                "project_name": "demo",
                "bug_id": "1",
                "buggy_source_root": "datasets/_phase6_test_tmp/buggy",
                "fixed_source_root": "datasets/_phase6_test_tmp/fixed",
                "bug_info_text": 'buggy_commit_id="aaa111"\nfixed_commit_id="bbb222"\npython_version="3.11"\n',
                "project_info_text": 'github_url="https://github.com/example/demo"\n',
                "patch_text": SAMPLE_PATCH,
                "defect_description": "Returns discount amount instead of discounted price",
                "is_synthetic": True,
            },
        )
        assert ok.status_code == 201
        body = ok.json()
        ds_id = body["dataset"]["dataset_id"]
        rep = body["report"]
        assert rep["fixed_code_excluded"] is True
        assert rep["buggy_revision"] == "aaa111"
        assert rep["fixed_revision"] == "bbb222"
        assert len(rep["buggy_checksum"]) == 64
        assert len(rep["fixed_checksum"]) == 64
        assert rep["buggy_checksum"] != rep["fixed_checksum"]

        # Re-importing identical name+version must fail (immutable datasets!)
        dup = client.post(
            "/api/benchmark/datasets/import-bugsinpy",
            json={
                "name": "Phase 6 Test Snapshot",
                "version": "1.0.0",
                "project_name": "demo",
                "bug_id": "1",
                "buggy_source_root": "datasets/_phase6_test_tmp/buggy",
                "patch_text": SAMPLE_PATCH,
                "is_synthetic": True,
            },
        )
        assert dup.status_code == 400

        # Defects report returns evaluator metadata cleanly
        drep = client.get(f"/api/benchmark/datasets/{ds_id}/defects-report")
        assert drep.status_code == 200
        assert drep.json()["total_defects"] == 1
        assert drep.json()["defects"][0]["modified_function"] == "compute_discount"
    finally:
        import shutil
        if base.exists():
            shutil.rmtree(base)


def test_empirical_presets_guide_patch_preview_and_prompt_ablation(client, db_session, monkeypatch):
    # Acquisition guide served
    guide = client.get("/api/benchmark/datasets/acquisition-guide")
    assert guide.status_code == 200
    assert "BugsInPy" in guide.text and "Strict Evaluator / Reviewer Isolation" in guide.text

    # Patch preview endpoint
    prev = client.post(
        "/api/benchmark/datasets/inspect-patch",
        json={"patch_text": SAMPLE_PATCH, "defect_id_prefix": "PREV", "buggy_sources": {"pkg/pricing.py": SAMPLE_BUGGY_CODE}},
    )
    assert prev.status_code == 200
    assert prev.json()["candidates"][0]["modified_function"] == "compute_discount"

    # Phase 6 empirical presets (A-F) coexist with Phase 4/5 presets (A-E)
    emp = client.get("/api/benchmark/presets/empirical").json()
    assert len(emp) == 6
    assert emp[1]["use_static_analysis"] is False  # Pure Single LLM Only!
    assert [p["preset"] for p in client.get("/api/benchmark/presets").json()] == ["A", "B", "C", "D", "E"]

    # Test rejected-output preservation on malformed JSON from a provider
    class _BrokenProvider(LLMProvider):
        provider_name = "broken-test"

        @property
        def is_configured(self) -> bool:
            return True

        @property
        def model_name(self) -> str:
            return "broken-v1"

        def generate_review_json(self, prompt: str) -> str:
            return "NOT_VALID_JSON{{{"

        def generate_json_with_metadata(self, prompt: str, system_instruction: str | None = None) -> ProviderCallResult:
            _ = (prompt, system_instruction)
            return ProviderCallResult(text=self.generate_review_json(prompt), usage_is_actual=False)

    monkeypatch.setattr(
        "app.benchmarking.experiment_runner.build_provider_for_agent",
        lambda settings, provider_name=None, model_name=None: _BrokenProvider(settings),
    )

    exp = client.post(
        "/api/benchmark/experiments",
        json={
            "name": "Malformed Output Audit Test",
            "dataset_id": "ds-sample-v1",
            "configurations": [emp[1]],  # Pure Single LLM Only
            "run_count": 1,
        },
    )
    assert exp.status_code == 201
    eid = exp.json()["experiment_id"]
    res = client.post(f"/api/benchmark/experiments/{eid}/run").json()
    assert res["status"] == "failed"
    assert res["runs_failed"] == 1

    rej = client.get(f"/api/benchmark/experiments/{eid}/rejected-outputs").json()
    assert len(rej) == 1
    assert rej[0]["reason"] == "malformed_json"
    assert "NOT_VALID_JSON" in rej[0]["raw_excerpt"]

    # Verify accidental valid-defect rejection tracking in agent contributions
    run_ok = ExperimentRun(
        id="erun-contrib-1",
        experiment_id=eid,
        config_id=f"{eid}-emp-B",
        run_number=2,
        status="completed",
        execution_nature="mock",
        duration_ms=50,
    )
    db_session.add(run_ok)
    db_session.flush()
    db_session.add(
        BenchmarkPrediction(
            run_id=run_ok.id,
            finding_id="F-ACC-REJ",
            file_path="app/billing.py",
            line_start=10,
            line_end=10,
            category="Logic Error",
            severity="High",
            title="Discount returns discount amount",
            confidence=0.85,
            rejected_by_verification=1,
            payload_json={"detected_by": ["logic_reviewer"]},
        )
    )
    db_session.commit()

    contrib = client.get(f"/api/benchmark/experiments/{eid}/agent-contributions").json()
    assert len(contrib) == 1
    assert contrib[0]["agent_name"] == "logic_reviewer"
    assert contrib[0]["verification_rejected"] == 1
    assert contrib[0]["valid_defects_rejected"] == 1

    # Verify paper draft & ZIP package include Phase 6 artifacts
    paper = client.get(f"/api/benchmark/experiments/{eid}/paper")
    assert paper.status_code == 200
    assert "Multi-Agent Contribution Analysis" in paper.text
    assert "Preserved rejected/invalid model outputs: 1" in paper.text

    pkg = client.get(f"/api/benchmark/experiments/{eid}/package")
    with zipfile.ZipFile(io.BytesIO(pkg.content), "r") as zf:
        assert "agent_contributions.json" in zf.namelist()
        assert "rejected_outputs.json" in zf.namelist()

    # Prompt ablation endpoint returns honest split warning
    ab = client.get("/api/benchmark/prompt-ablation?dataset_id=ds-sample-v1")
    assert ab.status_code == 200


def test_phase7_live_single_llm_records_tokens_and_repo_intel_raises_on_error(client, monkeypatch):
    """Regression test for Phase 7 pre-experiment audit blockers #1 and #2."""
    class _UsageProvider(LLMProvider):
        provider_name = "usage-test"

        @property
        def is_configured(self) -> bool:
            return True

        @property
        def model_name(self) -> str:
            return "usage-v1"

        def generate_review_json(self, prompt: str) -> str:
            return '{"summary":"ok","findings":[]}'

        def generate_json_with_metadata(self, prompt: str, system_instruction: str | None = None) -> ProviderCallResult:
            _ = (prompt, system_instruction)
            return ProviderCallResult(
                text='{"summary":"ok","findings":[]}',
                prompt_tokens=123,
                completion_tokens=45,
                total_tokens=168,
                usage_is_actual=True,
            )

    class _FailingProvider(LLMProvider):
        provider_name = "failing-live"

        @property
        def is_configured(self) -> bool:
            return True

        @property
        def model_name(self) -> str:
            return "fail-v1"

        def generate_review_json(self, prompt: str) -> str:
            raise RuntimeError("Simulated live provider failure")

        def generate_json_with_metadata(self, prompt: str, system_instruction: str | None = None) -> ProviderCallResult:
            raise RuntimeError("Simulated live provider failure")

    emp = client.get("/api/benchmark/presets/empirical").json()

    # Blocker #2: Config B (Single LLM Only) preserves provider-reported tokens & AI latency
    monkeypatch.setattr(
        "app.benchmarking.experiment_runner.build_provider_for_agent",
        lambda settings, provider_name=None, model_name=None: _UsageProvider(settings),
    )
    e1 = client.post(
        "/api/benchmark/experiments",
        json={"name": "P7 Token Test", "dataset_id": "ds-sample-v1", "configurations": [emp[1]], "run_count": 1},
    ).json()
    r1 = client.post(f"/api/benchmark/experiments/{e1['experiment_id']}/run").json()
    assert r1["status"] == "completed"
    cl = r1["aggregates"][0]["cost_latency"]
    assert cl["token_usage_source"] == "provider_reported"
    assert cl["input_tokens"] == 123 and cl["output_tokens"] == 45 and cl["total_tokens"] == 168
    assert cl["ai_only_duration_ms"] >= 1

    # Blocker #1: Config D (Repo Intel + Single LLM) does NOT silently swallow live provider errors
    monkeypatch.setattr(
        "app.benchmarking.experiment_runner.build_provider_for_agent",
        lambda settings, provider_name=None, model_name=None: _FailingProvider(settings),
    )
    e2 = client.post(
        "/api/benchmark/experiments",
        json={"name": "P7 No Silent Fallback Test", "dataset_id": "ds-sample-v1", "configurations": [emp[3]], "run_count": 1},
    ).json()
    r2 = client.post(f"/api/benchmark/experiments/{e2['experiment_id']}/run").json()
    assert r2["status"] == "failed"
    assert r2["runs_failed"] == 1
    assert any("Simulated live provider failure" in d for d in r2["failure_details"])
