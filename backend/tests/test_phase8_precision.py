"""Phase 8 unit & integration tests: LEGB scope-aware undefined names,
defect/risk/quality separation, rule-level FP analysis, and matcher compatibility.
"""

from app.analyzers.ast_analyzer import analyze_file_ast
from app.benchmarking.ground_truth_matcher import match_predictions_to_ground_truth
from app.benchmarking.schemas import (
    DatasetDefectSpec,
    MatchingConfig,
    MatchingRuleType,
    PredictedFindingRecord,
)
from app.utils.file_handler import ExtractedFile


def _ef(code: str, path: str = "mod.py") -> ExtractedFile:
    return ExtractedFile(path=path, content=code, size_bytes=len(code), line_count=len(code.splitlines()))


def _undef_names(code: str) -> list[tuple[str, float, str]]:
    res = analyze_file_ast(_ef(code))
    return [
        (f.title, f.confidence, f.defect_classification)
        for f in res.findings
        if f.rule_id == "AST-UNDEFINED-NAME"
    ]


def test_closure_params_args_kwargs_and_lambdas_have_no_false_positives():
    code = """
class Tracer:
    def __call__(self, function, /, *outer_args, flag=True, **outer_kwargs):
        def simple_wrapper(*args, **kwargs):
            with self:
                fn = lambda a, /, *la, **lkw: (a, la, lkw, function, flag)
                return fn(function(*args, **kwargs))
        return simple_wrapper
"""
    assert _undef_names(code) == []


def test_module_try_for_with_if_import_and_walrus_bindings():
    code = """
import sys
try:
    from collections.abc import Mapping as MapType
except ImportError:
    MapType = dict

if sys.version_info >= (3, 0):
    import json as json_mod

for _k in [1, 2]:
    LAST_VAL = _k

with open(__file__) as fh:
    DATA = fh

def use_all(x):
    if (y := len(x)) > 0:
        return (MapType, json_mod, LAST_VAL, DATA, y)
    return 0
"""
    assert _undef_names(code) == []


def test_comprehension_target_does_not_leak_and_true_undefined_is_still_detected():
    code = """
def f(items):
    ys = [item * 2 for item in items if item > 0]
    ds = {k: v for k, v in enumerate(ys)}
    # Real undefined name outside comprehension scope:
    return (ys, ds, totally_missing_symbol)
"""
    undef = _undef_names(code)
    assert len(undef) == 1
    title, conf, cls = undef[0]
    assert "totally_missing_symbol" in title
    assert conf == 0.72
    assert cls == "potential_risk"


def test_dynamic_namespace_downgrades_undefined_confidence():
    code = """
def dyn_fn(expr):
    return eval(expr) + dynamic_injected_var
"""
    undef = _undef_names(code)
    assert len(undef) == 1
    title, conf, cls = undef[0]
    assert "dynamic_injected_var" in title
    assert conf == 0.55
    assert cls == "potential_risk"


def test_class_body_attr_does_not_mask_bare_undefined_name_inside_method():
    code = """
class Foo:
    CLASS_VAR = 10
    def bar(self):
        return self.CLASS_VAR + CLASS_VAR
"""
    undef = _undef_names(code)
    assert len(undef) == 1
    assert "CLASS_VAR" in undef[0][0]


def test_complexity_is_code_quality_observation_and_excluded_when_configured():
    lines = ["def big(x):"]
    for i in range(16):
        lines.append(f"    if x == {i}: return {i}")
    lines.append("    return -1")
    res = analyze_file_ast(_ef("\n".join(lines)))
    comp = [f for f in res.findings if f.rule_id == "AST-COMPLEXITY"]
    assert len(comp) == 1
    assert comp[0].defect_classification == "code_quality_observation"
    assert comp[0].verification_status == "potential_risk"
    assert comp[0].severity in ("Low", "Medium")

    # MatchingConfig.exclude_code_quality_observations separates quality observations cleanly
    gts = [
        DatasetDefectSpec(
            defect_id="G1", file_path="mod.py", line_start=1, line_end=1, severity="High", category="Logic Error", title="Bug"
        )
    ]
    preds = [
        PredictedFindingRecord(
            finding_id="Q1", file_path="mod.py", line_start=1, line_end=1, category="Code Quality",
            severity="Medium", title="High cyclomatic complexity", rule_id="AST-COMPLEXITY",
            defect_classification="code_quality_observation",
        )
    ]
    r_all = match_predictions_to_ground_truth(preds, gts, MatchingConfig(rule_type=MatchingRuleType.LINE_WINDOW, exclude_code_quality_observations=False))
    r_def = match_predictions_to_ground_truth(preds, gts, MatchingConfig(rule_type=MatchingRuleType.LINE_WINDOW, exclude_code_quality_observations=True))
    assert r_all.matched_gt_ids == {"G1"}
    assert r_def.matched_gt_ids == set()
    assert r_def.false_positive_ids == []


def test_rule_analysis_api_endpoint(client):
    presets = client.get("/api/benchmark/presets").json()
    exp = client.post(
        "/api/benchmark/experiments",
        json={"name": "P8 Rule Analysis Test", "dataset_id": "ds-sample-v1", "configurations": [presets[0]], "run_count": 1},
    ).json()
    eid = exp["experiment_id"]
    client.post(f"/api/benchmark/experiments/{eid}/run")
    ra = client.get(f"/api/benchmark/experiments/{eid}/rule-analysis")
    assert ra.status_code == 200
    body = ra.json()
    assert "by_classification" in body
    assert "confirmed_defect" in body["by_classification"]
    assert "potential_risk" in body["by_classification"]
    assert "code_quality_observation" in body["by_classification"]
    assert len(body["rules"]) >= 1
