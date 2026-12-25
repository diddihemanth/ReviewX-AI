"""Phase 8 rule-level false-positive & defect-classification analysis."""

import collections
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.benchmark import BenchmarkMatch, BenchmarkPrediction, Experiment, ExperimentRun


def _infer_rule_id(pred: BenchmarkPrediction) -> str:
    payload = pred.payload_json or {}
    rid = payload.get("rule_id")
    if rid:
        return str(rid)
    t = pred.title or ""
    if t.startswith("Potentially undefined"):
        return "AST-UNDEFINED-NAME"
    if t.startswith("High cyclomatic complexity"):
        return "AST-COMPLEXITY"
    if t.startswith("Potentially uninitialized"):
        return "AST-UNINITIALIZED-VAR"
    if t.startswith("Unguarded division by parameter"):
        return "AST-DIV-BY-ZERO-PARAM"
    if t.startswith("Unguarded division by len"):
        return "AST-DIV-BY-ZERO-LEN"
    if t.startswith("Bare 'except:'"):
        return "AST-BARE-EXCEPT"
    if t.startswith("Broad exception silently"):
        return "AST-SILENT-EXCEPT"
    if t.startswith("Dangerous use of"):
        return "AST-DANGEROUS-EVAL"
    return "OTHER"


def _infer_classification(pred: BenchmarkPrediction, rule_id: str) -> str:
    payload = pred.payload_json or {}
    dc = payload.get("defect_classification")
    if dc:
        return str(dc)
    if rule_id in ("AST-COMPLEXITY", "AST-MUTABLE-DEFAULT"):
        return "code_quality_observation"
    if rule_id in (
        "AST-SYNTAX-ERROR",
        "AST-SQLI",
        "AST-TRUTHY-OR",
        "AST-TAUTOLOGY-RANGE",
        "AST-DUPLICATE-BRANCH",
        "AST-SHADOWED-ELIF",
        "AST-DIV-BY-ZERO-CONST",
        "AST-DANGEROUS-EVAL",
        "AST-SHELL-INJECTION",
        "AST-OS-SYSTEM",
        "AST-UNSAFE-DESERIALIZE",
        "AST-YAML-LOAD",
        "AST-UNREACHABLE",
    ):
        return "confirmed_defect"
    return "potential_risk"


def compute_rule_level_analysis(db: Session, experiment_ids: List[str]) -> Dict[str, Any]:
    """Compute per-rule TP/FP/precision and separated confirmed/risk/quality buckets."""
    rules: Dict[str, Dict[str, Any]] = {}
    buckets = {
        "confirmed_defect": {"total": 0, "tp": 0, "fp": 0},
        "potential_risk": {"total": 0, "tp": 0, "fp": 0},
        "code_quality_observation": {"total": 0, "tp": 0, "fp": 0},
    }

    runs = (
        db.query(ExperimentRun)
        .filter(ExperimentRun.experiment_id.in_(experiment_ids), ExperimentRun.status == "completed")
        .all()
    )
    total_fn = 0

    for run in runs:
        preds = {p.finding_id: p for p in db.query(BenchmarkPrediction).filter_by(run_id=run.id).all()}
        for m in db.query(BenchmarkMatch).filter_by(run_id=run.id).all():
            if m.decision == "false_negative":
                total_fn += 1
                continue
            if not m.prediction_id or m.prediction_id not in preds:
                continue
            p = preds[m.prediction_id]
            rid = _infer_rule_id(p)
            cls = _infer_classification(p, rid)
            if rid not in rules:
                rules[rid] = {
                    "rule_id": rid,
                    "category": p.category,
                    "defect_classification": cls,
                    "total": 0,
                    "tp": 0,
                    "fp": 0,
                    "confidences": [],
                    "severities": collections.Counter(),
                }
            r = rules[rid]
            r["total"] += 1
            r["confidences"].append(float(p.confidence))
            r["severities"][p.severity] += 1
            buckets.setdefault(cls, {"total": 0, "tp": 0, "fp": 0})
            buckets[cls]["total"] += 1
            if m.decision in ("true_positive", "ambiguous"):
                r["tp"] += 1
                buckets[cls]["tp"] += 1
            elif m.decision == "false_positive":
                r["fp"] += 1
                buckets[cls]["fp"] += 1

    rule_rows = []
    for rid, r in sorted(rules.items(), key=lambda kv: (-kv[1]["fp"], -kv[1]["tp"], kv[0])):
        denom = r["tp"] + r["fp"]
        confs = r["confidences"]
        rule_rows.append(
            {
                "rule_id": rid,
                "category": r["category"],
                "defect_classification": r["defect_classification"],
                "total": r["total"],
                "tp": r["tp"],
                "fp": r["fp"],
                "precision": round(r["tp"] / denom, 4) if denom else 0.0,
                "avg_confidence": round(sum(confs) / len(confs), 4) if confs else 0.0,
                "min_confidence": round(min(confs), 4) if confs else 0.0,
                "max_confidence": round(max(confs), 4) if confs else 0.0,
                "severity_distribution": dict(r["severities"]),
            }
        )

    bucket_summary = {}
    for k, v in buckets.items():
        denom = v["tp"] + v["fp"]
        bucket_summary[k] = {
            **v,
            "precision": round(v["tp"] / denom, 4) if denom else 0.0,
        }

    return {
        "experiment_count": len(experiment_ids),
        "total_fn": total_fn,
        "by_classification": bucket_summary,
        "rules": rule_rows,
    }


def analyze_experiment_rules(db: Session, experiment_id: str) -> Dict[str, Any] | None:
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        return None
    return compute_rule_level_analysis(db, [experiment_id])
