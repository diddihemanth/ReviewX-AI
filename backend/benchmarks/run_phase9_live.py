"""Phase 9 live LLM evaluation runner for the authentic BugsInPy dataset.

STRICT SAFETY RULES:
- Never substitutes mock output for live inference (use_mock_when_unconfigured=False).
- Probes provider connectivity BEFORE starting any experiment.
- Preserves all prior Phase 7 and Phase 8 experiments untouched.
- Supports --pilot (5 diverse authentic bugs incl. cross-file) and --full (all 26 BugsInPy bugs).

Usage (after setting GEMINI_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY in .env):
    python backend/benchmarks/run_phase9_live.py --provider gemini --model gemini-2.5-flash --pilot
    python backend/benchmarks/run_phase9_live.py --provider gemini --model gemini-2.5-flash --full --repeats 1
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.benchmarking.experiment_runner import (
    create_experiment,
    empirical_benchmark_presets,
    run_experiment,
)
from app.benchmarking.live_validator import validate_live_provider
from app.benchmarking.schemas import ExperimentCreateRequest, MatchingConfig, MatchingRuleType
from app.core.config import get_settings
from app.database.connection import SessionLocal, init_db
from app.models.benchmark import Dataset

# Balanced 5-bug pilot spanning 4 repositories + 1 cross-file fix + 1 true AST undefined-var fix
PILOT_BUG_NAMES = [
    "BugsInPy PySnooper #1",      # Cross-file (pycompat.py + tracer.py)
    "BugsInPy PySnooper #3",      # Single-file clean anchor (true undefined var)
    "BugsInPy cookiecutter #1",   # Single-file clean anchor
    "BugsInPy httpie #4",         # Single-file clean anchor
    "BugsInPy sanic #4",          # Single-file clean anchor
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run genuine Phase 9 live LLM evaluation on BugsInPy.")
    parser.add_argument("--provider", default="gemini", choices=["gemini"])
    parser.add_argument("--model", default=None)
    parser.add_argument("--pilot", action="store_true", help="Run 5-bug pilot (default).")
    parser.add_argument("--full", action="store_true", help="Run full 26-bug BugsInPy subset.")
    parser.add_argument("--repeats", type=int, default=1, help="Repeated runs per live configuration.")
    args = parser.parse_args()

    settings = get_settings()
    readiness = validate_live_provider(
        settings,
        provider_name=args.provider,
        model_name=args.model,
        probe_connectivity=True,
    )
    print("LIVE READINESS:", json.dumps(readiness, indent=2))
    if not readiness.get("ready_for_live"):
        print("\nBLOCKED: Valid live provider credentials & connectivity are required. Mock fallback is disabled.")
        return 2

    init_db()
    db = SessionLocal()
    try:
        query = db.query(Dataset).filter(Dataset.is_synthetic == 0, Dataset.name.like("BugsInPy %"))
        if not args.full:
            query = query.filter(Dataset.name.in_(PILOT_BUG_NAMES))
        datasets = query.order_by(Dataset.name).all()
        if not datasets:
            print("ERROR: No authentic BugsInPy datasets found in database.")
            return 1

        # Build controlled A-F presets strictly forbidding mock fallback
        presets = []
        for p in empirical_benchmark_presets():
            if p.use_llm:
                presets.append(
                    p.model_copy(
                        update={
                            "provider": readiness["provider"],
                            "model": readiness["model"],
                            "use_mock_when_unconfigured": False,
                        }
                    )
                )
            else:
                presets.append(p)

        mode_label = "Full26" if args.full else "Pilot5"
        print(f"Starting Phase 9 {mode_label}: {len(datasets)} BugsInPy bug(s), configs A-F, repeats={args.repeats}")

        for ds in datasets:
            req = ExperimentCreateRequest(
                name=f"Phase 9 Live ({mode_label}): {ds.name}",
                description=f"Genuine live {readiness['provider']}/{readiness['model']} A-F evaluation on authentic BugsInPy bug.",
                research_question="Can live LLM, repo intel, multi-agent, and verification improve real-world defect detection over static AST?",
                dataset_id=ds.id,
                configurations=presets,
                matching_config=MatchingConfig(
                    rule_type=MatchingRuleType.LINE_WINDOW,
                    line_tolerance=2,
                    exclude_code_quality_observations=True,
                ),
                run_count=max(1, args.repeats),
                random_seed=42,
            )
            created = create_experiment(db, req, settings)
            done = run_experiment(db, created.experiment_id, settings)
            print(
                f"  {ds.name}: status={done.status} nature={done.execution_nature} "
                f"runs={done.runs_completed}/{done.runs_total}"
            )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
