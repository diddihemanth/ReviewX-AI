"""Sample project defect detection and ground-truth isolation tests."""

import json
from pathlib import Path

from app.utils.file_handler import load_sample_project_files


def test_sample_loader_excludes_ground_truth_file(test_settings):
    files = load_sample_project_files(test_settings.sample_project_dir, test_settings)
    paths = [f.path for f in files]
    assert all("ground_truth" not in p.lower() for p in paths)
    assert "app/auth.py" in paths
    assert "app/data_processor.py" in paths
    assert "app/billing.py" in paths
    assert "app/utils.py" in paths


def test_sample_review_detects_major_known_defects(client):
    gt_path = Path(__file__).resolve().parents[2] / "sample_project" / "ground_truth.json"
    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    assert len(gt["defects"]) >= 15

    resp = client.post("/api/reviews/sample?use_llm=false")
    assert resp.status_code == 201
    report = resp.json()

    # Verify ground_truth.json was never analyzed or included in source snapshots
    assert all("ground_truth" not in sf["path"] for sf in report["source_files"])
    assert report["files_analyzed"] == 7

    rules = {f["rule_id"] for f in report["findings"] if f.get("rule_id")}
    expected_static_rules = {
        "AST-SQLI",
        "AST-WEAK-HASH",
        "AST-SILENT-EXCEPT",
        "AST-SHELL-INJECTION",
        "AST-DANGEROUS-EVAL",
        "AST-DIV-BY-ZERO-LEN",
        "AST-DIV-BY-ZERO-PARAM",
        "AST-INEFFICIENT-LOOP",
        "AST-BARE-EXCEPT",
        "AST-SHADOWED-ELIF",
        "AST-TRUTHY-OR",
        "AST-UNREACHABLE",
        "AST-MUTABLE-DEFAULT",
        "AST-TAUTOLOGY-RANGE",
        "AST-UNINITIALIZED-VAR",
    }
    missing = expected_static_rules - rules
    assert not missing, f"Sample AST analyzer missed expected defects: {missing}"
    assert report["severity_counts"]["Critical"] >= 3
    assert report["severity_counts"]["High"] >= 5
