"""Phase 15 live Gemini optimization benchmark runner on the same 26 BugsInPy bugs.

Compares:
  A — Phase 14 baseline reference (read directly from SQLite; never overwritten!)
  B — Gemini Structured Output Only (responseSchema + bounded JSON retry, no static)
  C — Structured Output + Function-Scoped Context (AST + Repo Intel w/ imports & priority)
  D — Structured Output + Context + Improved Verification (Multi-Agent w/ deterministic complexity short-circuit)
  E — Full Optimized ReviewX AI Pipeline (Static + Repo Intel + Multi-Agent + Improved Verification + responseSchema)

Wait: To keep comparison cleanly separated and cost-efficient:
  - p15-B = Gemini Only + responseSchema + JSON retry (replaces p14-B directly!)
  - p15-C = Static (fixed `%` AST) + Gemini + responseSchema (replaces p14-C directly!)
  - p15-D = Fixed AST + Improved Function-Scoped Context + Gemini + responseSchema (replaces p14-D directly!)
  - p15-E = Full Optimized Pipeline: Fixed AST + Improved Context + Multi-Agent + Improved Verifier + responseSchema (replaces p14-E directly!)
  - p15-A = Fixed `%` AST Static Only (compares directly vs p14-A!)

Usage:
    python backend/benchmarks/run_phase15_live.py --pilot --tag p15_pilot5
    python backend/benchmarks/run_phase15_live.py --full --configs A,B,C,D --tag p15_full26_abcd
    python backend/benchmarks/run_phase15_live.py --full --configs E --tag p15_full26_e
"""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import time
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.benchmarking.experiment_runner import create_experiment, run_experiment
from app.benchmarking.live_validator import validate_live_provider
from app.benchmarking.prompt_registry import compute_prompt_bundle_checksum
from app.benchmarking.schemas import (
    ConfigPreset,
    ExperimentCreateRequest,
    MatchingConfig,
    MatchingRuleType,
    ReviewerConfigSpec,
)
from app.core.config import get_settings
from app.database.connection import SessionLocal, init_db
from app.models.benchmark import (
    Dataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
)

PILOT_BUG_NAMES = [
    "BugsInPy PySnooper #1",
    "BugsInPy httpie #1",     # Caught `%` formatting AST bug in Phase 14!
    "BugsInPy tqdm #4",       # Failed Malformed LLM JSON in Phase 14!
    "BugsInPy tqdm #7",       # Failed Malformed LLM JSON on B/C/D in Phase 14!
    "BugsInPy sanic #4",      # Single-file semantic bug
]


def build_phase15_configs(model_name: str, selected: List[str]) -> List[ReviewerConfigSpec]:
    all_cfgs: Dict[str, ReviewerConfigSpec] = {
        "A": ReviewerConfigSpec(
            config_id="p15-A",
            preset=ConfigPreset.A_STATIC,
            label="Optimized Static AST (%-format fix)",
            description="LEGB Python AST with `%` string-formatting false-positive fix.",
            use_static_analysis=True,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=False,
            provider="deterministic",
            model="ast-v2.1-legb",
            prompt_version="static-legb-v2.1",
            use_mock_when_unconfigured=False,
        ),
        "B": ReviewerConfigSpec(
            config_id="p15-B",
            preset=ConfigPreset.B_SINGLE_LLM,
            label="Gemini Structured Output Only",
            description="Standalone Gemini with strict responseSchema + bounded JSON retry.",
            use_static_analysis=False,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="single-v1.1-schema",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
        "C": ReviewerConfigSpec(
            config_id="p15-C",
            preset=ConfigPreset.C_REPO_INTEL,
            label="Static AST + Gemini Structured Output",
            description="Fixed AST merged with Gemini using strict responseSchema + JSON retry.",
            use_static_analysis=True,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="single-v1.1-schema",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
        "D": ReviewerConfigSpec(
            config_id="p15-D",
            preset=ConfigPreset.D_MULTI_AGENT,
            label="Structured Output + Function-Scoped Context",
            description="Fixed AST + import-preserving function-scoped repo context + responseSchema.",
            use_static_analysis=True,
            use_repository_context=True,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="repo-single-v1.1-ctx",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
        "E": ReviewerConfigSpec(
            config_id="p15-E",
            preset=ConfigPreset.E_MULTI_AGENT_VERIFY,
            label="Full Optimized Pipeline (MA + Improved Verify)",
            description="Fixed AST + function-scoped context + Multi-Agent + deterministic complexity short-circuit + responseSchema.",
            use_static_analysis=True,
            use_repository_context=True,
            use_multi_agent=True,
            enable_verification=True,
            enable_test_generation=False,
            execution_mode="sequential",
            max_concurrency=1,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="ma-verify-v1.1-opt",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
    }
    return [all_cfgs[k] for k in selected if k in all_cfgs]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run genuine Phase 15 live Gemini optimization benchmark.")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--configs", default="A,B,C,D,E")
    parser.add_argument("--tag", default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--sleep-between", type=float, default=0.8)
    args = parser.parse_args()

    selected = [x.strip().upper() for x in args.configs.split(",") if x.strip().upper() in ("A", "B", "C", "D", "E")]
    if not selected:
        print("ERROR: invalid --configs")
        return 1

    settings = get_settings()
    readiness = validate_live_provider(settings, provider_name="gemini", model_name=settings.llm_model, probe_connectivity=True)
    print("LIVE READINESS:", json.dumps(readiness, indent=2))
    if not readiness.get("ready_for_live"):
        print("BLOCKED: Gemini live provider unavailable. Mock fallback disabled.")
        return 2

    prompt_sha = compute_prompt_bundle_checksum()
    init_db()
    db = SessionLocal()
    try:
        q = db.query(Dataset).filter(Dataset.is_synthetic == 0, Dataset.name.like("BugsInPy %"))
        if not args.full:
            q = q.filter(Dataset.name.in_(PILOT_BUG_NAMES))
        datasets = q.order_by(Dataset.name).all()
        tag = args.tag or ("p15_full26" if args.full else "p15_pilot5")
        cfgs = build_phase15_configs(readiness["model"], selected)
        print(f"PHASE 15 [{tag}]: {len(datasets)} bugs | configs={selected} | model={readiness['model']} | prompt_sha={prompt_sha[:12]}")

        exp_ids: List[str] = []
        for idx, ds in enumerate(datasets, start=1):
            exp_name = f"Phase 15 Live ({tag}): {ds.name}"
            existing = None
            if args.resume:
                existing = (
                    db.query(Experiment)
                    .filter(Experiment.name == exp_name, Experiment.dataset_id == ds.id)
                    .order_by(Experiment.created_at.desc())
                    .first()
                )
            if existing is not None:
                exp_id = existing.id
                if existing.status == "completed":
                    print(f"[{idx}/{len(datasets)}] SKIP completed {ds.name} ({exp_id})")
                    exp_ids.append(exp_id)
                    continue
                print(f"[{idx}/{len(datasets)}] RESUME {ds.name} ({exp_id})")
                done = run_experiment(db, exp_id, settings, skip_completed=True)
            else:
                req = ExperimentCreateRequest(
                    name=exp_name,
                    description=f"Phase 15 optimized live Gemini ({readiness['model']}) run. Prompt SHA-256: {prompt_sha}.",
                    research_question="Do responseSchema, AST % fix, function-scoped context, and improved verification beat Phase 14 on BugsInPy?",
                    dataset_id=ds.id,
                    configurations=cfgs,
                    matching_config=MatchingConfig(
                        rule_type=MatchingRuleType.LINE_WINDOW,
                        line_tolerance=2,
                        exclude_code_quality_observations=True,
                        rule_version="matcher-v1.0",
                    ),
                    run_count=1,
                    random_seed=42,
                    notes=f"phase15_tag={tag}; prompt_bundle_sha256={prompt_sha}; response_schema=enabled; live_only=true",
                )
                created = create_experiment(db, req, settings)
                exp_id = created.experiment_id
                done = run_experiment(db, exp_id, settings)

            exp_ids.append(exp_id)
            print(
                f"[{idx}/{len(datasets)}] {ds.name}: status={done.status} nature={done.execution_nature} "
                f"runs={done.runs_completed}/{done.runs_total} failed={done.runs_failed}"
            )
            if done.failure_details:
                for fd in done.failure_details[:3]:
                    print(f"    FAIL: {fd}")
            if idx < len(datasets) and args.sleep_between > 0:
                time.sleep(args.sleep_between)

        # Quick aggregate printout directly from SQLite
        out_dir = ROOT / "docs" / "evaluation" / "baseline"
        out_dir.mkdir(parents=True, exist_ok=True)
        by_cfg: Dict[str, Dict[str, Any]] = {}
        csv_rows: List[Dict[str, Any]] = []
        failed_rows: List[Dict[str, Any]] = []
        malformed_count: Dict[str, int] = {}

        for eid in exp_ids:
            exp = db.query(Experiment).filter(Experiment.id == eid).first()
            ds = db.query(Dataset).filter(Dataset.id == exp.dataset_id).first()
            c_map = {c.id: (c.spec_json or {}) for c in db.query(ExperimentConfiguration).filter(ExperimentConfiguration.experiment_id == eid).all()}
            for run in db.query(ExperimentRun).filter(ExperimentRun.experiment_id == eid).all():
                spec = c_map.get(run.config_id, {})
                cid = str(spec.get("config_id") or run.config_id)
                if run.status != "completed":
                    failed_rows.append({"dataset": ds.name, "config_id": cid, "error": run.error_message})
                    if run.error_message and "json" in run.error_message.lower():
                        malformed_count[cid] = malformed_count.get(cid, 0) + 1
                    continue
                b = by_cfg.setdefault(cid, {"label": spec.get("label", cid), "done": 0, "tp": 0, "fp": 0, "fn": 0, "tok": 0, "in_tok": 0, "out_tok": 0, "lats": []})
                m = run.metrics_json or {}
                cl = run.cost_latency_json or {}
                b["done"] += 1
                b["tp"] += int(m.get("tp") or 0)
                b["fp"] += int(m.get("fp") or 0)
                b["fn"] += int(m.get("fn") or 0)
                b["lats"].append(int(cl.get("total_duration_ms") or run.duration_ms or 0))
                if cl.get("token_usage_source") == "provider_reported":
                    b["in_tok"] += int(cl.get("input_tokens") or 0)
                    b["out_tok"] += int(cl.get("output_tokens") or 0)
                    b["tok"] += int(cl.get("total_tokens") or 0)
                csv_rows.append({
                    "experiment_id": eid, "dataset_name": ds.name, "dataset_checksum": exp.dataset_checksum,
                    "config_id": cid, "status": run.status, "tp": m.get("tp", 0), "fp": m.get("fp", 0), "fn": m.get("fn", 0),
                    "precision": m.get("precision", 0.0), "recall": m.get("recall", 0.0), "f1": m.get("f1", 0.0),
                    "duration_ms": int(cl.get("total_duration_ms") or 0),
                    "input_tokens": cl.get("input_tokens"), "output_tokens": cl.get("output_tokens"), "total_tokens": cl.get("total_tokens"),
                })

        print(f"\n=== PHASE 15 [{tag}] SUMMARY ===")
        summary_out = {}
        for cid in sorted(by_cfg):
            b = by_cfg[cid]
            p = round(b["tp"] / (b["tp"] + b["fp"]), 4) if (b["tp"] + b["fp"]) else 0.0
            r = round(b["tp"] / (b["tp"] + b["fn"]), 4) if (b["tp"] + b["fn"]) else 0.0
            f1 = round(2 * p * r / (p + r), 4) if (p + r) else 0.0
            med = round(statistics.median(b["lats"]), 1) if b["lats"] else 0.0
            summary_out[cid] = {**b, "precision": p, "recall": r, "f1": f1, "median_ms": med, "malformed_failures": malformed_count.get(cid, 0)}
            summary_out[cid].pop("lats", None)
            print(f"  {cid}: done={b['done']} TP={b['tp']} FP={b['fp']} FN={b['fn']} P={p:.4f} R={r:.4f} F1={f1:.4f} malformed={malformed_count.get(cid,0)} tok={b['tok']} med_ms={med}")

        (out_dir / f"{tag}.json").write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(), "tag": tag, "model": readiness["model"], "prompt_sha256": prompt_sha, "configs": summary_out, "failed": failed_rows}, indent=2), encoding="utf-8")
        if csv_rows:
            with (out_dir / f"{tag}.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys())); w.writeheader(); w.writerows(csv_rows)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
