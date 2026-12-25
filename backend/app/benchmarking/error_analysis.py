"""Structured error analysis across missed defects, false positives, mismatches, and hallucinations."""

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.benchmarking.dataset_manager import load_evaluator_defects
from app.benchmarking.schemas import ErrorAnalysisResponse
from app.models.benchmark import (
    BenchmarkMatch,
    BenchmarkPrediction,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
)


def build_error_analysis(db: Session, experiment_id: str) -> ErrorAnalysisResponse | None:
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        return None

    gt_list = load_evaluator_defects(db, exp.dataset_id)
    gt_by_id = {d.defect_id: d for d in gt_list}
    cfg_rows = db.query(ExperimentConfiguration).filter(ExperimentConfiguration.experiment_id == experiment_id).all()
    cfg_label_by_id = {c.id: f"{c.preset}: {c.label}" for c in cfg_rows}

    runs = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == experiment_id).all()

    missed_defects: List[Dict[str, Any]] = []
    false_positives: List[Dict[str, Any]] = []
    duplicate_findings: List[Dict[str, Any]] = []
    ambiguous_matches: List[Dict[str, Any]] = []
    hallucinated_paths: List[Dict[str, Any]] = []
    invalid_lines: List[Dict[str, Any]] = []
    severity_mismatches: List[Dict[str, Any]] = []
    category_mismatches: List[Dict[str, Any]] = []
    verification_rejections: List[Dict[str, Any]] = []
    cross_file_misses: List[Dict[str, Any]] = []

    detected_anywhere: set[str] = set()
    all_run_matches: List[tuple[ExperimentRun, List[BenchmarkMatch]]] = []

    for run in runs:
        matches = db.query(BenchmarkMatch).filter(BenchmarkMatch.run_id == run.id).all()
        all_run_matches.append((run, matches))
        for m in matches:
            if m.decision in ("true_positive", "ambiguous") and m.ground_truth_id:
                detected_anywhere.add(m.ground_truth_id)

    for run, matches in all_run_matches:
        cfg_label = cfg_label_by_id.get(run.config_id, run.config_id)
        preds = db.query(BenchmarkPrediction).filter(BenchmarkPrediction.run_id == run.id).all()
        pred_by_id = {p.finding_id: p for p in preds}

        for p in preds:
            payload = p.payload_json or {}
            if payload.get("has_invalid_path"):
                hallucinated_paths.append(
                    {
                        "configuration": cfg_label,
                        "run_number": run.run_number,
                        "finding_id": p.finding_id,
                        "file_path": p.file_path,
                        "title": p.title,
                    }
                )
            if payload.get("has_invalid_line"):
                invalid_lines.append(
                    {
                        "configuration": cfg_label,
                        "run_number": run.run_number,
                        "finding_id": p.finding_id,
                        "file_path": p.file_path,
                        "line_start": p.line_start,
                        "title": p.title,
                    }
                )
            if p.rejected_by_verification:
                verification_rejections.append(
                    {
                        "configuration": cfg_label,
                        "run_number": run.run_number,
                        "finding_id": p.finding_id,
                        "file_path": p.file_path,
                        "title": p.title,
                        "status": payload.get("verification_status", "Rejected"),
                    }
                )

        for m in matches:
            if m.decision == "false_negative" and m.ground_truth_id:
                gt = gt_by_id.get(m.ground_truth_id)
                if gt:
                    entry = {
                        "configuration": cfg_label,
                        "run_number": run.run_number,
                        "defect_id": gt.defect_id,
                        "file_path": gt.file_path,
                        "line_range": f"{gt.line_start}-{gt.line_end}",
                        "severity": gt.severity,
                        "category": gt.category,
                        "title": gt.title,
                        "is_cross_file": gt.is_cross_file,
                        "detected_by_other_config": gt.defect_id in detected_anywhere,
                    }
                    missed_defects.append(entry)
                    if gt.is_cross_file:
                        cross_file_misses.append(entry)

            elif m.decision == "false_positive" and m.prediction_id:
                pred = pred_by_id.get(m.prediction_id)
                if pred:
                    false_positives.append(
                        {
                            "configuration": cfg_label,
                            "run_number": run.run_number,
                            "finding_id": pred.finding_id,
                            "file_path": pred.file_path,
                            "line_range": f"{pred.line_start}-{pred.line_end}",
                            "severity": pred.severity,
                            "category": pred.category,
                            "title": pred.title,
                            "detected_by": (pred.payload_json or {}).get("detected_by", []),
                            "evidence": (pred.payload_json or {}).get("evidence", ""),
                            "reason": "Did not match any ground-truth defect under active matching rule.",
                        }
                    )

            elif m.decision == "duplicate" and m.prediction_id:
                duplicate_findings.append(
                    {
                        "configuration": cfg_label,
                        "run_number": run.run_number,
                        "finding_id": m.prediction_id,
                        "ground_truth_id": m.ground_truth_id,
                    }
                )

            elif m.decision == "ambiguous":
                ambiguous_matches.append(
                    {
                        "configuration": cfg_label,
                        "run_number": run.run_number,
                        "finding_id": m.prediction_id,
                        "ground_truth_id": m.ground_truth_id,
                        "note": m.ambiguity_note,
                    }
                )

            elif m.decision == "true_positive" and m.prediction_id and m.ground_truth_id:
                pred = pred_by_id.get(m.prediction_id)
                gt = gt_by_id.get(m.ground_truth_id)
                if pred and gt:
                    if pred.severity.lower() != gt.severity.lower():
                        severity_mismatches.append(
                            {
                                "configuration": cfg_label,
                                "defect_id": gt.defect_id,
                                "predicted_severity": pred.severity,
                                "expected_severity": gt.severity,
                                "title": gt.title,
                            }
                        )
                    if pred.category.lower() != gt.category.lower():
                        category_mismatches.append(
                            {
                                "configuration": cfg_label,
                                "defect_id": gt.defect_id,
                                "predicted_category": pred.category,
                                "expected_category": gt.category,
                                "title": gt.title,
                            }
                        )

    return ErrorAnalysisResponse(
        experiment_id=experiment_id,
        missed_defects=missed_defects,
        false_positives=false_positives,
        duplicate_findings=duplicate_findings,
        ambiguous_matches=ambiguous_matches,
        hallucinated_paths=hallucinated_paths,
        invalid_lines=invalid_lines,
        severity_mismatches=severity_mismatches,
        category_mismatches=category_mismatches,
        verification_rejections=verification_rejections,
        cross_file_misses=cross_file_misses,
    )
