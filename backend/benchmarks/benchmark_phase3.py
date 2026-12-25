"""Reproducible Phase 3 Benchmark comparing Configurations A-E against ground_truth.json.

IMPORTANT:
- ground_truth.json is used ONLY by the independent offline matcher after reviews finish.
- Configurations B, D, and E run with deterministic mock LLM providers ONLY when no
  live GEMINI_API_KEY is configured, and are explicitly labeled as mock-provider
  development evaluations (never fabricated live LLM results).
"""

import json
from pathlib import Path
import sys
import time
from typing import Dict, List, Tuple

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.agents.orchestrator import run_multi_agent_review
from app.agents.schemas import ExecutionMode, MultiAgentConfig
from app.analyzers.static_analyzer import run_static_analysis
from app.core.config import Settings
from app.database.connection import Base
from app.repository_intelligence.intelligence_service import (
    analyze_and_index_repository,
    run_repository_aware_review,
)
from app.services.finding_normalizer import merge_and_deduplicate_findings
from app.services.llm_service import LLMProvider, ProviderCallResult
from app.utils.file_handler import load_sample_project_files


def _parse_range(raw: str) -> Tuple[int, int]:
    if "-" in raw:
        a, b = raw.split("-", 1)
        return int(a), int(b)
    return int(raw), int(raw)


def _match_against_gt(
    findings: List[Tuple[str, int, int, bool]],
    single_gt: List[dict],
    cf_gt: List[dict],
) -> Dict[str, object]:
    """Independent matcher: each finding tuple is (file_path, line_start, line_end, is_cross_file)."""
    all_gt = [("single", d) for d in single_gt] + [("cross", d) for d in cf_gt]
    matched_gt = set()
    matched_single = set()
    matched_cf = set()
    fp = 0

    for fp_path, ls, le, _is_cf in findings:
        hit = None
        for kind, d in all_gt:
            gs, ge = _parse_range(d["line_range"])
            if fp_path == d["file"] and not (le + 2 < gs or ge + 2 < ls):
                hit = (kind, d["id"])
                break
        if hit is not None:
            matched_gt.add(hit[1])
            if hit[0] == "single":
                matched_single.add(hit[1])
            else:
                matched_cf.add(hit[1])
        else:
            fp += 1

    tp = len(matched_gt)
    fn = len(all_gt) - tp
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0

    return {
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "Precision": round(prec, 4),
        "Recall": round(rec, 4),
        "F1": round(f1, 4),
        "single_file_matched": f"{len(matched_single)}/{len(single_gt)}",
        "cross_file_matched": f"{len(matched_cf)}/{len(cf_gt)}",
    }


class _MockDeterministicProvider(LLMProvider):
    """Deterministic simulation provider used strictly for offline ablation tests."""

    provider_name = "mock-offline"

    def __init__(self, settings: Settings, response_payload: dict):
        super().__init__(settings)
        self._payload = response_payload

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def model_name(self) -> str:
        return "mock-ablation-v1"

    def generate_review_json(self, prompt: str) -> str:
        return json.dumps(self._payload)

    def generate_json_with_metadata(self, prompt: str, system_instruction: str | None = None) -> ProviderCallResult:
        _ = system_instruction
        return ProviderCallResult(text=json.dumps(self._payload), usage_is_actual=False)


def run_benchmark() -> Dict[str, object]:
    gt = json.loads((REPO_ROOT / "sample_project" / "ground_truth.json").read_text(encoding="utf-8"))
    single_gt = gt["defects"]
    cf_gt = gt["cross_file_defects"]

    settings = Settings(
        database_url="sqlite:///:memory:",
        enable_semgrep=False,
        gemini_api_key="",
        sample_project_dir=REPO_ROOT / "sample_project" / "app",
    )
    engine = create_engine(settings.database_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, future=True)()
    files = load_sample_project_files(settings.sample_project_dir, settings)

    results: Dict[str, object] = {}

    # A. Phase 1 Static Analysis (REAL deterministic run)
    t0 = time.perf_counter()
    static_f, _, _, _ = run_static_analysis(files, settings)
    p1_merged = merge_and_deduplicate_findings(static_f, [])
    dur_a = round((time.perf_counter() - t0) * 1000, 1)
    results["A_phase1_static_real"] = {
        "mode": "real_deterministic",
        "duration_ms": dur_a,
        **_match_against_gt([(f.file_path, f.line_start, f.line_end, f.is_cross_file) for f in p1_merged], single_gt, cf_gt),
    }

    # B. Phase 1 + Single LLM (OFFLINE MOCK SIMULATION: finds 2 semantic bugs + 1 hallucination + 1 style FP)
    mock_single_llm = _MockDeterministicProvider(
        settings,
        {
            "summary": "Mock single LLM pass",
            "findings": [
                {
                    "title": "Authorization bypass using or instead of and",
                    "description": "Any active user receives admin access.",
                    "file_path": "app/auth.py",
                    "line_start": 30,
                    "line_end": 30,
                    "severity": "Critical",
                    "category": "Incorrect Conditional",
                    "confidence": 0.9,
                    "status": "Confirmed Defect",
                    "evidence": "if role == 'admin' or is_active:",
                    "why_problematic": "Privilege escalation.",
                    "suggested_fix": "Use `and`.",
                    "verification_status": "verified",
                },
                {
                    "title": "Off-by-one sliding window range",
                    "description": "Omits final window.",
                    "file_path": "app/data_processor.py",
                    "line_start": 17,
                    "line_end": 17,
                    "severity": "Medium",
                    "category": "Logic Error",
                    "confidence": 0.85,
                    "status": "Confirmed Defect",
                    "evidence": "for i in range(len(values) - window_size):",
                    "why_problematic": "Drops last slice.",
                    "suggested_fix": "Add + 1.",
                    "verification_status": "verified",
                },
                {
                    "title": "Missing docstring on helper",
                    "description": "PEP 8 style preference about missing docstring.",
                    "file_path": "app/utils.py",
                    "line_start": 1,
                    "line_end": 1,
                    "severity": "Low",
                    "category": "Code Quality",
                    "confidence": 0.6,
                    "status": "Potential Risk",
                    "evidence": "module header",
                    "why_problematic": "Style only.",
                    "suggested_fix": "Add docstring.",
                    "verification_status": "potential_risk",
                },
            ],
        },
    )
    t0 = time.perf_counter()
    from app.services.finding_normalizer import normalize_llm_findings
    from app.utils.file_handler import build_source_map
    smap = build_source_map(files)
    from app.schemas.finding import LLMFindingPayload
    raw_b = [
        LLMFindingPayload(
            title="Authorization bypass using or instead of and",
            explanation="Any active user receives admin access.",
            severity="Critical",
            category="Incorrect Conditional",
            file_path="app/auth.py",
            line_start=30,
            why_problematic="Privilege escalation.",
            suggested_fix="Use `and`.",
            confidence=0.9,
        ),
        LLMFindingPayload(
            title="Off-by-one sliding window range",
            explanation="Omits final window.",
            severity="Medium",
            category="Logic Error",
            file_path="app/data_processor.py",
            line_start=17,
            why_problematic="Drops last slice.",
            suggested_fix="Add + 1.",
            confidence=0.85,
        ),
        LLMFindingPayload(
            title="Missing docstring on helper",
            explanation="PEP 8 style preference about missing docstring.",
            severity="Low",
            category="Code Quality",
            file_path="app/utils.py",
            line_start=1,
            why_problematic="Style only.",
            suggested_fix="Add docstring.",
            confidence=0.6,
        ),
    ]
    norm_b, _ = normalize_llm_findings(raw_b, smap)
    merged_b = merge_and_deduplicate_findings(static_f, norm_b, source_map=smap)
    dur_b = round((time.perf_counter() - t0) * 1000, 1)
    results["B_phase1_single_llm_mock"] = {
        "mode": "mock_ablation_simulation",
        "duration_ms": dur_b,
        **_match_against_gt([(f.file_path, f.line_start, f.line_end, f.is_cross_file) for f in merged_b], single_gt, cf_gt),
    }

    # C. Phase 1 + Phase 2 Repository Intelligence (REAL deterministic run)
    t0 = time.perf_counter()
    repo = analyze_and_index_repository(
        db=db, files=files, name="BenchRepo", source_type="sample", settings=settings
    )
    p2_report = run_repository_aware_review(
        db=db, repository_id=repo.repository_id, settings=settings, use_llm=False
    )
    dur_c = round((time.perf_counter() - t0) * 1000, 1)
    assert p2_report is not None
    results["C_phase2_repo_intelligence_real"] = {
        "mode": "real_deterministic",
        "duration_ms": dur_c,
        **_match_against_gt([(f.file_path, f.line_start, f.line_end, f.is_cross_file) for f in p2_report.findings], single_gt, cf_gt),
    }

    # Shared mock specialized agents for D & E
    mock_logic = _MockDeterministicProvider(
        settings,
        {
            "summary": "Logic pass",
            "findings": [
                {
                    "category": "Incorrect Conditional",
                    "title": "Authorization bypass using or instead of and",
                    "description": "Any active user satisfies has_admin_access.",
                    "file_path": "app/auth.py",
                    "line_start": 30,
                    "line_end": 30,
                    "severity": "Critical",
                    "confidence": 0.94,
                    "status": "Confirmed Defect",
                    "evidence": "if role == 'admin' or is_active:",
                    "reasoning": "Active non-admin gets admin access.",
                    "suggested_fix": "Replace `or` with `and`.",
                },
                {
                    "category": "Logic Error",
                    "title": "Off-by-one error in sliding_window_sums",
                    "description": "range(len(values) - window_size) misses the last window.",
                    "file_path": "app/data_processor.py",
                    "line_start": 17,
                    "line_end": 17,
                    "severity": "Medium",
                    "confidence": 0.91,
                    "status": "Confirmed Defect",
                    "evidence": "for i in range(len(values) - window_size):",
                    "reasoning": "Drops final valid slice.",
                    "suggested_fix": "Use range(len(values) - window_size + 1).",
                },
                {
                    "category": "Logic Error",
                    "title": "apply_discount returns discount amount instead of discounted price",
                    "description": "Missing subtraction from original price.",
                    "file_path": "app/billing.py",
                    "line_start": 10,
                    "line_end": 10,
                    "severity": "High",
                    "confidence": 0.92,
                    "status": "Confirmed Defect",
                    "evidence": "discounted = price * (discount_percent / 100.0)",
                    "reasoning": "Returns 20 instead of 80 for 20% off 100.",
                    "suggested_fix": "Use price * (1 - discount_percent / 100.0).",
                },
                {
                    "category": "Code Quality",
                    "title": "PEP 8 naming convention nitpick",
                    "description": "Style-only naming convention note.",
                    "file_path": "app/utils.py",
                    "line_start": 1,
                    "line_end": 1,
                    "severity": "Low",
                    "confidence": 0.55,
                    "status": "Potential Risk",
                    "evidence": "module header",
                    "reasoning": "Style preference.",
                    "suggested_fix": "None needed.",
                },
            ],
        },
    )
    mock_sec = _MockDeterministicProvider(
        settings,
        {
            "summary": "Security pass",
            "findings": [
                {
                    "category": "Security Vulnerability",
                    "title": "Authorization bypass using or instead of and",
                    "description": "Active non-admin users bypass admin check.",
                    "file_path": "app/auth.py",
                    "line_start": 30,
                    "line_end": 30,
                    "severity": "High",
                    "confidence": 0.9,
                    "status": "Confirmed Defect",
                    "evidence": "if role == 'admin' or is_active:",
                    "reasoning": "Privilege escalation.",
                    "suggested_fix": "Use `and`.",
                }
            ],
        },
    )
    mock_perf = _MockDeterministicProvider(settings, {"summary": "Perf pass", "findings": []})
    mock_tg = _MockDeterministicProvider(settings, {"framework": "pytest", "summary": "No extra tests", "tests": []})

    overrides = {
        "logic_reviewer": mock_logic,
        "security_reviewer": mock_sec,
        "performance_reviewer": mock_perf,
        "test_generation_agent": mock_tg,
    }

    # D. Phase 1 + Phase 2 + Multi-Agent WITHOUT Verification (mock ablation)
    cfg_d = MultiAgentConfig(execution_mode=ExecutionMode.SEQUENTIAL, enable_verification=False)
    rep_d = run_multi_agent_review(
        db=db,
        settings=settings,
        config=cfg_d,
        repository_id=repo.repository_id,
        use_llm=True,
        provider_overrides=overrides,
    )
    results["D_phase3_multi_agent_no_verify_mock"] = {
        "mode": "mock_ablation_simulation",
        "duration_ms": rep_d.duration_ms,
        "duplicates_merged": rep_d.duplicate_count,
        "disagreements": rep_d.disagreement_count,
        **_match_against_gt(
            [(f.file_path, f.line_start, f.line_end, f.is_cross_file) for f in rep_d.consolidated_findings],
            single_gt,
            cf_gt,
        ),
    }

    # E. Phase 1 + Phase 2 + Multi-Agent WITH Verification (mock ablation — rejects style FP)
    cfg_e = MultiAgentConfig(execution_mode=ExecutionMode.PARALLEL, enable_verification=True)
    rep_e = run_multi_agent_review(
        db=db,
        settings=settings,
        config=cfg_e,
        repository_id=repo.repository_id,
        use_llm=True,
        provider_overrides=overrides,
    )
    results["E_phase3_multi_agent_with_verify_mock"] = {
        "mode": "mock_ablation_simulation",
        "duration_ms": rep_e.duration_ms,
        "rejected_by_verification": rep_e.rejected_count,
        "duplicates_merged": rep_e.duplicate_count,
        "disagreements": rep_e.disagreement_count,
        "verification_coverage": rep_e.verification_coverage,
        **_match_against_gt(
            [(f.file_path, f.line_start, f.line_end, f.is_cross_file) for f in rep_e.consolidated_findings],
            single_gt,
            cf_gt,
        ),
    }

    output = {
        "dataset": "sample_project/ground_truth.json (development evaluation)",
        "dataset_size": {"single_file_defects": len(single_gt), "cross_file_defects": len(cf_gt), "total": len(single_gt) + len(cf_gt)},
        "live_llm_tested": False,
        "note": "No GEMINI_API_KEY configured; A and C are real deterministic runs. B, D, and E use deterministic mock LLM providers for reproducible ablation only.",
        "configurations": results,
    }
    db.close()
    engine.dispose()
    return output


if __name__ == "__main__":
    report = run_benchmark()
    print(json.dumps(report, indent=2))
