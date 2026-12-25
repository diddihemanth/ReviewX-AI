"""End-to-end ReviewX AI review orchestration and persistence service."""

from datetime import datetime, timezone
import time
from typing import List, Optional
import uuid

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.analyzers.static_analyzer import run_static_analysis
from app.core.config import Settings
from app.core.security import sanitize_identifier
from app.models.review import Review
from app.schemas.finding import Finding
from app.schemas.review import (
    ComplexityMetric,
    DashboardStatsResponse,
    ReviewComparisonResponse,
    ReviewReport,
    ReviewSummary,
    SeverityBreakdown,
    SourceFileEntry,
)
from app.services.finding_normalizer import (
    compute_counts,
    compute_health_score,
    merge_and_deduplicate_findings,
    normalize_llm_findings,
)
from app.services.llm_service import LLMProvider, run_llm_review
from app.utils.file_handler import (
    ExtractedFile,
    build_source_map,
    compute_source_hash,
)


def _generate_summary_text(
    files_count: int,
    findings: List[Finding],
    severity_counts: dict[str, int],
    llm_summary: str,
    llm_used: bool,
) -> str:
    if llm_used and llm_summary.strip():
        return llm_summary.strip()

    total = len(findings)
    if total == 0:
        return (
            f"Analyzed {files_count} Python file(s). No defects were detected by static analysis. "
            + ("AI review completed cleanly." if llm_used else "Configure an LLM API key to enable deep semantic logic review.")
        )

    crit = severity_counts.get("Critical", 0)
    high = severity_counts.get("High", 0)
    med = severity_counts.get("Medium", 0)
    low = severity_counts.get("Low", 0)
    engine_note = (
        "Combined static and AI analysis"
        if llm_used
        else "Static AST analysis (configure GEMINI_API_KEY for AI semantic analysis)"
    )
    return (
        f"{engine_note} inspected {files_count} Python file(s) and detected {total} issue(s): "
        f"{crit} Critical, {high} High, {med} Medium, and {low} Low."
    )


def _model_to_summary(row: Review) -> ReviewSummary:
    return ReviewSummary(
        review_id=row.id,
        submission_type=row.submission_type,
        project_name=row.project_name,
        created_at=row.created_at,
        source_code_hash=row.source_code_hash,
        status=row.status,
        duration_ms=row.duration_ms,
        total_findings=row.total_findings,
        severity_counts=SeverityBreakdown(
            Critical=row.critical_count,
            High=row.high_count,
            Medium=row.medium_count,
            Low=row.low_count,
        ),
        health_score=row.health_score,
        files_analyzed=row.files_analyzed,
        lines_analyzed=row.lines_analyzed,
        llm_provider=row.llm_provider,
        llm_model=row.llm_model,
        llm_used=bool(row.llm_used),
        semgrep_used=bool(row.semgrep_used),
    )


def model_to_report(row: Review) -> ReviewReport:
    summary = _model_to_summary(row)
    findings = [Finding.model_validate(item) for item in (row.findings_json or [])]
    _, cat_counts, file_counts = compute_counts(findings)
    metrics = row.metrics_json or {}
    complexity_raw = metrics.get("complexity_metrics", [])
    complexity = [ComplexityMetric.model_validate(m) for m in complexity_raw]
    source_files = [SourceFileEntry.model_validate(s) for s in (row.source_files_json or [])]

    return ReviewReport(
        **summary.model_dump(),
        summary_text=row.summary_text or "",
        error_message=row.error_message,
        findings=findings,
        category_counts=cat_counts,
        file_counts=file_counts,
        complexity_metrics=complexity,
        source_files=source_files,
        warnings=list(row.warnings_json or []),
        metrics=metrics,
        repository_id=getattr(row, "repository_id", None),
        repository_context=metrics.get("repository_context"),
    )


def execute_review_pipeline(
    *,
    db: Session,
    files: List[ExtractedFile],
    submission_type: str,
    project_name: str,
    settings: Settings,
    use_llm: bool = True,
    initial_warnings: Optional[List[str]] = None,
    provider_override: Optional[LLMProvider] = None,
) -> ReviewReport:
    """Run the static + Gemini AI review pipeline and persist results to SQLite/DB."""
    started = time.perf_counter()
    review_id = f"rev-{uuid.uuid4().hex[:12]}"
    clean_name = sanitize_identifier(project_name, fallback="Untitled Review")
    source_hash = compute_source_hash(files)
    source_map = build_source_map(files)
    warnings: List[str] = list(initial_warnings or [])

    # Step 4-5: AST & static analysis (plus optional Semgrep)
    static_findings, complexity_metrics, semgrep_used, static_warnings = run_static_analysis(
        files, settings
    )
    warnings.extend(static_warnings)

    # Step 6-8: Gemini structured analysis & Pydantic validation
    llm_resp, llm_used, provider_name, model_name, llm_warnings, redactions = run_llm_review(
        files=files,
        settings=settings,
        use_llm=use_llm,
        provider_override=provider_override,
    )
    warnings.extend(llm_warnings)

    llm_findings: List[Finding] = []
    llm_summary = ""
    if llm_resp is not None:
        llm_summary = llm_resp.summary
        llm_findings, norm_warnings = normalize_llm_findings(llm_resp.findings, source_map)
        warnings.extend(norm_warnings)

    # Step 9-10: Normalize, deduplicate, and merge static + AI findings
    final_findings = merge_and_deduplicate_findings(static_findings, llm_findings, source_map=source_map)
    dedup_count = max(0, (len(static_findings) + len(llm_findings)) - len(final_findings))
    severity_counts, category_counts, file_counts = compute_counts(final_findings)
    health_score = compute_health_score(severity_counts, len(files))
    total_lines = sum(f.line_count for f in files)
    duration_ms = max(1, int((time.perf_counter() - started) * 1000))

    summary_text = _generate_summary_text(
        files_count=len(files),
        findings=final_findings,
        severity_counts=severity_counts,
        llm_summary=llm_summary,
        llm_used=llm_used,
    )

    verified_count = sum(1 for f in final_findings if str(f.verification_status) == "verified")
    potential_count = len(final_findings) - verified_count
    source_breakdown = {
        "static_raw": len(static_findings),
        "llm_raw": len(llm_findings),
        "merged_total": len(final_findings),
        "deduplicated_count": dedup_count,
        "verified_count": verified_count,
        "potential_risk_count": potential_count,
        "redactions_count": redactions,
    }
    metrics_payload = {
        "complexity_metrics": [m.model_dump() for m in complexity_metrics],
        "category_counts": category_counts,
        "file_counts": file_counts,
        "pipeline_breakdown": source_breakdown,
    }
    source_files_payload = [
        {"path": f.path, "content": f.content, "line_count": f.line_count}
        for f in files
    ]

    record = Review(
        id=review_id,
        submission_type=submission_type,
        project_name=clean_name,
        created_at=datetime.now(timezone.utc),
        source_code_hash=source_hash,
        status="completed",
        duration_ms=duration_ms,
        total_findings=len(final_findings),
        critical_count=severity_counts["Critical"],
        high_count=severity_counts["High"],
        medium_count=severity_counts["Medium"],
        low_count=severity_counts["Low"],
        health_score=health_score,
        files_analyzed=len(files),
        lines_analyzed=total_lines,
        llm_provider=provider_name,
        llm_model=model_name,
        llm_used=1 if llm_used else 0,
        semgrep_used=1 if semgrep_used else 0,
        summary_text=summary_text,
        findings_json=[f.model_dump(mode="json") for f in final_findings],
        metrics_json=metrics_payload,
        source_files_json=source_files_payload,
        warnings_json=warnings,
    )

    # Step 11: Persist to SQLite/PostgreSQL
    db.add(record)
    db.commit()
    db.refresh(record)

    return model_to_report(record)


def get_review_by_id(db: Session, review_id: str) -> Optional[ReviewReport]:
    row = db.query(Review).filter(Review.id == review_id).first()
    if row is None:
        return None
    return model_to_report(row)


def list_review_history(
    db: Session, limit: int = 50, offset: int = 0
) -> tuple[List[ReviewSummary], int]:
    total = db.query(func.count(Review.id)).scalar() or 0
    rows = (
        db.query(Review)
        .order_by(desc(Review.created_at))
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_model_to_summary(row) for row in rows], int(total)


def delete_review_by_id(db: Session, review_id: str) -> bool:
    row = db.query(Review).filter(Review.id == review_id).first()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def compare_reviews(
    db: Session, left_id: str, right_id: str
) -> Optional[ReviewComparisonResponse]:
    left = db.query(Review).filter(Review.id == left_id).first()
    right = db.query(Review).filter(Review.id == right_id).first()
    if not left or not right:
        return None
    ls = _model_to_summary(left)
    rs = _model_to_summary(right)
    return ReviewComparisonResponse(
        left=ls,
        right=rs,
        delta_total_findings=rs.total_findings - ls.total_findings,
        delta_critical=rs.severity_counts.Critical - ls.severity_counts.Critical,
        delta_high=rs.severity_counts.High - ls.severity_counts.High,
        delta_medium=rs.severity_counts.Medium - ls.severity_counts.Medium,
        delta_low=rs.severity_counts.Low - ls.severity_counts.Low,
        delta_health_score=round(rs.health_score - ls.health_score, 1),
        delta_duration_ms=rs.duration_ms - ls.duration_ms,
    )


def get_dashboard_stats(db: Session) -> DashboardStatsResponse:
    rows = db.query(Review).order_by(desc(Review.created_at)).all()
    total_reviews = len(rows)
    if total_reviews == 0:
        return DashboardStatsResponse(
            total_reviews=0,
            total_issues_detected=0,
            critical_issues=0,
            high_issues=0,
            medium_issues=0,
            low_issues=0,
            average_duration_ms=0.0,
            average_health_score=100.0,
            recent_reviews=[],
            category_breakdown={},
            submission_type_breakdown={},
        )

    total_issues = sum(r.total_findings for r in rows)
    critical = sum(r.critical_count for r in rows)
    high = sum(r.high_count for r in rows)
    medium = sum(r.medium_count for r in rows)
    low = sum(r.low_count for r in rows)
    avg_duration = round(sum(r.duration_ms for r in rows) / total_reviews, 1)
    avg_health = round(sum(r.health_score for r in rows) / total_reviews, 1)

    category_breakdown: dict[str, int] = {}
    submission_breakdown: dict[str, int] = {}
    for r in rows:
        submission_breakdown[r.submission_type] = submission_breakdown.get(r.submission_type, 0) + 1
        cat_counts = (r.metrics_json or {}).get("category_counts", {})
        for cat, count in cat_counts.items():
            category_breakdown[cat] = category_breakdown.get(cat, 0) + int(count)

    return DashboardStatsResponse(
        total_reviews=total_reviews,
        total_issues_detected=total_issues,
        critical_issues=critical,
        high_issues=high,
        medium_issues=medium,
        low_issues=low,
        average_duration_ms=avg_duration,
        average_health_score=avg_health,
        recent_reviews=[_model_to_summary(r) for r in rows[:8]],
        category_breakdown=dict(sorted(category_breakdown.items(), key=lambda x: -x[1])),
        submission_type_breakdown=submission_breakdown,
    )
