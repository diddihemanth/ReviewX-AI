"""SQLAlchemy ORM models for Phase 4 Benchmarking & Research Evaluation."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0.0")
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_root: Mapped[str] = mapped_column(String(320), nullable=False)
    provenance: Mapped[str] = mapped_column(String(200), nullable=False, default="internal")
    license: Mapped[str] = mapped_column(String(80), nullable=False, default="internal-synthetic")
    is_synthetic: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ground_truth_version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0")
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    single_file_defect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cross_file_defect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    negative_examples_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_url: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    buggy_revision: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    fixed_revision: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    buggy_checksum: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    fixed_checksum: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="validated")
    acquisition_timestamp: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    ambiguous_defect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fixed_code_excluded: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class DatasetDefect(Base):
    """Evaluator-only ground-truth defects (NEVER exposed to reviewer pipelines)."""

    __tablename__ = "dataset_defects"
    __table_args__ = (UniqueConstraint("dataset_id", "defect_id", name="uq_dataset_defect_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    defect_id: Mapped[str] = mapped_column(String(64), nullable=False)
    file_path: Mapped[str] = mapped_column(String(320), nullable=False)
    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actual_behavior: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_cross_file: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    related_files_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    ambiguous: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mapping_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    modified_function: Mapped[str | None] = mapped_column(String(160), nullable=True)
    exclude_from_strict: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ambiguity_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")


class Experiment(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    research_question: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hypothesis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dataset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("datasets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    dataset_version: Mapped[str] = mapped_column(String(40), nullable=False)
    dataset_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    ground_truth_version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0")
    matching_config_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    run_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    random_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    execution_nature: Mapped[str] = mapped_column(String(24), nullable=False, default="deterministic")
    cancel_requested: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    failure_details_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExperimentConfiguration(Base):
    __tablename__ = "experiment_configurations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    preset: Mapped[str] = mapped_column(String(8), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    spec_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"
    __table_args__ = (Index("ix_exp_run_exp_cfg", "experiment_id", "config_id"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    config_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiment_configurations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    execution_nature: Mapped[str] = mapped_column(String(24), nullable=False, default="deterministic")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    static_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_only_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    cost_latency_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BenchmarkPrediction(Base):
    __tablename__ = "benchmark_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiment_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_id: Mapped[str] = mapped_column(String(64), nullable=False)
    file_path: Mapped[str] = mapped_column(String(320), nullable=False)
    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    is_cross_file: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_by_verification: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class BenchmarkMatch(Base):
    __tablename__ = "benchmark_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiment_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prediction_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ground_truth_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    rule_used: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False, default="matcher-v1.0")
    ambiguity_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class ReviewerScorecard(Base):
    __tablename__ = "reviewer_scorecards"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    config_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_version: Mapped[str] = mapped_column(String(40), nullable=False)
    execution_nature: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    preset: Mapped[str] = mapped_column(String(8), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False)
    run_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    precision: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    f1: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    single_file_recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cross_file_recall: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    security_recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    hallucination_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    verification_rejection_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    failure_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    stability_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class BenchmarkRejectedOutput(Base):
    """Preserves rejected/invalid model outputs and exact rejection reasons for Phase 6 error analysis."""

    __tablename__ = "benchmark_rejected_outputs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiment_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_or_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="llm")
    reason: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class ExperimentReport(Base):
    __tablename__ = "experiment_reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    experiment_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
