"""Experiment reproducibility checksums, cloning, and side-by-side experiment comparison."""

import hashlib
import json
from typing import Any, Dict, Optional
import uuid

from sqlalchemy.orm import Session

from app.benchmarking.experiment_runner import get_experiment_detail
from app.benchmarking.prompt_registry import compute_prompt_bundle_checksum
from app.benchmarking.schemas import ExperimentDetailResponse, ExperimentStatus
from app.models.benchmark import Experiment, ExperimentConfiguration


EVALUATION_CODE_VERSION = "reviewx-eval-v5.0"


def compute_config_checksum(detail: ExperimentDetailResponse) -> str:
    payload = {
        "dataset_id": detail.dataset_id,
        "dataset_version": detail.dataset_version,
        "dataset_checksum": detail.dataset_checksum,
        "matching_config": detail.matching_config.model_dump(mode="json"),
        "configurations": [c.model_dump(mode="json") for c in detail.configurations],
        "run_count": detail.run_count,
        "random_seed": detail.random_seed,
        "evaluation_code_version": EVALUATION_CODE_VERSION,
        "prompt_bundle_checksum": compute_prompt_bundle_checksum(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def compute_result_checksum(detail: ExperimentDetailResponse) -> str:
    payload = [
        {
            "preset": a.preset,
            "nature": a.execution_nature,
            "tp": a.metrics.tp,
            "fp": a.metrics.fp,
            "fn": a.metrics.fn,
            "precision": a.metrics.precision,
            "recall": a.metrics.recall,
            "f1": a.metrics.f1,
        }
        for a in detail.aggregates
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def build_reproducibility_manifest(detail: ExperimentDetailResponse) -> Dict[str, Any]:
    is_exact = detail.execution_nature == "deterministic"
    return {
        "experiment_id": detail.experiment_id,
        "evaluation_code_version": EVALUATION_CODE_VERSION,
        "config_checksum_sha256": compute_config_checksum(detail),
        "result_checksum_sha256": compute_result_checksum(detail),
        "dataset_id": detail.dataset_id,
        "dataset_version": detail.dataset_version,
        "dataset_checksum_sha256": detail.dataset_checksum,
        "ground_truth_version": detail.ground_truth_version,
        "prompt_bundle_checksum_sha256": compute_prompt_bundle_checksum(),
        "matcher_rule": detail.matching_config.rule_type,
        "matcher_version": detail.matching_config.rule_version,
        "run_count": detail.run_count,
        "random_seed": detail.random_seed,
        "execution_nature": detail.execution_nature,
        "exact_reproducibility": is_exact,
        "reproducibility_note": (
            "Deterministic static analysis reproduces bit-for-bit on the same dataset checksum."
            if is_exact
            else "External LLM APIs are inherently nondeterministic; model aliases, sampling, and provider pricing may change over time."
        ),
    }


def clone_experiment(db: Session, source_id: str, new_name: Optional[str] = None) -> Optional[ExperimentDetailResponse]:
    """Clone an experiment configuration into a fresh draft record without overwriting prior results."""
    src = db.query(Experiment).filter(Experiment.id == source_id).first()
    if src is None:
        return None
    src_cfgs = (
        db.query(ExperimentConfiguration)
        .filter(ExperimentConfiguration.experiment_id == source_id)
        .all()
    )

    new_id = f"exp-{uuid.uuid4().hex[:10]}"
    cloned = Experiment(
        id=new_id,
        name=(new_name or f"{src.name} (Clone)").strip()[:160],
        description=src.description,
        research_question=src.research_question,
        hypothesis=src.hypothesis,
        dataset_id=src.dataset_id,
        dataset_version=src.dataset_version,
        dataset_checksum=src.dataset_checksum,
        ground_truth_version=src.ground_truth_version,
        matching_config_json=dict(src.matching_config_json or {}),
        run_count=src.run_count,
        random_seed=src.random_seed,
        status=ExperimentStatus.DRAFT.value,
        execution_nature="deterministic",
        notes=f"Cloned from {source_id}. {src.notes}".strip(),
    )
    db.add(cloned)
    db.flush()

    for c in src_cfgs:
        cid = c.spec_json.get("config_id") or c.preset
        db.add(
            ExperimentConfiguration(
                id=f"{new_id}-{cid}",
                experiment_id=new_id,
                preset=c.preset,
                label=c.label,
                spec_json=dict(c.spec_json or {}),
            )
        )
    db.commit()
    return get_experiment_detail(db, new_id)


def compare_experiments(db: Session, left_id: str, right_id: str) -> Optional[Dict[str, Any]]:
    left = get_experiment_detail(db, left_id)
    right = get_experiment_detail(db, right_id)
    if left is None or right is None:
        return None

    same_dataset = left.dataset_checksum == right.dataset_checksum
    left_map = {a.preset: a for a in left.aggregates}
    right_map = {a.preset: a for a in right.aggregates}
    deltas = []
    for preset in sorted(set(left_map.keys()) & set(right_map.keys())):
        la = left_map[preset]
        ra = right_map[preset]
        deltas.append(
            {
                "preset": preset,
                "label": ra.label,
                "left_nature": la.execution_nature,
                "right_nature": ra.execution_nature,
                "left_f1": la.metrics.f1,
                "right_f1": ra.metrics.f1,
                "delta_f1": round(ra.metrics.f1 - la.metrics.f1, 4),
                "delta_precision": round(ra.metrics.precision - la.metrics.precision, 4),
                "delta_recall": round(ra.metrics.recall - la.metrics.recall, 4),
                "delta_latency_ms": ra.cost_latency.total_duration_ms - la.cost_latency.total_duration_ms,
            }
        )

    return {
        "left_id": left_id,
        "right_id": right_id,
        "left_name": left.name,
        "right_name": right.name,
        "same_dataset_checksum": same_dataset,
        "fairness_warning": (
            None
            if same_dataset
            else "Experiments ran on different dataset checksums; direct ranking is not fair."
        ),
        "preset_deltas": deltas,
    }
