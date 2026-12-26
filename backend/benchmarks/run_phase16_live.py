"""Phase 16 repeated live Gemini verification-mode benchmark runner on BugsInPy.

Compares three verification policies under identical dataset checksums, model, prompts, and matchers:
  A — hard_reject (Phase 15 baseline policy w/ reason-first schema)
  B — soft_downgrade (routes plausible unproven findings to Needs Human Review)
  C — calibrated (concrete disproof / style / complexity stay Rejected; self-contradictions & unproven risks -> Needs Human Review)

STRICT SAFETY:
- Gemini-only, zero mock fallback.
- Never overwrites Phase 14/15 historical experiments.
- Resume-safe per (dataset, repeat, mode).
- Generates SQLite-backed JSON/CSV exports including Verified / Needs Human Review / Rejected counts.

Usage:
    python backend/benchmarks/run_phase16_live.py --pilot --repeats 1 --tag p16_pilot
    python backend/benchmarks/run_phase16_live.py --full --modes A,B,C --repeat-index 1 --tag p16_r1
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
    BenchmarkPrediction,
    Dataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
)

PILOT_BUG_NAMES = [
    "BugsInPy PySnooper #2",   # Performance candidate rejected in P15-E v2
    "BugsInPy PySnooper #3",   # Security candidate rejected in P14-E
    "BugsInPy tqdm #1",        # Famous self-contradiction rejection in P15-E v2!
    "BugsInPy httpie #4",      # Semantic Host header bug
    "BugsInPy sanic #4",       # SERVER_NAME None bug
]

MODE_MAP = {
    "A": ("p16-A-hard", "hard_reject", "Hard Reject (Baseline Policy)"),
    "B": ("p16-B-soft", "soft_downgrade", "Soft Downgrade (Needs Human Review)"),
    "C": ("p16-C-cal", "calibrated", "Calibrated Verification (Reason-First)"),
}


def build_configs(model_name: str, selected: List[str]) -> List[ReviewerConfigSpec]:
    out = []
    for k in selected:
        cid, vmode, label = MODE_MAP[k]
        out.append(
            ReviewerConfigSpec(
                config_id=cid,
                preset=ConfigPreset.E_MULTI_AGENT_VERIFY,
                label=label,
                description=f"Full multi-agent Gemini pipeline using verification_mode={vmode}.",
                use_static_analysis=True,
                use_repository_context=True,
                use_multi_agent=True,
                enable_verification=True,
                verification_mode=vmode,
                enable_test_generation=False,
                execution_mode="sequential",
                max_concurrency=1,
                use_llm=True,
                provider="gemini",
                model=model_name,
                prompt_version=f"ma-verify-v1.2-{vmode}",
                max_retries=2,
                timeout_seconds=90,
                use_mock_when_unconfigured=False,
            )
        )
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 16 live Gemini verification calibration benchmark.")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--modes", default="A,B,C", help="Comma-separated from A,B,C.")
    parser.add_argument("--tag", default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--sleep-between", type=float, default=1.0)
    args = parser.parse_args()

    selected = [x.strip().upper() for x in args.modes.split(",") if x.strip().upper() in MODE_MAP]
    if not selected:
        print("ERROR: invalid --modes")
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
        tag = args.tag or ("p16_full26" if args.full else "p16_pilot5")
        cfgs = build_configs(readiness["model"], selected)
        print(f"PHASE 16 [{tag}]: {len(datasets)} bugs | modes={selected} | model={readiness['model']} | prompt_sha={prompt_sha[:12]}")

        exp_ids: List[str] = []
        for idx, ds in enumerate(datasets, start=1):
            exp_name = f"Phase 16 Live ({tag}): {ds.name}"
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
                    description=f"Phase 16 verification calibration ({','.join(selected)}) on authentic BugsInPy bug. Prompt SHA-256: {prompt_sha}.",
                    research_question="Do soft downgrade or calibrated reason-first verification improve F1 and recall over hard rejection?",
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
                    notes=f"phase16_tag={tag}; prompt_bundle_sha256={prompt_sha}; reason_first_schema=true; live_only=true",
                )
                created = create_experiment(db, req, settings)
                exp_id = created.experiment_id
                done = run_experiment(db, exp_id, settings)

            exp_ids.append(exp_id)
            print(f"[{idx}/{len(datasets)}] {ds.name}: status={done.status} runs={done.runs_completed}/{done.runs_total} failed={done.runs_failed}")
            if done.failure_details:
                for fd in done.failure_details[:3]:
                    print(f"    FAIL: {fd}")
            if idx < len(datasets) and args.sleep_between > 0:
                time.sleep(args.sleep_between)

        # Quick summary from SQLite
        out_dir = ROOT / "docs" / "evaluation" / "verification"
        out_dir.mkdir(parents=True, exist_ok=True)
        by_mode: Dict[str, Dict[str, Any]] = {}
        csv_rows: List[Dict[str, Any]] = []
        for eid in exp_ids:
            exp = db.query(Experiment).filter(Experiment.id == eid).first()
            ds = db.query(Dataset).filter(Dataset.id == exp.dataset_id).first()
            c_map = {c.id: (c.spec_json or {}) for c in db.query(ExperimentConfiguration).filter(ExperimentConfiguration.experiment_id == eid).all()}
            for run in db.query(ExperimentRun).filter(ExperimentRun.experiment_id == eid, ExperimentRun.status == "completed").all():
                spec = c_map.get(run.config_id, {})
                cid = str(spec.get("config_id") or run.config_id)
                b = by_mode.setdefault(cid, {"mode": spec.get("verification_mode"), "done": 0, "tp": 0, "fp": 0, "fn": 0, "verified": 0, "nhr": 0, "rejected": 0, "downgraded": 0, "tok": 0, "lats": []})
                m = run.metrics_json or {}
                cl = run.cost_latency_json or {}
                b["done"] += 1
                b["tp"] += int(m.get("tp") or 0)
                b["fp"] += int(m.get("fp") or 0)
                b["fn"] += int(m.get("fn") or 0)
                b["lats"].append(int(cl.get("total_duration_ms") or 0))
                if cl.get("token_usage_source") == "provider_reported":
                    b["tok"] += int(cl.get("total_tokens") or 0)
                preds = db.query(BenchmarkPrediction).filter(BenchmarkPrediction.run_id == run.id).all()
                v_cnt = nhr_cnt = r_cnt = d_cnt = 0
                for p in preds:
                    pl = p.payload_json or {}
                    st = str(pl.get("verification_status") or "").lower()
                    if p.rejected_by_verification:
                        r_cnt += 1
                    elif "verified" in st:
                        v_cnt += 1
                    elif "review" in st or "insufficient" in st:
                        nhr_cnt += 1
                    if pl.get("was_downgraded"):
                        d_cnt += 1
                b["verified"] += v_cnt; b["nhr"] += nhr_cnt; b["rejected"] += r_cnt; b["downgraded"] += d_cnt
                csv_rows.append({
                    "experiment_id": eid, "tag": tag, "dataset_name": ds.name, "dataset_checksum": exp.dataset_checksum,
                    "config_id": cid, "verification_mode": spec.get("verification_mode"),
                    "tp": m.get("tp", 0), "fp": m.get("fp", 0), "fn": m.get("fn", 0),
                    "precision": m.get("precision", 0.0), "recall": m.get("recall", 0.0), "f1": m.get("f1", 0.0),
                    "verified": v_cnt, "needs_human_review": nhr_cnt, "rejected": r_cnt, "downgraded": d_cnt,
                    "duration_ms": int(cl.get("total_duration_ms") or 0),
                    "input_tokens": cl.get("input_tokens"), "output_tokens": cl.get("output_tokens"), "total_tokens": cl.get("total_tokens"),
                })

        print(f"\n=== PHASE 16 [{tag}] SUMMARY ===")
        summary_out = {}
        for cid in sorted(by_mode):
            b = by_mode[cid]
            p = round(b["tp"] / (b["tp"] + b["fp"]), 4) if (b["tp"] + b["fp"]) else 0.0
            r = round(b["tp"] / (b["tp"] + b["fn"]), 4) if (b["tp"] + b["fn"]) else 0.0
            f1 = round(2 * p * r / (p + r), 4) if (p + r) else 0.0
            med = round(statistics.median(b["lats"]), 1) if b["lats"] else 0.0
            summary_out[cid] = {**b, "precision": p, "recall": r, "f1": f1, "median_ms": med}
            summary_out[cid].pop("lats", None)
            print(f"  {cid} ({b['mode']}): done={b['done']} TP={b['tp']} FP={b['fp']} FN={b['fn']} P={p:.4f} R={r:.4f} F1={f1:.4f} | V={b['verified']} NHR={b['nhr']} REJ={b['rejected']} DOWN={b['downgraded']} | tok={b['tok']} med_ms={med}")

        (out_dir / f"{tag}.json").write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(), "tag": tag, "model": readiness["model"], "prompt_sha256": prompt_sha, "modes": summary_out}, indent=2), encoding="utf-8")
        if csv_rows:
            with (out_dir / f"{tag}.csv").open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys())); w.writeheader(); w.writerows(csv_rows)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
