"""Configurable, deterministic 1-to-1 ground-truth matching engine with full audit log."""

from dataclasses import dataclass, field
import re
from typing import Dict, List, Set

from app.benchmarking.schemas import (
    DatasetDefectSpec,
    MatchAuditItem,
    MatchingConfig,
    MatchingRuleType,
    PredictedFindingRecord,
)


def _tokens(text: str) -> Set[str]:
    return {t for t in re.findall(r"[a-z0-9_]{3,}", (text or "").lower())}


def _overlap(a_start: int, a_end: int, b_start: int, b_end: int, tol: int = 0) -> bool:
    return not (a_end + tol < b_start or b_end + tol < a_start)


def _categories_compatible(pred_cat: str, gt_cat: str) -> bool:
    p = (pred_cat or "").strip().lower()
    g = (gt_cat or "").strip().lower()
    if p == g:
        return True
    groups = [
        {"security vulnerability", "unsafe input handling"},
        {"logic error", "incorrect conditional", "runtime exception"},
        {"poor error handling", "code quality"},
    ]
    return any(p in grp and g in grp for grp in groups)


def _score_candidate(
    pred: PredictedFindingRecord,
    gt: DatasetDefectSpec,
    cfg: MatchingConfig,
) -> tuple[bool, float, str | None]:
    """Return (is_match, match_score, ambiguity_note)."""
    if pred.file_path != gt.file_path:
        return False, 0.0, None
    if pred.rejected_by_verification:
        return False, 0.0, None

    rule = MatchingRuleType(cfg.rule_type)
    title_sim = 0.0
    tp = _tokens(f"{pred.title} {pred.description}")
    tg = _tokens(f"{gt.title} {gt.description}")
    if tp and tg:
        title_sim = len(tp & tg) / len(tp | tg)

    cat_ok = _categories_compatible(pred.category, gt.category)

    if rule == MatchingRuleType.EXACT_LINE:
        matched = _overlap(pred.line_start, pred.line_end, gt.line_start, gt.line_end, tol=0)
    elif rule == MatchingRuleType.LINE_WINDOW:
        matched = _overlap(pred.line_start, pred.line_end, gt.line_start, gt.line_end, tol=cfg.line_tolerance)
    elif rule == MatchingRuleType.FILE_AND_CATEGORY:
        matched = cat_ok and _overlap(pred.line_start, pred.line_end, gt.line_start, gt.line_end, tol=max(cfg.line_tolerance, 5))
    elif rule == MatchingRuleType.FUNCTION_LEVEL:
        # Match via enclosing modified_function token overlap or generous function-scope line window
        fn_name = (gt.modified_function or "").split(".")[-1].strip().lower()
        pred_blob = f"{pred.title} {pred.description} {pred.evidence}".lower()
        if fn_name and fn_name in pred_blob:
            matched = True
        else:
            matched = _overlap(pred.line_start, pred.line_end, gt.line_start, gt.line_end, tol=max(cfg.line_tolerance, 8))
    else:  # SOURCE_REGION_OVERLAP
        matched = _overlap(pred.line_start, pred.line_end, gt.line_start, gt.line_end, tol=max(1, cfg.line_tolerance))

    if not matched:
        return False, 0.0, None

    if cfg.require_category_match and not cat_ok:
        return False, 0.0, None

    # Distance bonus + category bonus + lexical similarity
    line_dist = min(
        abs(pred.line_start - gt.line_start),
        abs(pred.line_end - gt.line_end),
    )
    prox = 1.0 / (1.0 + line_dist)
    score = round(0.55 * prox + 0.25 * (1.0 if cat_ok else 0.0) + 0.20 * title_sim, 4)

    ambiguity = None
    if not cat_ok and title_sim < 0.12:
        ambiguity = f"Line overlap matched '{pred.category}' vs ground truth '{gt.category}' with low lexical overlap ({title_sim:.2f})."
    return True, score, ambiguity


@dataclass
class MatchingResult:
    audit_log: List[MatchAuditItem] = field(default_factory=list)
    matched_gt_ids: Set[str] = field(default_factory=set)
    matched_pred_to_gt: Dict[str, str] = field(default_factory=dict)
    false_positive_ids: List[str] = field(default_factory=list)
    duplicate_pred_ids: List[str] = field(default_factory=list)
    ambiguous_items: List[MatchAuditItem] = field(default_factory=list)
    missed_gt_ids: List[str] = field(default_factory=list)


def match_predictions_to_ground_truth(
    predictions: List[PredictedFindingRecord],
    ground_truth: List[DatasetDefectSpec],
    cfg: MatchingConfig,
) -> MatchingResult:
    """Enforce strict 1-to-1 matching: each GT defect can be credited at most once."""
    result = MatchingResult()
    gt_by_id = {d.defect_id: d for d in ground_truth}
    active_preds = [
        p for p in predictions
        if not p.rejected_by_verification
        and not (cfg.exclude_code_quality_observations and p.defect_classification == "code_quality_observation")
    ]

    # Build all eligible (score, pred_idx, gt_id, ambiguity) pairs and greedily match highest-score first
    candidate_pairs = []
    for p_idx, pred in enumerate(active_preds):
        for gt in ground_truth:
            ok, score, ambiguity = _score_candidate(pred, gt, cfg)
            if ok:
                candidate_pairs.append((score, p_idx, gt.defect_id, ambiguity))

    candidate_pairs.sort(key=lambda item: (-item[0], item[1], item[2]))

    used_preds: Set[int] = set()
    used_gts: Set[str] = set()

    for _score, p_idx, gt_id, ambiguity in candidate_pairs:
        pred = active_preds[p_idx]
        gt = gt_by_id[gt_id]
        if p_idx in used_preds:
            continue
        if gt_id in used_gts:
            continue

        used_preds.add(p_idx)
        used_gts.add(gt_id)
        result.matched_gt_ids.add(gt_id)
        result.matched_pred_to_gt[pred.finding_id] = gt_id

        item = MatchAuditItem(
            prediction_id=pred.finding_id,
            ground_truth_id=gt_id,
            decision="ambiguous" if ambiguity else "true_positive",
            rule_used=str(cfg.rule_type),
            rule_version=cfg.rule_version,
            ambiguity_note=ambiguity,
            prediction_title=pred.title,
            ground_truth_title=gt.title,
            file_path=pred.file_path,
            line_range=f"{pred.line_start}-{pred.line_end}",
        )
        result.audit_log.append(item)
        if ambiguity:
            result.ambiguous_items.append(item)

    # Classify remaining active predictions as duplicate (if matching an already-credited GT) or false_positive
    for p_idx, pred in enumerate(active_preds):
        if p_idx in used_preds:
            continue
        dup_gt = None
        for gt in ground_truth:
            if gt.defect_id in used_gts:
                ok, _score, _amb = _score_candidate(pred, gt, cfg)
                if ok:
                    dup_gt = gt
                    break
        if dup_gt is not None:
            result.duplicate_pred_ids.append(pred.finding_id)
            result.audit_log.append(
                MatchAuditItem(
                    prediction_id=pred.finding_id,
                    ground_truth_id=dup_gt.defect_id,
                    decision="duplicate",
                    rule_used=str(cfg.rule_type),
                    rule_version=cfg.rule_version,
                    prediction_title=pred.title,
                    ground_truth_title=dup_gt.title,
                    file_path=pred.file_path,
                    line_range=f"{pred.line_start}-{pred.line_end}",
                )
            )
        else:
            result.false_positive_ids.append(pred.finding_id)
            result.audit_log.append(
                MatchAuditItem(
                    prediction_id=pred.finding_id,
                    ground_truth_id=None,
                    decision="false_positive",
                    rule_used=str(cfg.rule_type),
                    rule_version=cfg.rule_version,
                    prediction_title=pred.title,
                    file_path=pred.file_path,
                    line_range=f"{pred.line_start}-{pred.line_end}",
                )
            )

    # Record missed GT defects (false negatives)
    for gt in ground_truth:
        if gt.defect_id not in used_gts:
            result.missed_gt_ids.append(gt.defect_id)
            result.audit_log.append(
                MatchAuditItem(
                    prediction_id=None,
                    ground_truth_id=gt.defect_id,
                    decision="false_negative",
                    rule_used=str(cfg.rule_type),
                    rule_version=cfg.rule_version,
                    ground_truth_title=gt.title,
                    file_path=gt.file_path,
                    line_range=f"{gt.line_start}-{gt.line_end}",
                )
            )

    return result
