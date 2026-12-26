"""REST API routes for Multi-Agent AI Code Review."""

from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_multi_agent_review
from app.agents.schemas import (
    AgentExecutionRecord,
    CandidateAgentFinding,
    ConsolidatedFinding,
    ExecutionMode,
    GeneratedTestItem,
    MultiAgentConfig,
    MultiAgentReport,
    MultiAgentReviewRequest,
    MultiAgentStatisticsResponse,
    VerificationDecisionRecord,
)
from app.core.config import Settings, get_settings
from app.core.rate_limit import require_live_llm_access
from app.database.connection import get_db
from app.models.multi_agent import (
    AgentFinding,
    AgentRun,
    FindingVerification,
    MultiAgentConfigRow,
)
from app.models.review import Review
from app.utils.file_handler import (
    FileValidationError,
    load_sample_project_files,
    validate_code_snippet,
)

router = APIRouter(prefix="/multi-agent", tags=["multi-agent"])


def _load_config(db: Session, settings: Settings) -> MultiAgentConfig:
    row = db.query(MultiAgentConfigRow).filter(MultiAgentConfigRow.id == "default").first()
    if row and row.config_json:
        return MultiAgentConfig.model_validate(row.config_json)
    mode = (
        ExecutionMode.PARALLEL
        if settings.multi_agent_mode.strip().lower() == "parallel"
        else ExecutionMode.SEQUENTIAL
    )
    return MultiAgentConfig(
        execution_mode=mode,
        max_concurrency=settings.multi_agent_max_concurrency,
        timeout_seconds=settings.multi_agent_timeout_seconds,
        max_retries=settings.multi_agent_max_retries,
        agent_token_budget=settings.multi_agent_agent_token_budget,
        enable_verification=settings.multi_agent_enable_verification,
        enable_test_generation=settings.multi_agent_enable_test_gen,
    )


def _row_to_report(db: Session, row: Review) -> MultiAgentReport:
    ma = (row.metrics_json or {}).get("multi_agent") or {}
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.review_id == row.id)
        .order_by(AgentRun.id)
        .all()
    )
    ver_rows = (
        db.query(FindingVerification)
        .filter(FindingVerification.review_id == row.id)
        .order_by(FindingVerification.id)
        .all()
    )
    agents = [
        AgentExecutionRecord(
            agent_name=r.agent_name,
            status=r.status,
            provider=r.provider,
            model=r.model,
            prompt_version=r.prompt_version,
            started_at=r.started_at,
            completed_at=r.completed_at,
            duration_ms=r.duration_ms,
            prompt_tokens=r.prompt_tokens,
            completion_tokens=r.completion_tokens,
            total_tokens=r.total_tokens,
            usage_is_actual=bool(r.usage_is_actual),
            estimated_tokens=r.estimated_tokens,
            findings_count=r.findings_count,
            error_message=r.error_message,
            summary=r.summary,
        )
        for r in runs
    ]
    decisions = [
        VerificationDecisionRecord(
            candidate_id=v.candidate_id,
            agent_name=v.agent_name,
            decision=v.decision,
            reason=v.reason,
            severity_before=v.severity_before,
            severity_after=v.severity_after,
            confidence_before=v.confidence_before,
            confidence_after=v.confidence_after,
            verified_by=v.verified_by,
            duplicate_of=v.duplicate_of,
        )
        for v in ver_rows
    ]
    cfg = MultiAgentConfig.model_validate(ma.get("config", {})) if ma.get("config") else MultiAgentConfig()

    return MultiAgentReport(
        review_id=row.id,
        repository_id=row.repository_id,
        project_name=row.project_name,
        created_at=row.created_at,
        execution_mode=ma.get("execution_mode", cfg.execution_mode.value),
        status=row.status,
        duration_ms=row.duration_ms,
        llm_used=bool(row.llm_used),
        summary=row.summary_text,
        config=cfg,
        agents=agents,
        consolidated_findings=[
            ConsolidatedFinding.model_validate(x) for x in ma.get("consolidated_findings", [])
        ],
        rejected_findings=[
            ConsolidatedFinding.model_validate(x) for x in ma.get("rejected_findings", [])
        ],
        candidate_findings_count=int(ma.get("candidate_findings_count", 0)),
        confirmed_count=int(ma.get("confirmed_count", 0)),
        potential_risk_count=int(ma.get("potential_risk_count", 0)),
        rejected_count=int(ma.get("rejected_count", 0)),
        duplicate_count=int(ma.get("duplicate_count", 0)),
        disagreement_count=int(ma.get("disagreement_count", 0)),
        verification_coverage=float(ma.get("verification_coverage", 0.0)),
        generated_tests=[
            GeneratedTestItem.model_validate(t) for t in ma.get("generated_tests", [])
        ],
        verification_decisions=decisions,
        warnings=list(row.warnings_json or []),
        total_actual_tokens=ma.get("total_actual_tokens"),
        total_estimated_tokens=int(ma.get("total_estimated_tokens", 0)),
        usage_is_actual=bool(ma.get("usage_is_actual", False)),
    )


@router.get("/config", response_model=MultiAgentConfig)
def get_config(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MultiAgentConfig:
    return _load_config(db, settings)


@router.put("/config", response_model=MultiAgentConfig)
def update_config(
    payload: MultiAgentConfig,
    db: Session = Depends(get_db),
) -> MultiAgentConfig:
    row = db.query(MultiAgentConfigRow).filter(MultiAgentConfigRow.id == "default").first()
    if row is None:
        row = MultiAgentConfigRow(id="default", config_json=payload.model_dump(mode="json"))
        db.add(row)
    else:
        row.config_json = payload.model_dump(mode="json")
    db.commit()
    return payload


@router.post("/review", response_model=MultiAgentReport, status_code=status.HTTP_201_CREATED)
def start_multi_agent_review(
    request: Request,
    payload: MultiAgentReviewRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MultiAgentReport:
    require_live_llm_access(request, settings, payload.use_llm)
    config = payload.config_override or _load_config(db, settings)

    files = None
    project_name = payload.project_name or "Multi-Agent Review"
    if payload.repository_id:
        repo_id = payload.repository_id
    elif payload.use_sample_repository:
        try:
            files = load_sample_project_files(settings.sample_project_dir, settings)
        except FileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        repo_id = None
        project_name = payload.project_name or "Sample Python Project (Multi-Agent)"
    elif payload.code:
        try:
            extracted = validate_code_snippet(payload.filename, payload.code, settings)
        except FileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        files = [extracted]
        repo_id = None
        project_name = payload.project_name or f"{payload.filename} (Multi-Agent)"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide repository_id, use_sample_repository=true, or code.",
        )

    try:
        return run_multi_agent_review(
            db=db,
            settings=settings,
            config=config,
            files=files,
            repository_id=repo_id,
            project_name=project_name,
            query=payload.query,
            target_files=payload.target_files or None,
            use_llm=payload.use_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/review/{review_id}", response_model=MultiAgentReport)
def get_multi_agent_review(review_id: str, db: Session = Depends(get_db)) -> MultiAgentReport:
    row = (
        db.query(Review)
        .filter(Review.id == review_id, Review.submission_type == "multi_agent")
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Multi-agent review not found.")
    return _row_to_report(db, row)


@router.get("/review/{review_id}/agents", response_model=List[AgentExecutionRecord])
def get_review_agents(review_id: str, db: Session = Depends(get_db)) -> List[AgentExecutionRecord]:
    report = get_multi_agent_review(review_id, db)
    return report.agents


@router.get("/review/{review_id}/findings")
def get_review_findings(review_id: str, db: Session = Depends(get_db)):
    row = (
        db.query(Review)
        .filter(Review.id == review_id, Review.submission_type == "multi_agent")
        .first()
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Multi-agent review not found.")
    report = _row_to_report(db, row)
    cands = (
        db.query(AgentFinding)
        .filter(AgentFinding.review_id == review_id)
        .order_by(AgentFinding.id)
        .all()
    )
    return {
        "review_id": review_id,
        "candidate_findings": [CandidateAgentFinding.model_validate(c.payload_json) for c in cands],
        "consolidated_findings": report.consolidated_findings,
        "rejected_findings": report.rejected_findings,
        "duplicate_count": report.duplicate_count,
        "disagreement_count": report.disagreement_count,
    }


@router.get("/review/{review_id}/verification", response_model=List[VerificationDecisionRecord])
def get_review_verification(
    review_id: str, db: Session = Depends(get_db)
) -> List[VerificationDecisionRecord]:
    report = get_multi_agent_review(review_id, db)
    return report.verification_decisions


@router.get("/statistics", response_model=MultiAgentStatisticsResponse)
def get_multi_agent_statistics(db: Session = Depends(get_db)) -> MultiAgentStatisticsResponse:
    reviews = db.query(Review).filter(Review.submission_type == "multi_agent").all()
    if not reviews:
        return MultiAgentStatisticsResponse(
            total_reviews=0,
            total_agent_runs=0,
            failed_agent_runs=0,
            agent_failure_rate=0.0,
            total_candidate_findings=0,
            total_verified_findings=0,
            total_rejected_findings=0,
            total_duplicate_findings=0,
            verification_rejection_rate=0.0,
            duplicate_finding_rate=0.0,
            avg_review_duration_ms=0.0,
        )

    runs = db.query(AgentRun).all()
    failed_runs = sum(1 for r in runs if r.status == "failed")
    per_agent_durs: Dict[str, List[int]] = defaultdict(list)
    per_agent_fails: Dict[str, int] = defaultdict(int)
    for r in runs:
        per_agent_durs[r.agent_name].append(r.duration_ms)
        if r.status == "failed":
            per_agent_fails[r.agent_name] += 1

    ver_rows = db.query(FindingVerification).all()
    verified_total = sum(1 for v in ver_rows if v.decision == "Verified")
    rejected_total = sum(1 for v in ver_rows if v.decision == "Rejected")

    cand_total = 0
    dup_total = 0
    est_tokens = 0
    actual_vals: List[int] = []
    for rev in reviews:
        ma = (rev.metrics_json or {}).get("multi_agent") or {}
        cand_total += int(ma.get("candidate_findings_count", 0))
        dup_total += int(ma.get("duplicate_count", 0))
        est_tokens += int(ma.get("total_estimated_tokens", 0))
        if isinstance(ma.get("total_actual_tokens"), int):
            actual_vals.append(ma["total_actual_tokens"])

    ver_denom = max(1, len(ver_rows))
    return MultiAgentStatisticsResponse(
        total_reviews=len(reviews),
        total_agent_runs=len(runs),
        failed_agent_runs=failed_runs,
        agent_failure_rate=round(failed_runs / max(1, len(runs)), 4),
        total_candidate_findings=cand_total,
        total_verified_findings=verified_total,
        total_rejected_findings=rejected_total,
        total_duplicate_findings=dup_total,
        verification_rejection_rate=round(rejected_total / ver_denom, 4),
        duplicate_finding_rate=round(dup_total / max(1, cand_total), 4),
        avg_review_duration_ms=round(sum(r.duration_ms for r in reviews) / len(reviews), 1),
        per_agent_avg_duration_ms={
            k: round(sum(v) / len(v), 1) for k, v in sorted(per_agent_durs.items())
        },
        per_agent_failure_count=dict(sorted(per_agent_fails.items())),
        total_actual_tokens=sum(actual_vals) if actual_vals else None,
        total_estimated_tokens=est_tokens,
    )
