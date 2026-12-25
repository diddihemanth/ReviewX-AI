"""Review ORM model designed for seamless SQLite -> PostgreSQL migration."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Review(Base):
    """Persisted record of a completed (or failed) code review run."""

    __tablename__ = "reviews"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    submission_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    project_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )
    source_code_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Severity counts stored as indexed/queryable columns for fast dashboard aggregations
    total_findings: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    critical_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    high_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    medium_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    low_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Summary metadata
    health_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    files_analyzed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lines_analyzed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    llm_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="none")
    llm_model: Mapped[str] = mapped_column(String(64), nullable=False, default="none")
    llm_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    semgrep_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    repository_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # Full structured payloads (portable JSON column across SQLite and PostgreSQL)
    findings_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source_files_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    warnings_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
