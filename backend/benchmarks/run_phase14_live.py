"""Phase 14 genuine live Gemini benchmark runner on the authentic BugsInPy dataset.

Configurations (strictly Gemini-only, zero mock fallback):
  A — Static Analysis Baseline (deterministic AST only; no LLM)
  B — Gemini Only (static analysis disabled; single-pass Gemini review)
  C — Static Analysis + Gemini (AST + single-pass Gemini merged)
  D — Repository Intelligence + Gemini (index, symbols, call/dep graphs, cross-file context + Gemini)
  E — Repository Intelligence + Multi-Agent Gemini (Logic, Security, Performance + Verification)

STRICT SAFETY RULES:
- Never substitutes mock output for live inference (use_mock_when_unconfigured=False).
- Probes live Gemini connectivity before executing any experiment.
- Preserves all historical Phase 7/8/9 experiments and scorecards untouched.
- Never executes untrusted repository code or leaks ground-truth labels to reviewers.
- Supports --pilot (5 diverse bugs), --full (all 26 bugs), and --resume (skip completed runs).
- Generates persisted CSV, JSON, and summary artifacts directly from SQLite.

Usage:
    python backend/benchmarks/run_phase14_live.py --pilot
    python backend/benchmarks/run_phase14_live.py --full
    python backend/benchmarks/run_phase14_live.py --full --configs A,B,C,D,E
"""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.benchmarking.experiment_runner import (
    create_experiment,
    run_experiment,
)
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
    BenchmarkMatch,
    BenchmarkPrediction,
    Dataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
)

# Balanced 5-bug pilot spanning 4 repositories, 1 cross-file fix, and 1 true AST undefined-var fix
PILOT_BUG_NAMES = [
    "BugsInPy PySnooper #1",      # Cross-file (pycompat.py + tracer.py)
    "BugsInPy PySnooper #3",      # Single-file clean anchor (true undefined var)
    "BugsInPy cookiecutter #1",   # Single-file clean anchor
    "BugsInPy httpie #4",         # Single-file clean anchor
    "BugsInPy sanic #4",          # Single-file clean anchor
]


def build_phase14_configs(model_name: str, selected: List[str]) -> List[ReviewerConfigSpec]:
    """Build Phase 14 A–E configurations strictly locked to live Gemini (no mock fallback)."""
    all_cfgs: Dict[str, ReviewerConfigSpec] = {
        "A": ReviewerConfigSpec(
            config_id="p14-A",
            preset=ConfigPreset.A_STATIC,
            label="Static Analysis Baseline",
            description="Deterministic LEGB Python AST analysis only (no LLM).",
            use_static_analysis=True,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=False,
            provider="deterministic",
            model="ast-v2-legb",
            prompt_version="static-legb-v2.0",
            use_mock_when_unconfigured=False,
        ),
        "B": ReviewerConfigSpec(
            config_id="p14-B",
            preset=ConfigPreset.B_SINGLE_LLM,
            label="Gemini Only",
            description="Standalone single-pass Gemini review with static analyzer disabled.",
            use_static_analysis=False,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="single-v1.0",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
        "C": ReviewerConfigSpec(
            config_id="p14-C",
            preset=ConfigPreset.C_REPO_INTEL,
            label="Static Analysis + Gemini",
            description="LEGB AST static analysis merged with single-pass Gemini review.",
            use_static_analysis=True,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="single-v1.0",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
        "D": ReviewerConfigSpec(
            config_id="p14-D",
            preset=ConfigPreset.D_MULTI_AGENT,
            label="Repository Intelligence + Gemini",
            description="File index, symbols, call/dependency graphs, and cross-file context + Gemini.",
            use_static_analysis=True,
            use_repository_context=True,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model=model_name,
            prompt_version="repo-single-v1.0",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
        "E": ReviewerConfigSpec(
            config_id="p14-E",
            preset=ConfigPreset.E_MULTI_AGENT_VERIFY,
            label="Repository Intelligence + Multi-Agent Gemini",
            description="Logic, Security, and Performance Gemini agents + Verification Agent over repo context.",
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
            prompt_version="ma-verify-v1.0",
            max_retries=2,
            timeout_seconds=90,
            use_mock_when_unconfigured=False,
        ),
    }
    return [all_cfgs[k] for k in selected if k in all_cfgs]


def _repo_name(dataset_name: str) -> str:
    parts = dataset_name.split()
    return parts[1] if len(parts) >= 2 else dataset_name


def export_phase14_results(
    db,
    experiment_ids: List[str],
    out_dir: Path,
    run_tag: str,
    model_name: str,
    prompt_checksum: str,
) -> Dict[str, Any]:
    """Aggregate exact persisted SQLite metrics (never fabricated) and write JSON + CSV."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    config_totals: Dict[str, Dict[str, Any]] = {}
    repo_totals: Dict[str, Dict[str, Dict[str, int]]] = {}
    category_totals: Dict[str, Dict[str, Dict[str, int]]] = {}
    sev_totals: Dict[str, Dict[str, Dict[str, int]]] = {}
    failed_runs: List[Dict[str, Any]] = []

    for exp_id in experiment_ids:
        exp = db.query(Experiment).filter(Experiment.id == exp_id).first()
        if not exp:
            continue
        ds = db.query(Dataset).filter(Dataset.id == exp.dataset_id).first()
        ds_name = ds.name if ds else exp.dataset_id
        repo = _repo_name(ds_name)
        cfgs = db.query(ExperimentConfiguration).filter(ExperimentConfiguration.experiment_id == exp_id).all()
        cfg_by_id = {c.id: c for c in cfgs}
        runs = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == exp_id).all()

        for run in runs:
            cfg = cfg_by_id.get(run.config_id)
            spec = (cfg.spec_json or {}) if cfg else {}
            cid = str(spec.get("config_id") or run.config_id)
            label = str(spec.get("label") or cid)
            m = run.metrics_json or {}
            cl = run.cost_latency_json or {}

            bucket = config_totals.setdefault(
                cid,
                {
                    "config_id": cid,
                    "label": label,
                    "execution_nature": run.execution_nature,
                    "provider": spec.get("provider", "unknown"),
                    "model": spec.get("model", "unknown"),
                    "prompt_version": spec.get("prompt_version", "unknown"),
                    "bugs_completed": 0,
                    "bugs_failed": 0,
                    "tp": 0,
                    "fp": 0,
                    "fn": 0,
                    "duplicates": 0,
                    "verification_rejected": 0,
                    "hallucinated_paths": 0,
                    "invalid_lines": 0,
                    "total_predictions": 0,
                    "active_predictions": 0,
                    "single_gt": 0,
                    "single_tp": 0,
                    "cross_gt": 0,
                    "cross_tp": 0,
                    "total_duration_ms": 0,
                    "ai_duration_ms": 0,
                    "input_tokens_reported": 0,
                    "output_tokens_reported": 0,
                    "total_tokens_reported": 0,
                    "runs_with_actual_tokens": 0,
                    "estimated_cost_usd_sum": 0.0,
                    "cost_available_runs": 0,
                },
            )

            if run.status != "completed":
                bucket["bugs_failed"] += 1
                failed_runs.append(
                    {
                        "experiment_id": exp_id,
                        "dataset_name": ds_name,
                        "config_id": cid,
                        "label": label,
                        "status": run.status,
                        "error_message": run.error_message,
                    }
                )
                continue

            bucket["bugs_completed"] += 1
            tp = int(m.get("tp") or 0)
            fp = int(m.get("fp") or 0)
            fn = int(m.get("fn") or 0)
            bucket["tp"] += tp
            bucket["fp"] += fp
            bucket["fn"] += fn
            bucket["total_duration_ms"] += int(cl.get("total_duration_ms") or run.duration_ms or 0)
            bucket["ai_duration_ms"] += int(cl.get("ai_only_duration_ms") or run.ai_only_duration_ms or 0)

            tok_src = str(cl.get("token_usage_source") or "")
            in_tok = cl.get("input_tokens")
            out_tok = cl.get("output_tokens")
            tot_tok = cl.get("total_tokens")
            if tok_src == "provider_reported" and (in_tok is not None or out_tok is not None):
                bucket["runs_with_actual_tokens"] += 1
                bucket["input_tokens_reported"] += int(in_tok or 0)
                bucket["output_tokens_reported"] += int(out_tok or 0)
                bucket["total_tokens_reported"] += int(tot_tok if tot_tok is not None else ((in_tok or 0) + (out_tok or 0)))

            est_cost = cl.get("estimated_cost_usd")
            if est_cost is not None:
                bucket["cost_available_runs"] += 1
                bucket["estimated_cost_usd_sum"] += float(est_cost)

            preds = db.query(BenchmarkPrediction).filter(BenchmarkPrediction.run_id == run.id).all()
            matches = db.query(BenchmarkMatch).filter(BenchmarkMatch.run_id == run.id).all()
            dup_cnt = sum(1 for x in matches if x.decision == "duplicate")
            rej_cnt = sum(1 for p in preds if p.rejected_by_verification)
            hp_cnt = sum(1 for p in preds if (p.payload_json or {}).get("has_invalid_path"))
            il_cnt = sum(1 for p in preds if (p.payload_json or {}).get("has_invalid_line"))
            act_cnt = sum(1 for p in preds if not p.rejected_by_verification)
            bucket["duplicates"] += dup_cnt
            bucket["verification_rejected"] += rej_cnt
            bucket["hallucinated_paths"] += hp_cnt
            bucket["invalid_lines"] += il_cnt
            bucket["total_predictions"] += len(preds)
            bucket["active_predictions"] += act_cnt

            # Repository breakdown
            rb = repo_totals.setdefault(cid, {}).setdefault(repo, {"tp": 0, "fp": 0, "fn": 0, "bugs": 0})
            rb["tp"] += tp
            rb["fp"] += fp
            rb["fn"] += fn
            rb["bugs"] += 1

            # Cross-file vs single-file recall directly from evaluator defects on this run
            from app.benchmarking.dataset_manager import load_evaluator_defects
            gt_all = load_evaluator_defects(db, exp.dataset_id)
            gt_strict = [d for d in gt_all if not d.exclude_from_strict] or gt_all
            matched_gt_ids = {x.ground_truth_id for x in matches if x.decision in ("true_positive", "ambiguous") and x.ground_truth_id}
            for d in gt_strict:
                if d.is_cross_file:
                    bucket["cross_gt"] += 1
                    if d.defect_id in matched_gt_ids:
                        bucket["cross_tp"] += 1
                else:
                    bucket["single_gt"] += 1
                    if d.defect_id in matched_gt_ids:
                        bucket["single_tp"] += 1
                cb = category_totals.setdefault(cid, {}).setdefault(d.category, {"tp": 0, "total": 0})
                cb["total"] += 1
                if d.defect_id in matched_gt_ids:
                    cb["tp"] += 1
                sb = sev_totals.setdefault(cid, {}).setdefault(d.severity, {"tp": 0, "total": 0})
                sb["total"] += 1
                if d.defect_id in matched_gt_ids:
                    sb["tp"] += 1

            rows.append(
                {
                    "experiment_id": exp_id,
                    "dataset_id": exp.dataset_id,
                    "dataset_name": ds_name,
                    "dataset_checksum": exp.dataset_checksum,
                    "repository": repo,
                    "config_id": cid,
                    "label": label,
                    "execution_nature": run.execution_nature,
                    "status": run.status,
                    "tp": tp,
                    "fp": fp,
                    "fn": fn,
                    "precision": m.get("precision", 0.0),
                    "recall": m.get("recall", 0.0),
                    "f1": m.get("f1", 0.0),
                    "duplicates": dup_cnt,
                    "verification_rejected": rej_cnt,
                    "hallucinated_paths": hp_cnt,
                    "invalid_lines": il_cnt,
                    "duration_ms": int(cl.get("total_duration_ms") or run.duration_ms or 0),
                    "ai_duration_ms": int(cl.get("ai_only_duration_ms") or run.ai_only_duration_ms or 0),
                    "token_usage_source": tok_src,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "total_tokens": tot_tok,
                    "estimated_cost_usd": est_cost,
                }
            )

    summary_configs: List[Dict[str, Any]] = []
    for cid in sorted(config_totals.keys()):
        b = config_totals[cid]
        tp, fp, fn = b["tp"], b["fp"], b["fn"]
        prec = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
        rec = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
        f1 = round((2 * prec * rec) / (prec + rec), 4) if (prec + rec) > 0 else 0.0
        tot_p = max(1, b["total_predictions"])
        act_p = max(1, b["active_predictions"])
        summary_configs.append(
            {
                **b,
                "micro_precision": prec,
                "micro_recall": rec,
                "micro_f1": f1,
                "single_file_recall": round(b["single_tp"] / b["single_gt"], 4) if b["single_gt"] else None,
                "cross_file_recall": round(b["cross_tp"] / b["cross_gt"], 4) if b["cross_gt"] else None,
                "duplicate_rate": round(b["duplicates"] / act_p, 4) if b["active_predictions"] else 0.0,
                "verification_rejection_rate": round(b["verification_rejected"] / tot_p, 4) if b["total_predictions"] else 0.0,
                "hallucinated_path_rate": round(b["hallucinated_paths"] / tot_p, 4) if b["total_predictions"] else 0.0,
                "invalid_line_rate": round(b["invalid_lines"] / tot_p, 4) if b["total_predictions"] else 0.0,
                "unsupported_finding_rate": round(fp / act_p, 4) if b["active_predictions"] else 0.0,
                "avg_duration_ms": round(b["total_duration_ms"] / b["bugs_completed"], 1) if b["bugs_completed"] else None,
                "repo_breakdown": repo_totals.get(cid, {}),
                "category_recall": category_totals.get(cid, {}),
                "severity_recall": sev_totals.get(cid, {}),
                "estimated_cost_usd_total": round(b["estimated_cost_usd_sum"], 6) if b["cost_available_runs"] else None,
            }
        )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_tag": run_tag,
        "provider": "gemini",
        "model": model_name,
        "prompt_bundle_sha256": prompt_checksum,
        "matching_policy": "line_window (tolerance=±2, exclude_code_quality_observations=true, strict 1-to-1)",
        "experiment_ids": experiment_ids,
        "configs": summary_configs,
        "failed_runs": failed_runs,
        "per_bug_runs": rows,
    }

    json_path = out_dir / f"phase14_bugsinpy_{run_tag}.json"
    csv_path = out_dir / f"phase14_bugsinpy_{run_tag}.csv"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    fieldnames = [
        "experiment_id", "dataset_id", "dataset_name", "dataset_checksum", "repository",
        "config_id", "label", "execution_nature", "status", "tp", "fp", "fn",
        "precision", "recall", "f1", "duplicates", "verification_rejected",
        "hallucinated_paths", "invalid_lines", "duration_ms", "ai_duration_ms",
        "token_usage_source", "input_tokens", "output_tokens", "total_tokens", "estimated_cost_usd",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)

    print(f"WROTE JSON: {json_path}")
    print(f"WROTE CSV:  {csv_path}")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Run genuine Phase 14 live Gemini evaluation on BugsInPy.")
    parser.add_argument("--pilot", action="store_true", help="Run 5-bug pilot.")
    parser.add_argument("--full", action="store_true", help="Run all 26 BugsInPy bugs.")
    parser.add_argument("--configs", default="A,B,C,D,E", help="Comma-separated configs from A,B,C,D,E.")
    parser.add_argument("--tag", default=None, help="Run tag (e.g. pilot5 or full26).")
    parser.add_argument("--resume", action="store_true", help="Resume existing Phase 14 experiments with the same tag.")
    parser.add_argument("--sleep-between", type=float, default=1.0, help="Seconds to pause between bugs to avoid rate bursts.")
    args = parser.parse_args()

    selected = [x.strip().upper() for x in args.configs.split(",") if x.strip().upper() in ("A", "B", "C", "D", "E")]
    if not selected:
        print("ERROR: No valid configs specified (choose from A,B,C,D,E).")
        return 1

    settings = get_settings()
    readiness = validate_live_provider(settings, provider_name="gemini", model_name=settings.llm_model, probe_connectivity=True)
    print("LIVE READINESS:", json.dumps(readiness, indent=2))
    if not readiness.get("ready_for_live"):
        print("\nBLOCKED: Live Gemini provider is not ready. Mock fallback is strictly disabled.")
        return 2

    prompt_checksum = compute_prompt_bundle_checksum()
    init_db()
    db = SessionLocal()
    try:
        query = db.query(Dataset).filter(Dataset.is_synthetic == 0, Dataset.name.like("BugsInPy %"))
        if not args.full:
            query = query.filter(Dataset.name.in_(PILOT_BUG_NAMES))
        datasets = query.order_by(Dataset.name).all()
        if not datasets:
            print("ERROR: No BugsInPy datasets found in SQLite.")
            return 1

        mode_label = args.tag or ("full26" if args.full else "pilot5")
        configs = build_phase14_configs(readiness["model"], selected)
        print(f"PHASE 14 [{mode_label}]: {len(datasets)} bugs | configs={selected} | model={readiness['model']} | prompt_sha={prompt_checksum[:12]}")

        exp_ids: List[str] = []
        for idx, ds in enumerate(datasets, start=1):
            exp_name = f"Phase 14 Live ({mode_label}): {ds.name}"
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
                    description=(
                        f"Genuine live Google Gemini ({readiness['model']}) evaluation on authentic BugsInPy bug. "
                        f"Prompt bundle SHA-256: {prompt_checksum}."
                    ),
                    research_question="How do standalone Gemini, static+Gemini, repo-intel+Gemini, and multi-agent Gemini perform on authentic BugsInPy bugs?",
                    dataset_id=ds.id,
                    configurations=configs,
                    matching_config=MatchingConfig(
                        rule_type=MatchingRuleType.LINE_WINDOW,
                        line_tolerance=2,
                        exclude_code_quality_observations=True,
                        rule_version="matcher-v1.0",
                    ),
                    run_count=1,
                    random_seed=42,
                    notes=f"phase14_tag={mode_label}; prompt_bundle_sha256={prompt_checksum}; live_only=true; mock_fallback=disabled",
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

        summary = export_phase14_results(
            db=db,
            experiment_ids=exp_ids,
            out_dir=ROOT / "docs" / "evaluation" / "bugs_in_py",
            run_tag=mode_label,
            model_name=readiness["model"],
            prompt_checksum=prompt_checksum,
        )
        print("\n=== AGGREGATE SUMMARY ===")
        for c in summary["configs"]:
            print(
                f"  {c['config_id']} ({c['label']}): done={c['bugs_completed']} fail={c['bugs_failed']} "
                f"TP={c['tp']} FP={c['fp']} FN={c['fn']} "
                f"P={c['micro_precision']:.4f} R={c['micro_recall']:.4f} F1={c['micro_f1']:.4f} "
                f"CF_R={c['cross_file_recall']} tok={c['total_tokens_reported']} avg_ms={c['avg_duration_ms']}"
            )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
