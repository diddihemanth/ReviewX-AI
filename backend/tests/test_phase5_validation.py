"""Tests for Phase 5 real-world validation, reproducibility, prompt registry, paper draft, and package export."""

import io
import zipfile

from app.benchmarking.live_validator import validate_live_provider
from app.benchmarking.prompt_registry import compute_prompt_bundle_checksum, list_prompt_versions


def test_live_provider_validation_never_falls_back_or_leaks_key(test_settings):
    missing = validate_live_provider(test_settings, provider_name="gemini", model_name="gemini-2.5-flash")
    assert missing["credentials_present"] is False
    assert missing["ready_for_live"] is False
    assert missing["status"] == "missing_credentials"

    bad = validate_live_provider(test_settings, provider_name="invalid_provider")
    assert bad["status"] == "unsupported_provider"
    assert bad["ready_for_live"] is False

    # Even with a configured key, raw key value never appears in response
    with_key = test_settings.model_copy(update={"gemini_api_key": "FAKE_SECRET_XYZ_999"})
    ok = validate_live_provider(with_key, provider_name="gemini", probe_connectivity=False)
    assert ok["credentials_present"] is True
    assert ok["ready_for_live"] is True
    assert "FAKE_SECRET_XYZ_999" not in str(ok)


def test_prompt_registry_returns_checksums():
    prompts = list_prompt_versions()
    assert len(prompts) == 5
    for p in prompts:
        assert len(p["checksum_sha256"]) == 64
        assert p["estimated_tokens"] >= 1
    assert len(compute_prompt_bundle_checksum()) == 64


def test_phase5_api_reproducibility_clone_compare_paper_and_package(client):
    # Live readiness & prompt registry & research design endpoints
    lr = client.get("/api/benchmark/live-readiness?provider=gemini")
    assert lr.status_code == 200
    assert lr.json()["ready_for_live"] is False

    pr = client.get("/api/benchmark/prompts")
    assert pr.status_code == 200
    assert len(pr.json()["prompts"]) == 5

    rd = client.get("/api/benchmark/research-design")
    assert rd.status_code == 200
    assert "RQ1" in rd.text and "Threats to Validity" in rd.text

    # Create & run a deterministic experiment (A & C)
    presets = client.get("/api/benchmark/presets").json()
    det_presets = [p for p in presets if p["preset"] in ("A", "C")]

    exp1 = client.post(
        "/api/benchmark/experiments",
        json={
            "name": "Phase 5 Det Run 1",
            "dataset_id": "ds-sample-v1",
            "configurations": det_presets,
            "run_count": 1,
            "random_seed": 42,
        },
    )
    assert exp1.status_code == 201
    eid1 = exp1.json()["experiment_id"]
    run1 = client.post(f"/api/benchmark/experiments/{eid1}/run")
    assert run1.status_code == 200
    assert run1.json()["execution_nature"] == "deterministic"

    # Reproducibility manifest
    repro = client.get(f"/api/benchmark/experiments/{eid1}/reproducibility")
    assert repro.status_code == 200
    rbody = repro.json()
    assert rbody["exact_reproducibility"] is True
    assert len(rbody["config_checksum_sha256"]) == 64
    assert len(rbody["result_checksum_sha256"]) == 64

    # Clone experiment as immutable new draft and run it
    cloned = client.post(f"/api/benchmark/experiments/{eid1}/clone?name=Cloned%20Run")
    assert cloned.status_code == 201
    eid2 = cloned.json()["experiment_id"]
    assert eid2 != eid1
    assert cloned.json()["status"] == "draft"
    client.post(f"/api/benchmark/experiments/{eid2}/run")

    # Compare both experiments (deterministic bit-for-bit identical!)
    cmp_res = client.get(f"/api/benchmark/experiments/compare?left={eid1}&right={eid2}")
    assert cmp_res.status_code == 200
    cbody = cmp_res.json()
    assert cbody["same_dataset_checksum"] is True
    assert all(d["delta_f1"] == 0.0 for d in cbody["preset_deltas"])

    # Paper draft honesty checks (zero fabricated citations or fake significance!)
    paper = client.get(f"/api/benchmark/experiments/{eid1}/paper")
    assert paper.status_code == 200
    assert "Threats to Validity" in paper.text
    assert "Zero citations are fabricated" in paper.text
    assert "[TODO:" in paper.text

    # Research package ZIP completeness
    pkg = client.get(f"/api/benchmark/experiments/{eid1}/package")
    assert pkg.status_code == 200
    assert pkg.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(pkg.content), "r") as zf:
        names = set(zf.namelist())
        for required in (
            "experiment_config.json",
            "dataset_manifest.json",
            "results.csv",
            "results.json",
            "statistics.json",
            "error_analysis.json",
            "paper_draft.md",
            "REPRODUCIBILITY_README.md",
        ):
            assert required in names, f"Missing {required} in research package ZIP"


def test_dataset_import_blocks_path_traversal(client):
    bad = client.post(
        "/api/benchmark/datasets/import",
        json={
            "name": "Evil Dataset",
            "source_root": "../../etc",
            "manifest": {"defects": []},
        },
    )
    assert bad.status_code == 400
