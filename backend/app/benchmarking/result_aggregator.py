"""Reviewer scorecard builder and strictly separated fairness-preserving leaderboards."""

from datetime import datetime, timezone
from typing import List, Optional
import uuid

from sqlalchemy.orm import Session

from app.benchmarking.schemas import (
    ConfigRunAggregate,
    LeaderboardResponse,
    ScorecardEntry,
)
from app.models.benchmark import ReviewerScorecard


def persist_scorecard(
    db: Session,
    *,
    experiment_id: str,
    dataset_id: str,
    dataset_version: str,
    agg: ConfigRunAggregate,
) -> ScorecardEntry:
    sc_id = f"sc-{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc)
    row = ReviewerScorecard(
        id=sc_id,
        experiment_id=experiment_id,
        config_id=agg.config_id,
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        execution_nature=agg.execution_nature,
        preset=agg.preset,
        label=agg.label,
        provider=agg.provider,
        model=agg.model,
        prompt_version=agg.prompt_version,
        run_count=agg.runs_completed,
        precision=agg.metrics.precision,
        recall=agg.metrics.recall,
        f1=agg.metrics.f1,
        single_file_recall=agg.metrics.single_file_recall,
        cross_file_recall=agg.metrics.cross_file_recall,
        security_recall=agg.metrics.security_recall,
        hallucination_rate=agg.metrics.hallucinated_path_rate,
        avg_latency_ms=float(agg.cost_latency.total_duration_ms),
        estimated_cost_usd=agg.cost_latency.estimated_cost_usd,
        actual_cost_usd=agg.cost_latency.actual_cost_usd,
        verification_rejection_rate=agg.metrics.verification_rejection_rate,
        failure_rate=round(
            agg.runs_failed / max(1, agg.runs_completed + agg.runs_failed), 4
        ),
        stability_score=agg.run_consistency,
        evaluated_at=now,
    )
    db.add(row)
    db.flush()
    return _row_to_entry(row, fpr=agg.metrics.false_positive_rate)


def _row_to_entry(row: ReviewerScorecard, fpr: Optional[float] = None) -> ScorecardEntry:
    return ScorecardEntry(
        scorecard_id=row.id,
        experiment_id=row.experiment_id,
        config_id=row.config_id,
        preset=row.preset,
        label=row.label,
        provider=row.provider,
        model=row.model,
        prompt_version=row.prompt_version,
        dataset_id=row.dataset_id,
        dataset_version=row.dataset_version,
        execution_nature=row.execution_nature,
        run_count=row.run_count,
        precision=row.precision,
        recall=row.recall,
        f1=row.f1,
        single_file_recall=row.single_file_recall,
        cross_file_recall=row.cross_file_recall,
        security_recall=row.security_recall,
        false_positive_rate=fpr,
        hallucination_rate=row.hallucination_rate,
        avg_latency_ms=row.avg_latency_ms,
        estimated_cost_usd=row.estimated_cost_usd,
        actual_cost_usd=row.actual_cost_usd,
        verification_rejection_rate=row.verification_rejection_rate,
        failure_rate=row.failure_rate,
        stability_score=row.stability_score,
        evaluated_at=row.evaluated_at,
    )


def list_scorecards(
    db: Session,
    *,
    dataset_id: Optional[str] = None,
    execution_nature: Optional[str] = None,
) -> List[ScorecardEntry]:
    q = db.query(ReviewerScorecard)
    if dataset_id:
        q = q.filter(ReviewerScorecard.dataset_id == dataset_id)
    if execution_nature:
        q = q.filter(ReviewerScorecard.execution_nature == execution_nature)
    rows = q.order_by(ReviewerScorecard.evaluated_at.desc()).all()
    return [_row_to_entry(r) for r in rows]


def build_leaderboard(
    db: Session,
    *,
    dataset_id: str,
    dataset_version: str = "1.0.0",
    execution_nature: str = "live",
    sort_by: str = "f1",
) -> LeaderboardResponse:
    """Strictly separate leaderboards by dataset, version, and execution nature (live vs mock vs deterministic)."""
    norm_nature = (execution_nature or "live").strip().lower()
    if norm_nature not in ("live", "mock", "deterministic"):
        norm_nature = "live"

    rows = (
        db.query(ReviewerScorecard)
        .filter(
            ReviewerScorecard.dataset_id == dataset_id,
            ReviewerScorecard.dataset_version == dataset_version,
            ReviewerScorecard.execution_nature == norm_nature,
        )
        .all()
    )
    entries = [_row_to_entry(r) for r in rows]

    def _cost_val(e: ScorecardEntry) -> float:
        c = e.actual_cost_usd if e.actual_cost_usd is not None else e.estimated_cost_usd
        return c if c is not None else float("inf")

    if sort_by == "precision":
        entries.sort(key=lambda e: (-e.precision, -e.f1))
    elif sort_by == "recall":
        entries.sort(key=lambda e: (-e.recall, -e.f1))
    elif sort_by == "latency":
        entries.sort(key=lambda e: (e.avg_latency_ms, -e.f1))
    elif sort_by == "cost":
        entries.sort(key=lambda e: (_cost_val(e), -e.f1))
    elif sort_by == "cost_effectiveness":
        entries.sort(key=lambda e: (-(e.f1 / max(0.001, _cost_val(e))) if _cost_val(e) not in (0.0, float("inf")) else -e.f1, -e.f1))
    elif sort_by == "security":
        entries.sort(key=lambda e: (-(e.security_recall if e.security_recall is not None else -1), -e.f1))
    elif sort_by == "cross_file":
        entries.sort(key=lambda e: (-e.cross_file_recall, -e.f1))
    else:
        entries.sort(key=lambda e: (-e.f1, -e.precision, e.avg_latency_ms))

    fairness_note = (
        f"Filtered strictly to dataset '{dataset_id}' v{dataset_version} and "
        f"execution_nature='{norm_nature}'. Mock providers never appear in the live-model leaderboard."
    )
    return LeaderboardResponse(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        execution_nature=norm_nature,
        sort_by=sort_by,
        fairness_note=fairness_note,
        entries=entries,
    )
