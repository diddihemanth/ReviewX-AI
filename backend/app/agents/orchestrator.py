"""Deterministic Multi-Agent Orchestrator supporting sequential and parallel execution."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import time
from typing import Dict, List, Optional
import uuid

from sqlalchemy.orm import Session

from app.agents.base_agent import AgentCallOutcome, AgentContextBundle
from app.agents.consolidator import consolidate_findings
from app.agents.logic_reviewer import LogicReviewerAgent
from app.agents.performance_reviewer import PerformanceReviewerAgent
from app.agents.schemas import (
    AgentExecutionRecord,
    AgentFindingStatus,
    AgentSeverity,
    AgentStatus,
    CandidateAgentFinding,
    ExecutionMode,
    GeneratedTestItem,
    MultiAgentConfig,
    MultiAgentReport,
    VerificationDecisionRecord,
)
from app.agents.security_reviewer import SecurityReviewerAgent
from app.agents.test_generation_agent import TestGenerationAgent, detect_test_framework
from app.agents.verification_agent import VerificationAgent
from app.analyzers.static_analyzer import run_static_analysis
from app.core.config import Settings
from app.core.security import sanitize_identifier
from app.models.multi_agent import AgentFinding, AgentRun, FindingVerification
from app.models.repository import Repository, RepositoryFile
from app.models.review import Review
from app.repository_intelligence.call_graph import build_call_graph
from app.repository_intelligence.cross_file_analyzer import analyze_cross_file_defects
from app.repository_intelligence.dependency_graph import analyze_dependency_graph
from app.repository_intelligence.file_indexer import index_files
from app.repository_intelligence.import_resolver import resolve_imports
from app.repository_intelligence.intelligence_service import analyze_and_index_repository
from app.repository_intelligence.repository_context import build_repository_context
from app.repository_intelligence.repository_parser import parse_repository
from app.repository_intelligence.symbol_extractor import extract_symbols_for_module
from app.schemas.finding import Finding
from app.schemas.repository import FileNodeSummary, SymbolInfo
from app.services.finding_normalizer import compute_counts, compute_health_score
from app.services.llm_service import LLMProvider
from app.utils.file_handler import ExtractedFile, build_source_map, compute_source_hash


def _enum_val(value) -> str:
    """Safely extract string value from Enum or return string as-is (Python 3.11+ safe)."""
    return value.value if hasattr(value, "value") else str(value)


def _static_to_candidates(findings: List[Finding], agent_name: str, prefix: str) -> List[CandidateAgentFinding]:
    """Convert deterministic Phase 1/2 static findings into candidate records for consolidation."""
    items: List[CandidateAgentFinding] = []
    for idx, f in enumerate(findings, start=1):
        status = (
            AgentFindingStatus.CONFIRMED_DEFECT
            if str(f.verification_status) == "verified"
            else AgentFindingStatus.POTENTIAL_RISK
        )
        sev = AgentSeverity(f.severity) if f.severity in [s.value for s in AgentSeverity] else AgentSeverity.MEDIUM
        ev_text = "\n".join(f.evidence) if f.evidence else f.code_snippet
        items.append(
            CandidateAgentFinding(
                finding_id=f"{prefix}-{idx:03d}",
                agent_name=agent_name,
                category=str(f.category),
                title=f.title,
                description=f.explanation,
                file_path=f.file_path,
                line_start=f.line_start,
                line_end=f.line_end,
                severity=sev,
                confidence=f.confidence,
                status=status,
                evidence=ev_text,
                reasoning=f.why_problematic,
                suggested_fix=f.suggested_fix,
                related_files=list(f.related_files or [f.file_path]),
                related_symbols=list(f.related_symbols or []),
                rule_id=f.rule_id,
                is_cross_file=bool(f.is_cross_file),
            )
        )
    return items


def _consolidated_to_phase1_dict(item) -> dict:
    """Project a ConsolidatedFinding into the existing Phase 1/2 Finding schema for unified History/Dashboard."""
    sev_map = {
        "Critical": "Critical",
        "High": "High",
        "Medium": "Medium",
        "Low": "Low",
        "Informational": "Low",
    }
    cat_valid = {
        "Logic Error",
        "Runtime Exception",
        "Incorrect Conditional",
        "Unsafe Input Handling",
        "Security Vulnerability",
        "Inefficient Algorithm",
        "Poor Error Handling",
        "Code Quality",
    }
    category = item.category if item.category in cat_valid else "Code Quality"
    ver_status = "verified" if item.verification_status == "Verified" else "potential_risk"
    return {
        "id": item.finding_id,
        "title": item.title,
        "explanation": item.description,
        "severity": sev_map.get(str(item.severity), "Medium"),
        "category": category,
        "file_path": item.file_path,
        "line_start": item.line_start,
        "line_end": item.line_end,
        "code_snippet": item.evidence,
        "why_problematic": item.reasoning or item.description,
        "suggested_fix": item.suggested_fix,
        "confidence": item.confidence_after_verification,
        "verification_status": ver_status,
        "source": "merged" if len(item.detected_by) > 1 else "llm",
        "sources": item.detected_by,
        "rule_id": item.rule_id,
        "is_cross_file": item.is_cross_file,
        "related_files": item.related_files,
        "related_symbols": item.related_symbols,
        "evidence": [item.evidence] if item.evidence else [],
    }


def _build_bundle(
    files: List[ExtractedFile],
    static_findings: List[Finding],
    context_text: str,
    symbols: List[SymbolInfo],
    call_edges,
    dep_edges,
) -> AgentContextBundle:
    source_map = build_source_map(files)
    static_summary = (
        "\n".join(
            f"- [{f.rule_id or f.id}] {f.severity} {f.file_path}:L{f.line_start}-{f.line_end} {f.title}"
            for f in static_findings[:40]
        )
        or "No static findings."
    )
    sym_summary = (
        "\n".join(
            f"- {s.symbol_id} ({s.symbol_type}) {s.file_path}:L{s.start_line}-{s.end_line} `{s.signature}`"
            for s in symbols
            if s.symbol_type in ("function", "async_function", "class", "method")
        )[:6000]
        or "No symbols extracted."
    )
    call_summary = (
        "\n".join(
            f"- {e.caller_symbol} ({e.source_file}:L{e.line_number}) -> {e.callee_symbol} [{e.resolution_status}]"
            for e in call_edges[:50]
        )
        or "No call edges."
    )
    dep_summary = (
        "\n".join(
            f"- {d.source_file}:L{d.line_number} imports {d.target_file or d.target_module} [{d.resolution_status}]"
            for d in dep_edges[:50]
        )
        or "No dependencies."
    )
    return AgentContextBundle(
        source_map=source_map,
        context_text=context_text,
        static_findings_summary=static_summary,
        symbol_summary=sym_summary,
        call_graph_summary=call_summary,
        dependency_summary=dep_summary,
        detected_test_framework=detect_test_framework(source_map),
    )


def run_multi_agent_review(
    *,
    db: Session,
    settings: Settings,
    config: MultiAgentConfig,
    files: Optional[List[ExtractedFile]] = None,
    repository_id: Optional[str] = None,
    project_name: str = "Multi-Agent Review",
    query: Optional[str] = None,
    target_files: Optional[List[str]] = None,
    use_llm: bool = True,
    provider_overrides: Optional[Dict[str, LLMProvider]] = None,
) -> MultiAgentReport:
    """Execute the controlled Phase 3 Multi-Agent review workflow and persist full telemetry."""
    started = time.perf_counter()
    review_id = f"rev-{uuid.uuid4().hex[:12]}"
    clean_name = sanitize_identifier(project_name, fallback="Multi-Agent Review")
    warnings: List[str] = []
    overrides = provider_overrides or {}

    # Load source files from existing repository or index ephemeral submission
    effective_repo_id = repository_id
    if effective_repo_id:
        repo_row = db.query(Repository).filter(Repository.id == effective_repo_id).first()
        if repo_row is None:
            raise ValueError(f"Repository '{effective_repo_id}' not found.")
        file_rows = (
            db.query(RepositoryFile)
            .filter(RepositoryFile.repository_id == effective_repo_id)
            .order_by(RepositoryFile.path)
            .all()
        )
        extracted = [
            ExtractedFile(path=r.path, content=r.content, size_bytes=r.size_bytes, line_count=r.line_count)
            for r in file_rows
        ]
        if project_name == "Multi-Agent Review":
            clean_name = f"{repo_row.name} (Multi-Agent)"
    else:
        if not files:
            raise ValueError("Either repository_id or source files must be provided.")
        extracted = files
        # Index into repository tables so Phase 2 context builder works uniformly
        temp_repo = analyze_and_index_repository(
            db=db,
            files=extracted,
            name=clean_name,
            source_type="multi_agent",
            settings=settings,
        )
        effective_repo_id = temp_repo.repository_id

    source_map = build_source_map(extracted)
    source_hash = compute_source_hash(extracted)

    agent_records: List[AgentExecutionRecord] = []

    # Stage 1: Phase 1 Static Analysis + Phase 2 Cross-File Static Analysis
    t_static = time.perf_counter()
    static_started = datetime.now(timezone.utc)
    static_findings, complexity_metrics, semgrep_used, static_warnings = run_static_analysis(extracted, settings)
    warnings.extend(static_warnings)

    indexed = index_files(extracted)
    parsed_repo = parse_repository(clean_name, indexed)
    all_symbols: List[SymbolInfo] = []
    for mod in parsed_repo.modules.values():
        all_symbols.extend(extract_symbols_for_module(mod))
    dep_edges, bindings_by_file = resolve_imports(parsed_repo)
    raw_nodes = [
        FileNodeSummary(
            path=f.path,
            module_name=f.module_name,
            language=f.language,
            line_count=f.line_count,
            size_bytes=f.size_bytes,
            is_entry_point=f.is_entry_point,
            parse_status=parsed_repo.modules[f.path].parse_status,
        )
        for f in indexed
    ]
    _dep_analysis = analyze_dependency_graph(raw_nodes, dep_edges)
    call_edges = build_call_graph(parsed_repo, all_symbols, bindings_by_file)
    cross_file_findings = analyze_cross_file_defects(parsed_repo, all_symbols, call_edges, bindings_by_file)

    all_static = static_findings + cross_file_findings
    agent_records.append(
        AgentExecutionRecord(
            agent_name="static_analysis",
            status=AgentStatus.COMPLETED,
            provider="deterministic",
            model="ast-cross-file-v2",
            prompt_version="static-v2.0",
            started_at=static_started,
            completed_at=datetime.now(timezone.utc),
            duration_ms=max(1, int((time.perf_counter() - t_static) * 1000)),
            findings_count=len(all_static),
            summary=f"Phase 1 AST ({len(static_findings)}) + Phase 2 cross-file ({len(cross_file_findings)}) findings.",
        )
    )

    # Stage 2: Repository Context Preparation
    t_ctx = time.perf_counter()
    ctx_started = datetime.now(timezone.utc)
    built_ctx = build_repository_context(
        db=db,
        repository_id=effective_repo_id,
        settings=settings,
        query=query or "logic error security vulnerability authentication payment performance",
        target_files=target_files,
        static_findings=all_static,
        max_context_chars=min(settings.max_context_chars, config.agent_token_budget * 4),
    )
    bundle = _build_bundle(
        extracted, all_static, built_ctx.prompt_context_text, all_symbols, call_edges, dep_edges
    )
    agent_records.append(
        AgentExecutionRecord(
            agent_name="context_builder",
            status=AgentStatus.COMPLETED,
            provider="deterministic",
            model="hybrid-retriever-v2",
            prompt_version="context-v2.0",
            started_at=ctx_started,
            completed_at=datetime.now(timezone.utc),
            duration_ms=max(1, int((time.perf_counter() - t_ctx) * 1000)),
            estimated_tokens=built_ctx.report.estimated_tokens,
            summary=f"Selected {len(built_ctx.report.selected_symbols)} symbols across {len(built_ctx.report.selected_files)} files.",
        )
    )

    # Stage 3: Specialized Reviewer Agents (Sequential or Parallel)
    reviewer_specs = [
        ("logic_reviewer", LogicReviewerAgent, config.enable_logic_reviewer),
        ("security_reviewer", SecurityReviewerAgent, config.enable_security_reviewer),
        ("performance_reviewer", PerformanceReviewerAgent, config.enable_performance_reviewer),
    ]

    candidate_findings: List[CandidateAgentFinding] = _static_to_candidates(
        all_static, agent_name="static_analysis", prefix="STAT"
    )

    def _run_reviewer(name: str, cls):
        agent = cls(
            settings=settings,
            provider_override=overrides.get(name),
            provider_name=config.provider_override,
            model_name=config.per_agent_models.get(name) or config.model_override,
            timeout_seconds=config.timeout_seconds,
            max_retries=config.max_retries,
            token_budget=config.agent_token_budget,
        )
        return agent.run(bundle, use_llm=use_llm)

    enabled_reviewers = [(n, c) for n, c, en in reviewer_specs if en]
    disabled_reviewers = [n for n, _, en in reviewer_specs if not en]
    for name in disabled_reviewers:
        agent_records.append(
            AgentExecutionRecord(
                agent_name=name,
                status=AgentStatus.SKIPPED,
                provider="disabled",
                model="none",
                prompt_version="v1.0",
                summary="Disabled in review configuration.",
            )
        )

    outcomes_by_name: Dict[str, AgentCallOutcome] = {}
    if config.execution_mode == ExecutionMode.PARALLEL and len(enabled_reviewers) > 1:
        max_workers = max(1, min(config.max_concurrency, len(enabled_reviewers)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(_run_reviewer, name, cls): name for name, cls in enabled_reviewers
            }
            for future in as_completed(future_map):
                name = future_map[future]
                try:
                    outcomes_by_name[name] = future.result()
                except Exception as exc:
                    warnings.append(f"{name} crashed unexpectedly: {exc}")
                    outcomes_by_name[name] = AgentCallOutcome(
                        record=AgentExecutionRecord(
                            agent_name=name,
                            status=AgentStatus.FAILED,
                            error_message=str(exc),
                        )
                    )
    else:
        for name, cls in enabled_reviewers:
            try:
                outcomes_by_name[name] = _run_reviewer(name, cls)
            except Exception as exc:
                warnings.append(f"{name} crashed unexpectedly: {exc}")
                outcomes_by_name[name] = AgentCallOutcome(
                    record=AgentExecutionRecord(
                        agent_name=name,
                        status=AgentStatus.FAILED,
                        error_message=str(exc),
                    )
                )

    # Collect deterministically in fixed agent order
    llm_used = False
    for name, _, en in reviewer_specs:
        if not en:
            continue
        outcome = outcomes_by_name[name]
        agent_records.append(outcome.record)
        warnings.extend(outcome.warnings)
        candidate_findings.extend(outcome.findings)
        if outcome.record.status == AgentStatus.COMPLETED and outcome.record.provider not in ("deterministic", "disabled", "none"):
            llm_used = True

    # Stage 4: Verification Agent
    verification_decisions: List[VerificationDecisionRecord] = []
    if config.enable_verification:
        verifier = VerificationAgent(
            settings=settings,
            provider_override=overrides.get("verification_agent"),
            provider_name=config.provider_override,
            model_name=config.per_agent_models.get("verification_agent") or config.model_override,
            timeout_seconds=config.timeout_seconds,
            max_retries=config.max_retries,
            token_budget=config.agent_token_budget,
        )
        v_mode = config.verification_mode.value if hasattr(config.verification_mode, "value") else str(config.verification_mode)
        ver_outcome = verifier.run(
            bundle, candidate_findings, use_llm=use_llm, verification_mode=v_mode
        )
        agent_records.append(ver_outcome.record)
        warnings.extend(ver_outcome.warnings)
        verification_decisions = ver_outcome.decisions
    else:
        agent_records.append(
            AgentExecutionRecord(
                agent_name="verification_agent",
                status=AgentStatus.SKIPPED,
                provider="disabled",
                model="none",
                prompt_version="verification-v1.0",
                summary="Verification disabled in review configuration.",
            )
        )

    # Stage 5: Test Generation Agent (never executes untrusted code!)
    generated_tests: List[GeneratedTestItem] = []
    if config.enable_test_generation:
        test_agent = TestGenerationAgent(
            settings=settings,
            provider_override=overrides.get("test_generation_agent"),
            provider_name=config.provider_override,
            model_name=config.per_agent_models.get("test_generation_agent") or config.model_override,
            timeout_seconds=config.timeout_seconds,
            max_retries=config.max_retries,
            token_budget=config.agent_token_budget,
        )
        tg_outcome = test_agent.run(bundle, candidate_findings, use_llm=use_llm)
        agent_records.append(tg_outcome.record)
        warnings.extend(tg_outcome.warnings)
        generated_tests = tg_outcome.tests
    else:
        agent_records.append(
            AgentExecutionRecord(
                agent_name="test_generation_agent",
                status=AgentStatus.SKIPPED,
                provider="disabled",
                model="none",
                prompt_version="test-gen-v1.0",
                summary="Test generation disabled in review configuration.",
            )
        )

    # Stage 6: Central Consolidation
    v_mode_str = config.verification_mode.value if hasattr(config.verification_mode, "value") else str(config.verification_mode)
    cons = consolidate_findings(candidate_findings, verification_decisions, verification_mode=v_mode_str)
    duration_ms = max(1, int((time.perf_counter() - started) * 1000))

    # Honest token usage totals (actual only when reported by provider!)
    actual_vals = [r.total_tokens for r in agent_records if r.usage_is_actual and r.total_tokens is not None]
    total_actual_tokens = sum(actual_vals) if actual_vals else None
    total_estimated_tokens = sum(r.estimated_tokens for r in agent_records)
    any_actual = len(actual_vals) > 0

    summary_text = (
        f"Multi-agent review ({config.execution_mode.value} mode) completed in {duration_ms} ms. "
        f"Analyzed {len(extracted)} file(s): {len(cons.consolidated)} consolidated finding(s) "
        f"({cons.confirmed_count} confirmed, {cons.potential_risk_count} potential/needs review, "
        f"{len(cons.rejected)} rejected by verification, {cons.duplicate_count} duplicates merged, "
        f"{cons.disagreement_count} disagreement(s))."
    )

    # Persist into unified Phase 1 reviews table for History & Dashboard compatibility
    p1_findings_dicts = [_consolidated_to_phase1_dict(f) for f in cons.consolidated]
    p1_models = [Finding.model_validate(d) for d in p1_findings_dicts]
    sev_counts, cat_counts, file_counts = compute_counts(p1_models)
    health_score = compute_health_score(sev_counts, len(extracted))

    multi_agent_meta = {
        "execution_mode": config.execution_mode.value,
        "config": config.model_dump(mode="json"),
        "candidate_findings_count": len(candidate_findings),
        "confirmed_count": cons.confirmed_count,
        "potential_risk_count": cons.potential_risk_count,
        "rejected_count": len(cons.rejected),
        "duplicate_count": cons.duplicate_count,
        "disagreement_count": cons.disagreement_count,
        "verification_coverage": cons.verification_coverage,
        "consolidated_findings": [f.model_dump(mode="json") for f in cons.consolidated],
        "rejected_findings": [f.model_dump(mode="json") for f in cons.rejected],
        "generated_tests": [t.model_dump(mode="json") for t in generated_tests],
        "total_actual_tokens": total_actual_tokens,
        "total_estimated_tokens": total_estimated_tokens,
        "usage_is_actual": any_actual,
    }

    review_row = Review(
        id=review_id,
        submission_type="multi_agent",
        project_name=clean_name,
        created_at=datetime.now(timezone.utc),
        source_code_hash=source_hash,
        status="completed",
        duration_ms=duration_ms,
        total_findings=len(cons.consolidated),
        critical_count=sev_counts["Critical"],
        high_count=sev_counts["High"],
        medium_count=sev_counts["Medium"],
        low_count=sev_counts["Low"],
        health_score=health_score,
        files_analyzed=len(extracted),
        lines_analyzed=sum(f.line_count for f in extracted),
        llm_provider=config.provider_override or settings.llm_provider,
        llm_model=config.model_override or settings.llm_model,
        llm_used=1 if llm_used else 0,
        semgrep_used=1 if semgrep_used else 0,
        summary_text=summary_text,
        repository_id=effective_repo_id,
        findings_json=p1_findings_dicts,
        metrics_json={
            "complexity_metrics": [m.model_dump() for m in complexity_metrics],
            "category_counts": cat_counts,
            "file_counts": file_counts,
            "repository_context": built_ctx.report.model_dump(mode="json"),
            "multi_agent": multi_agent_meta,
        },
        source_files_json=[
            {"path": f.path, "content": f.content, "line_count": f.line_count} for f in extracted
        ],
        warnings_json=warnings,
    )
    db.add(review_row)
    db.flush()

    for rec in agent_records:
        db.add(
            AgentRun(
                review_id=review_id,
                agent_name=rec.agent_name,
                status=_enum_val(rec.status),
                provider=rec.provider,
                model=rec.model,
                prompt_version=rec.prompt_version,
                started_at=rec.started_at,
                completed_at=rec.completed_at,
                duration_ms=rec.duration_ms,
                prompt_tokens=rec.prompt_tokens,
                completion_tokens=rec.completion_tokens,
                total_tokens=rec.total_tokens,
                usage_is_actual=1 if rec.usage_is_actual else 0,
                estimated_tokens=rec.estimated_tokens,
                findings_count=rec.findings_count,
                error_message=rec.error_message,
                summary=rec.summary,
            )
        )

    for cf in candidate_findings:
        db.add(
            AgentFinding(
                review_id=review_id,
                finding_id=cf.finding_id,
                agent_name=cf.agent_name,
                category=cf.category,
                title=cf.title,
                file_path=cf.file_path,
                line_start=cf.line_start,
                line_end=cf.line_end,
                severity=_enum_val(cf.severity),
                confidence=cf.confidence,
                status=_enum_val(cf.status),
                is_cross_file=1 if cf.is_cross_file else 0,
                payload_json=cf.model_dump(mode="json"),
            )
        )

    for vd in verification_decisions:
        db.add(
            FindingVerification(
                review_id=review_id,
                candidate_id=vd.candidate_id,
                agent_name=vd.agent_name,
                decision=_enum_val(vd.decision),
                reason=vd.reason,
                severity_before=vd.severity_before,
                severity_after=vd.severity_after,
                confidence_before=vd.confidence_before,
                confidence_after=vd.confidence_after,
                verified_by=vd.verified_by,
                duplicate_of=vd.duplicate_of,
            )
        )

    db.commit()
    db.refresh(review_row)

    return MultiAgentReport(
        review_id=review_id,
        repository_id=effective_repo_id,
        project_name=clean_name,
        created_at=review_row.created_at,
        execution_mode=config.execution_mode.value,
        status="completed",
        duration_ms=duration_ms,
        llm_used=llm_used,
        summary=summary_text,
        config=config,
        agents=agent_records,
        consolidated_findings=cons.consolidated,
        rejected_findings=cons.rejected,
        candidate_findings_count=len(candidate_findings),
        confirmed_count=cons.confirmed_count,
        potential_risk_count=cons.potential_risk_count,
        rejected_count=len(cons.rejected),
        duplicate_count=cons.duplicate_count,
        disagreement_count=cons.disagreement_count,
        verification_coverage=cons.verification_coverage,
        generated_tests=generated_tests,
        verification_decisions=verification_decisions,
        warnings=warnings,
        total_actual_tokens=total_actual_tokens,
        total_estimated_tokens=total_estimated_tokens,
        usage_is_actual=any_actual,
    )
