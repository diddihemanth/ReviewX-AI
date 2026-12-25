"""Mathematically rigorous metrics calculation with zero-denominator guards and honest TN handling."""

from typing import Dict, List, Optional

from app.benchmarking.ground_truth_matcher import MatchingResult
from app.benchmarking.schemas import (
    DatasetDefectSpec,
    MetricsSummary,
    PredictedFindingRecord,
)


def _safe_div(num: float, denom: float) -> Optional[float]:
    if denom <= 0:
        return None
    return round(num / denom, 4)


def compute_metrics(
    *,
    matching: MatchingResult,
    predictions: List[PredictedFindingRecord],
    ground_truth: List[DatasetDefectSpec],
    negative_examples_count: int = 0,
    agent_failure_rate: float = 0.0,
) -> MetricsSummary:
    """Compute core and category/severity-specific evaluation metrics without fabricating TN."""
    tp = len(matching.matched_gt_ids)
    fp = len(matching.false_positive_ids)
    fn = len(matching.missed_gt_ids)

    precision = _safe_div(tp, tp + fp) or 0.0
    recall = _safe_div(tp, tp + fn) or 0.0
    f1 = round((2 * precision * recall / (precision + recall)), 4) if (precision + recall) > 0 else 0.0

    # Only compute TN / Specificity / FPR / Accuracy when valid negative examples are defined
    tn: Optional[int] = None
    specificity: Optional[float] = None
    fpr: Optional[float] = None
    accuracy: Optional[float] = None
    neg_note = "Dataset defines no negative-example population; TN, Specificity, and FPR are omitted."
    if negative_examples_count > 0:
        tn = max(0, negative_examples_count - fp)
        specificity = _safe_div(tn, tn + fp)
        fpr = _safe_div(fp, fp + tn)
        accuracy = _safe_div(tp + tn, tp + tn + fp + fn)
        neg_note = f"Computed using {negative_examples_count} documented negative examples."

    # Single-file vs Cross-file recall
    single_gt = [d for d in ground_truth if not d.is_cross_file]
    cross_gt = [d for d in ground_truth if d.is_cross_file]
    single_recall = _safe_div(sum(1 for d in single_gt if d.defect_id in matching.matched_gt_ids), len(single_gt)) or 0.0
    cross_recall = _safe_div(sum(1 for d in cross_gt if d.defect_id in matching.matched_gt_ids), len(cross_gt)) or 0.0

    # Domain-specific recall (None when dataset has 0 defects of that domain)
    def _cat_recall(keywords: tuple[str, ...]) -> Optional[float]:
        subset = [d for d in ground_truth if any(k in d.category.lower() for k in keywords)]
        if not subset:
            return None
        return _safe_div(sum(1 for d in subset if d.defect_id in matching.matched_gt_ids), len(subset))

    sec_recall = _cat_recall(("security", "unsafe input"))
    logic_recall = _cat_recall(("logic", "conditional", "runtime"))
    perf_recall = _cat_recall(("inefficient", "performance"))

    # Severity-specific recall
    sev_recall: Dict[str, float] = {}
    for sev in ("Critical", "High", "Medium", "Low"):
        subset = [d for d in ground_truth if d.severity.lower() == sev.lower()]
        if subset:
            sev_recall[sev] = _safe_div(sum(1 for d in subset if d.defect_id in matching.matched_gt_ids), len(subset)) or 0.0

    total_preds = len(predictions)
    rejected_count = sum(1 for p in predictions if p.rejected_by_verification)
    halluc_count = sum(1 for p in predictions if p.has_invalid_path)
    invalid_line_count = sum(1 for p in predictions if p.has_invalid_line)
    active_preds = [p for p in predictions if not p.rejected_by_verification]
    unsupported_count = len(matching.false_positive_ids)

    avg_conf = (
        round(sum(p.confidence for p in active_preds) / len(active_preds), 4)
        if active_preds
        else None
    )

    cal_note = (
        f"Sample size n={len(active_preds)} active predictions; "
        "too small for reliable reliability-diagram calibration curve."
        if len(active_preds) < 50
        else "Sufficient sample size for binned calibration inspection."
    )

    return MetricsSummary(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=precision,
        recall=recall,
        f1=f1,
        accuracy=accuracy,
        specificity=specificity,
        false_positive_rate=fpr,
        single_file_recall=single_recall,
        cross_file_recall=cross_recall,
        security_recall=sec_recall,
        logic_recall=logic_recall,
        performance_recall=perf_recall,
        severity_recall=sev_recall,
        verification_rejection_rate=_safe_div(rejected_count, total_preds) or 0.0,
        duplicate_finding_rate=_safe_div(len(matching.duplicate_pred_ids), max(1, len(active_preds))) if active_preds else 0.0,
        hallucinated_path_rate=_safe_div(halluc_count, total_preds) or 0.0,
        invalid_line_rate=_safe_div(invalid_line_count, total_preds) or 0.0,
        unsupported_finding_rate=_safe_div(unsupported_count, max(1, len(active_preds))) if active_preds else 0.0,
        agent_failure_rate=round(agent_failure_rate, 4),
        avg_confidence=avg_conf,
        calibration_note=cal_note,
        negative_examples_note=neg_note,
    )
