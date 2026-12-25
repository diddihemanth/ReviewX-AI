"""Formal experiment lifecycle runner executing configs A-F with strict ground-truth isolation."""

from datetime import datetime, timezone
import json
import time
from typing import Dict, List, Optional, Set, Tuple
import uuid

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_multi_agent_review
from app.agents.schemas import AgentExecutionRecord, AgentStatus, ExecutionMode, MultiAgentConfig, VerificationMode
from app.analyzers.static_analyzer import run_static_analysis
from app.benchmarking.dataset_manager import (
    ensure_sample_dataset_registered,
    load_evaluator_defects,
    load_reviewer_files,
)
from app.benchmarking.ground_truth_matcher import match_predictions_to_ground_truth
from app.benchmarking.latency_tracker import build_cost_latency_summary
from app.benchmarking.metrics_calculator import compute_metrics
from app.benchmarking.result_aggregator import persist_scorecard
from app.benchmarking.schemas import (
    AgentContributionRow,
    ConfigPreset,
    ConfigRunAggregate,
    DatasetDefectSpec,
    ExperimentCreateRequest,
    ExperimentDetailResponse,
    ExperimentStatus,
    ExperimentSummary,
    MatchingConfig,
    MatchingRuleType,
    PredictedFindingRecord,
    PromptAblationRow,
    RejectedOutputRecord,
    ReviewerConfigSpec,
)
from app.benchmarking.statistical_analysis import (
    compute_run_consistency,
    paired_comparison,
    summarize_values,
)
from app.core.config import Settings
from app.models.benchmark import (
    BenchmarkMatch,
    BenchmarkPrediction,
    BenchmarkRejectedOutput,
    Dataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
    ReviewerScorecard,
)
from app.repository_intelligence.intelligence_service import (
    analyze_and_index_repository,
    run_repository_aware_review,
)
from app.services.finding_normalizer import (
    merge_and_deduplicate_findings,
    normalize_llm_findings,
)
from app.services.llm_service import (
    LLMProvider,
    ProviderCallResult,
    REVIEW_RESPONSE_SCHEMA,
    build_provider_for_agent,
    classify_provider_error,
    format_files_for_prompt,
    invoke_structured_review,
)
from app.utils.file_handler import ExtractedFile, build_source_map


def _enum_val(val) -> str:
    """Safely serialize Enum values as raw strings on Python 3.14."""
    return val.value if hasattr(val, "value") else str(val)


def default_benchmark_presets() -> List[ReviewerConfigSpec]:
    """Return canonical Configurations A-E ready for fair comparison."""
    return [
        ReviewerConfigSpec(
            config_id="cfg-A",
            preset=ConfigPreset.A_STATIC,
            label="Phase 1 Static Analysis",
            description="Deterministic Python AST analysis only.",
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=False,
            provider="deterministic",
            model="ast-v1",
            prompt_version="static-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="cfg-B",
            preset=ConfigPreset.B_SINGLE_LLM,
            label="Phase 1 + Single LLM",
            description="Single-pass LLM review merged with static AST findings.",
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="single-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="cfg-C",
            preset=ConfigPreset.C_REPO_INTEL,
            label="Phase 1 + Phase 2 Repo Intel",
            description="AST plus deterministic cross-file symbol/contract/call-graph analysis.",
            use_repository_context=True,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=False,
            provider="deterministic",
            model="repo-intel-v2",
            prompt_version="cross-file-v2.0",
        ),
        ReviewerConfigSpec(
            config_id="cfg-D",
            preset=ConfigPreset.D_MULTI_AGENT,
            label="Multi-Agent (No Verification)",
            description="Logic, Security, and Performance agents over Phase 2 repository context.",
            use_repository_context=True,
            use_multi_agent=True,
            enable_verification=False,
            execution_mode="sequential",
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="ma-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="cfg-E",
            preset=ConfigPreset.E_MULTI_AGENT_VERIFY,
            label="Multi-Agent + Verification",
            description="Full Phase 3 pipeline with adversarial Verification Agent.",
            use_repository_context=True,
            use_multi_agent=True,
            enable_verification=True,
            execution_mode="parallel",
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="ma-verify-v1.0",
        ),
    ]


def empirical_benchmark_presets() -> List[ReviewerConfigSpec]:
    """Return Phase 6 controlled Configurations A-F (includes pure Single LLM Only)."""
    return [
        ReviewerConfigSpec(
            config_id="emp-A",
            preset=ConfigPreset.A_STATIC,
            label="Static Analysis Only",
            description="Deterministic Python AST analysis only (no LLM).",
            use_static_analysis=True,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=False,
            provider="deterministic",
            model="ast-v1",
            prompt_version="static-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="emp-B",
            preset=ConfigPreset.B_SINGLE_LLM,
            label="Single LLM Only",
            description="Pure single-pass LLM reviewer without static AST findings.",
            use_static_analysis=False,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="single-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="emp-C",
            preset=ConfigPreset.C_REPO_INTEL,
            label="Static + Single LLM",
            description="Static AST merged with single-pass LLM review.",
            use_static_analysis=True,
            use_repository_context=False,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="single-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="emp-D",
            preset=ConfigPreset.D_MULTI_AGENT,
            label="Repo Intel + Single LLM",
            description="Repository-aware cross-file context with single LLM pass.",
            use_static_analysis=True,
            use_repository_context=True,
            use_multi_agent=False,
            enable_verification=False,
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="repo-single-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="emp-E",
            preset=ConfigPreset.E_MULTI_AGENT_VERIFY,
            label="Repo Intel + Multi-Agent",
            description="Logic, Security, and Performance agents over Phase 2 repository context.",
            use_static_analysis=True,
            use_repository_context=True,
            use_multi_agent=True,
            enable_verification=False,
            execution_mode="sequential",
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="ma-v1.0",
        ),
        ReviewerConfigSpec(
            config_id="emp-F",
            preset=ConfigPreset.F_CUSTOM,
            label="Repo Intel + Multi-Agent + Verification",
            description="Full Phase 3 pipeline with adversarial Verification Agent.",
            use_static_analysis=True,
            use_repository_context=True,
            use_multi_agent=True,
            enable_verification=True,
            execution_mode="parallel",
            use_llm=True,
            provider="gemini",
            model="gemini-3.5-flash-lite",
            prompt_version="ma-verify-v1.0",
        ),
    ]


class _BenchmarkMockProvider(LLMProvider):
    """Explicitly labeled opt-in mock provider for offline pipeline validation only.

    Produces a deterministic synthetic review response containing NO ground-truth lookup.
    """

    provider_name = "mock"

    def __init__(self, settings: Settings, role: str = "single"):
        super().__init__(settings)
        self._role = role

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def model_name(self) -> str:
        return f"mock-{self._role}-v1"

    def generate_review_json(self, prompt: str) -> str:
        # Simple deterministic pattern hints (strictly NO access to ground truth!)
        findings = []
        if "if role == \"admin\" or is_active" in prompt and self._role in ("single", "logic_reviewer", "security_reviewer"):
            findings.append(
                {
                    "category": "Incorrect Conditional" if self._role != "security_reviewer" else "Security Vulnerability",
                    "title": "Authorization bypass using or instead of and",
                    "description": "Active non-admin users satisfy the admin check.",
                    "explanation": "Active non-admin users satisfy the admin check.",
                    "file_path": "app/auth.py",
                    "line_start": 30,
                    "line_end": 30,
                    "severity": "Critical" if self._role != "security_reviewer" else "High",
                    "confidence": 0.91,
                    "status": "Confirmed Defect",
                    "evidence": "if role == 'admin' or is_active:",
                    "why_problematic": "Grants admin privileges to any active user.",
                    "reasoning": "Grants admin privileges to any active user.",
                    "suggested_fix": "Replace `or` with `and`.",
                    "verification_status": "verified",
                }
            )
        if "range(len(values) - window_size)" in prompt and self._role in ("single", "logic_reviewer"):
            findings.append(
                {
                    "category": "Logic Error",
                    "title": "Off-by-one error in sliding window range",
                    "description": "range(len(values) - window_size) omits the final window.",
                    "explanation": "range(len(values) - window_size) omits the final window.",
                    "file_path": "app/data_processor.py",
                    "line_start": 17,
                    "line_end": 17,
                    "severity": "Medium",
                    "confidence": 0.88,
                    "status": "Confirmed Defect",
                    "evidence": "for i in range(len(values) - window_size):",
                    "why_problematic": "Misses final contiguous window.",
                    "reasoning": "Misses final contiguous window.",
                    "suggested_fix": "Use range(len(values) - window_size + 1).",
                    "verification_status": "verified",
                }
            )
        if "price * (discount_percent / 100.0)" in prompt and self._role in ("logic_reviewer",):
            findings.append(
                {
                    "category": "Logic Error",
                    "title": "Discount returns discount amount instead of discounted price",
                    "description": "Missing subtraction of discount from original price.",
                    "explanation": "Missing subtraction of discount from original price.",
                    "file_path": "app/billing.py",
                    "line_start": 10,
                    "line_end": 10,
                    "severity": "High",
                    "confidence": 0.9,
                    "status": "Confirmed Defect",
                    "evidence": "discounted = price * (discount_percent / 100.0)",
                    "why_problematic": "Returns wrong final price.",
                    "reasoning": "Returns wrong final price.",
                    "suggested_fix": "Return price * (1 - discount_percent / 100.0).",
                    "verification_status": "verified",
                }
            )
        if self._role in ("single", "logic_reviewer"):
            findings.append(
                {
                    "category": "Code Quality",
                    "title": "PEP 8 naming convention style note",
                    "description": "Style preference only; not a runtime defect.",
                    "explanation": "Style preference only; not a runtime defect.",
                    "file_path": "app/utils.py",
                    "line_start": 1,
                    "line_end": 1,
                    "severity": "Low",
                    "confidence": 0.55,
                    "status": "Potential Risk",
                    "evidence": "module header",
                    "why_problematic": "Minor style note.",
                    "reasoning": "Minor style note.",
                    "suggested_fix": "Optional style refinement.",
                    "verification_status": "potential_risk",
                }
            )
        return json.dumps({"summary": f"Mock {self._role} pass", "findings": findings})

    def generate_json_with_metadata(self, prompt: str, system_instruction: str | None = None) -> ProviderCallResult:
        _ = system_instruction
        return ProviderCallResult(text=self.generate_review_json(prompt), usage_is_actual=False)


def create_experiment(
    db: Session, req: ExperimentCreateRequest, settings: Settings
) -> ExperimentDetailResponse:
    ensure_sample_dataset_registered(db, settings)
    ds = db.query(Dataset).filter(Dataset.id == req.dataset_id).first()
    if ds is None:
        raise ValueError(f"Dataset '{req.dataset_id}' not found.")

    exp_id = f"exp-{uuid.uuid4().hex[:10]}"
    exp = Experiment(
        id=exp_id,
        name=req.name.strip(),
        description=req.description.strip(),
        research_question=req.research_question.strip(),
        hypothesis=req.hypothesis.strip(),
        dataset_id=ds.id,
        dataset_version=ds.version,
        dataset_checksum=ds.checksum,
        ground_truth_version=ds.ground_truth_version,
        matching_config_json=req.matching_config.model_dump(mode="json"),
        run_count=req.run_count,
        random_seed=req.random_seed,
        status=ExperimentStatus.DRAFT.value,
        execution_nature="deterministic",
        notes=req.notes.strip(),
    )
    db.add(exp)
    db.flush()

    for idx, spec in enumerate(req.configurations, start=1):
        cid = spec.config_id.strip() if spec.config_id else f"cfg-{idx}-{spec.preset}"
        uid = f"{exp_id}-{cid}"
        stored = spec.model_copy(update={"config_id": cid})
        db.add(
            ExperimentConfiguration(
                id=uid,
                experiment_id=exp_id,
                preset=str(spec.preset),
                label=spec.label,
                spec_json=stored.model_dump(mode="json"),
            )
        )

    db.commit()
    return get_experiment_detail(db, exp_id)  # type: ignore[return-value]


def _execute_single_config_run(
    *,
    db: Session,
    settings: Settings,
    spec: ReviewerConfigSpec,
    files: List[ExtractedFile],
    dataset_name: str,
    run_seed: int,
) -> Tuple[List[PredictedFindingRecord], str, dict, str | None, List[Dict[str, str]]]:
    """Run ONE reviewer configuration WITHOUT any access to ground-truth labels!

    Returns (predictions, execution_nature, cost_latency_dict, error_message, rejected_outputs).
    """
    _ = run_seed
    source_map = build_source_map(files)
    t_total = time.perf_counter()
    rejected_outputs: List[Dict[str, str]] = []

    # Determine honest execution nature (deterministic | live | mock)
    if not spec.use_llm or spec.provider == "deterministic":
        nature = "deterministic"
    else:
        try:
            probe = build_provider_for_agent(settings, provider_name=spec.provider, model_name=spec.model)
            if probe.is_configured:
                nature = "live"
            elif spec.use_mock_when_unconfigured:
                nature = "mock"
            else:
                return [], "live", {"total_duration_ms": 1, "static_duration_ms": 0, "ai_only_duration_ms": 0, "failure_count": 1}, (
                    f"Provider '{spec.provider}' is not configured (missing API key) and mock fallback is disabled."
                ), rejected_outputs
        except ValueError as exc:
            return [], "live", {"total_duration_ms": 1, "failure_count": 1}, str(exc), rejected_outputs

    # Case 1: Multi-Agent (D, E, or F with use_multi_agent=True)
    if spec.use_multi_agent:
        ma_cfg = MultiAgentConfig(
            execution_mode=ExecutionMode.PARALLEL if spec.execution_mode == "parallel" else ExecutionMode.SEQUENTIAL,
            max_concurrency=spec.max_concurrency,
            timeout_seconds=spec.timeout_seconds,
            max_retries=spec.max_retries,
            enable_logic_reviewer="logic_reviewer" in spec.enabled_agents,
            enable_security_reviewer="security_reviewer" in spec.enabled_agents,
            enable_performance_reviewer="performance_reviewer" in spec.enabled_agents,
            enable_verification=spec.enable_verification,
            verification_mode=VerificationMode(spec.verification_mode) if spec.verification_mode in ("hard_reject", "soft_downgrade", "calibrated") else VerificationMode.HARD_REJECT,
            enable_test_generation=spec.enable_test_generation,
            provider_override=None if nature == "mock" else spec.provider,
            model_override=None if nature == "mock" else spec.model,
        )
        overrides = None
        if nature == "mock":
            overrides = {
                "logic_reviewer": _BenchmarkMockProvider(settings, role="logic_reviewer"),
                "security_reviewer": _BenchmarkMockProvider(settings, role="security_reviewer"),
                "performance_reviewer": _BenchmarkMockProvider(settings, role="performance_reviewer"),
                "test_generation_agent": _BenchmarkMockProvider(settings, role="test_gen"),
            }
        rep = run_multi_agent_review(
            db=db,
            settings=settings,
            config=ma_cfg,
            files=files,
            project_name=f"Bench:{spec.label}",
            use_llm=(nature != "deterministic"),
            provider_overrides=overrides,
        )
        preds: List[PredictedFindingRecord] = []
        for item in rep.consolidated_findings + rep.rejected_findings:
            preds.append(
                PredictedFindingRecord(
                    finding_id=item.finding_id,
                    file_path=item.file_path,
                    line_start=item.line_start,
                    line_end=item.line_end,
                    category=item.category,
                    severity=_enum_val(item.severity),
                    title=item.title,
                    description=item.description,
                    evidence=item.evidence,
                    suggested_fix=item.suggested_fix,
                    confidence=item.confidence_after_verification,
                    is_cross_file=item.is_cross_file,
                    detected_by=item.detected_by,
                    verification_status=item.verification_status,
                    rejected_by_verification=item.rejected_by_verification,
                    has_invalid_path=item.file_path not in source_map,
                    has_invalid_line=item.file_path in source_map and item.line_start > max(1, source_map[item.file_path].count("\n") + 1),
                    rule_id=item.rule_id,
                    defect_classification=("code_quality_observation" if item.rule_id in ("AST-COMPLEXITY", "AST-MUTABLE-DEFAULT") else "potential_risk"),
                    verification_reason=item.verification_reason,
                    verified_by=item.verified_by,
                    confidence_before_verification=item.confidence_before_verification,
                    was_downgraded=item.was_downgraded,
                    verification_mode=item.verification_mode,
                )
            )
        static_ms = next((a.duration_ms for a in rep.agents if a.agent_name == "static_analysis"), 0)
        cl = build_cost_latency_summary(
            total_duration_ms=int((time.perf_counter() - t_total) * 1000),
            static_duration_ms=static_ms,
            agent_records=rep.agents,
            model=spec.model,
            execution_nature=nature,
            f1=0.0,
            confirmed_tp=0,
        )
        for item in rep.rejected_findings:
            rejected_outputs.append(
                {
                    "agent_or_stage": ",".join(item.detected_by) or "verification_agent",
                    "reason": "verification_rejected",
                    "detail": item.verification_reason or item.verification_status,
                    "raw_excerpt": f"{item.file_path}:{item.line_start}-{item.line_end} {item.title}"[:500],
                }
            )
        # Do NOT pass off a live multi-agent run as successful if ALL LLM reviewer agents failed!
        if nature == "live":
            llm_reviewer_agents = [
                a for a in rep.agents
                if a.agent_name in ("logic_reviewer", "security_reviewer", "performance_reviewer")
            ]
            if llm_reviewer_agents and all(_enum_val(a.status) == AgentStatus.FAILED.value for a in llm_reviewer_agents):
                errs = "; ".join(f"{a.agent_name}: {a.error_message or 'failed'}" for a in llm_reviewer_agents)
                return [], nature, cl.model_dump(mode="json"), f"All live Gemini reviewer agents failed: {errs}", rejected_outputs
        return preds, nature, cl.model_dump(mode="json"), None, rejected_outputs

    # Case 2: Repository Intelligence (C or F with use_repository_context=True)
    if spec.use_repository_context:
        t_static = time.perf_counter()
        repo = analyze_and_index_repository(
            db=db, files=files, name=dataset_name, source_type="benchmark", settings=settings
        )
        prov_override = None
        if nature == "mock":
            prov_override = _BenchmarkMockProvider(settings, role="single")
        elif nature == "live":
            prov_override = build_provider_for_agent(settings, provider_name=spec.provider, model_name=spec.model)
        rep = run_repository_aware_review(
            db=db,
            repository_id=repo.repository_id,
            settings=settings,
            use_llm=(nature != "deterministic"),
            provider_override=prov_override,
            raise_on_llm_error=(nature == "live"),
        )
        assert rep is not None
        static_ms = int((time.perf_counter() - t_static) * 1000)
        preds = [
            PredictedFindingRecord(
                finding_id=f.id,
                file_path=f.file_path,
                line_start=f.line_start,
                line_end=f.line_end,
                category=_enum_val(f.category),
                severity=_enum_val(f.severity),
                title=f.title,
                description=f.explanation,
                evidence=f.code_snippet,
                suggested_fix=f.suggested_fix,
                confidence=f.confidence,
                is_cross_file=f.is_cross_file,
                detected_by=f.sources,
                verification_status=_enum_val(f.verification_status),
                has_invalid_path=f.file_path not in source_map,
                rule_id=f.rule_id,
                defect_classification=getattr(f, "defect_classification", "potential_risk"),
            )
            for f in rep.findings
        ]
        repo_agent_records: List[AgentExecutionRecord] = []
        lt = (rep.metrics or {}).get("llm_telemetry") or {}
        if lt and nature in ("live", "mock"):
            repo_agent_records.append(
                AgentExecutionRecord(
                    agent_name="repo_single_llm_reviewer",
                    status=AgentStatus.COMPLETED,
                    provider=str(lt.get("provider") or spec.provider),
                    model=str(lt.get("model") or spec.model),
                    prompt_version=spec.prompt_version,
                    duration_ms=int(lt.get("duration_ms") or 1),
                    prompt_tokens=lt.get("prompt_tokens"),
                    completion_tokens=lt.get("completion_tokens"),
                    total_tokens=lt.get("total_tokens"),
                    usage_is_actual=bool(lt.get("usage_is_actual")),
                    estimated_tokens=int(lt.get("estimated_tokens") or 0),
                )
            )
        cl = build_cost_latency_summary(
            total_duration_ms=max(1, int((time.perf_counter() - t_total) * 1000)),
            static_duration_ms=static_ms,
            agent_records=repo_agent_records,
            model=spec.model,
            execution_nature=nature,
            f1=0.0,
            confirmed_tp=0,
        )
        return preds, nature, cl.model_dump(mode="json"), None, rejected_outputs

    # Case 3: Phase 1 Static (A), Pure Single LLM (emp-B), or Static + Single LLM
    static_findings = []
    static_ms = 0
    if spec.use_static_analysis:
        t_st = time.perf_counter()
        static_findings, _, _, _ = run_static_analysis(files, settings)
        static_ms = int((time.perf_counter() - t_st) * 1000)

    llm_findings = []
    single_agent_records: List[AgentExecutionRecord] = []
    if nature in ("live", "mock"):
        prompt, _, _ = format_files_for_prompt(files)
        prov = (
            _BenchmarkMockProvider(settings, role="single")
            if nature == "mock"
            else build_provider_for_agent(settings, provider_name=spec.provider, model_name=spec.model)
        )
        t_ai = time.perf_counter()
        secret_hint = settings.gemini_api_key.strip() if nature == "live" and spec.provider == "gemini" else ""
        try:
            raw, parsed = invoke_structured_review(
                prov,
                prompt,
                response_schema=REVIEW_RESPONSE_SCHEMA if nature == "live" else None,
                max_retries=spec.max_retries if nature == "live" else 0,
                max_json_retries=1 if nature == "live" else 0,
                secret_hint=secret_hint,
            )
            ai_ms = max(1, int((time.perf_counter() - t_ai) * 1000))
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            ai_ms = max(1, int((time.perf_counter() - t_ai) * 1000))
            rejected_outputs.append(
                {
                    "agent_or_stage": "llm_json_validator",
                    "reason": "malformed_json",
                    "detail": f"{type(exc).__name__}: {exc}",
                    "raw_excerpt": getattr(exc, "raw_text", "")[:500],
                }
            )
            return [], nature, {"total_duration_ms": max(1, int((time.perf_counter() - t_total) * 1000)), "static_duration_ms": static_ms, "ai_only_duration_ms": ai_ms, "failure_count": 1}, f"Malformed LLM JSON: {exc}", rejected_outputs
        except Exception as exc:
            last_err_cat, last_err_msg, _retryable = classify_provider_error(exc, secret_hint=secret_hint)
            ai_ms = max(1, int((time.perf_counter() - t_ai) * 1000))
            return (
                [],
                nature,
                {
                    "total_duration_ms": max(1, int((time.perf_counter() - t_total) * 1000)),
                    "static_duration_ms": static_ms,
                    "ai_only_duration_ms": ai_ms,
                    "failure_count": 1,
                },
                f"Provider failed [{last_err_cat}]: {last_err_msg}",
                rejected_outputs,
            )

        single_agent_records.append(
            AgentExecutionRecord(
                agent_name="single_llm_reviewer",
                status=AgentStatus.COMPLETED,
                provider=prov.provider_name,
                model=prov.model_name,
                prompt_version=spec.prompt_version,
                duration_ms=ai_ms,
                prompt_tokens=raw.prompt_tokens,
                completion_tokens=raw.completion_tokens,
                total_tokens=raw.total_tokens,
                usage_is_actual=raw.usage_is_actual,
                estimated_tokens=max(1, (len(prompt) + len(raw.text or "")) // 4),
            )
        )
        llm_findings, norm_warnings = normalize_llm_findings(parsed.findings, source_map)
        for w in norm_warnings:
            rejected_outputs.append(
                {
                    "agent_or_stage": "normalizer",
                    "reason": "finding_validation_rejected",
                    "detail": w,
                    "raw_excerpt": (raw.text or "")[:500],
                }
            )

    merged = merge_and_deduplicate_findings(static_findings, llm_findings, source_map=source_map)
    preds = [
        PredictedFindingRecord(
            finding_id=f.id,
            file_path=f.file_path,
            line_start=f.line_start,
            line_end=f.line_end,
            category=_enum_val(f.category),
            severity=_enum_val(f.severity),
            title=f.title,
            description=f.explanation,
            evidence=f.code_snippet,
            suggested_fix=f.suggested_fix,
            confidence=f.confidence,
            is_cross_file=f.is_cross_file,
            detected_by=f.sources,
            verification_status=_enum_val(f.verification_status),
            has_invalid_path=f.file_path not in source_map,
            rule_id=f.rule_id,
            defect_classification=getattr(f, "defect_classification", "potential_risk"),
        )
        for f in merged
    ]
    total_ms = max(1, int((time.perf_counter() - t_total) * 1000))
    cl = build_cost_latency_summary(
        total_duration_ms=total_ms,
        static_duration_ms=static_ms,
        agent_records=single_agent_records,
        model=spec.model,
        execution_nature=nature,
        f1=0.0,
        confirmed_tp=0,
    )
    return preds, nature, cl.model_dump(mode="json"), None, rejected_outputs


def run_experiment(
    db: Session,
    experiment_id: str,
    settings: Settings,
    *,
    skip_completed: bool = False,
) -> ExperimentDetailResponse:
    """Execute all configured runs of an experiment while maintaining strict GT isolation.

    When skip_completed=True, existing completed (config_id, run_number) runs are preserved
    and skipped so interrupted/partially completed experiments can resume safely.
    """
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        raise ValueError(f"Experiment '{experiment_id}' not found.")

    ds = db.query(Dataset).filter(Dataset.id == exp.dataset_id).first()
    if ds is None:
        raise ValueError(f"Dataset '{exp.dataset_id}' not found.")

    # STRICT ISOLATION: reviewer receives ONLY source files; evaluator receives ONLY GT defects!
    reviewer_files = load_reviewer_files(ds.source_root, settings)
    evaluator_defects: List[DatasetDefectSpec] = load_evaluator_defects(db, ds.id)
    matching_cfg = MatchingConfig.model_validate(exp.matching_config_json or {})

    cfg_rows = (
        db.query(ExperimentConfiguration)
        .filter(ExperimentConfiguration.experiment_id == experiment_id)
        .order_by(ExperimentConfiguration.id)
        .all()
    )

    exp.status = ExperimentStatus.RUNNING.value
    if exp.started_at is None:
        exp.started_at = datetime.now(timezone.utc)
    exp.cancel_requested = 0
    db.commit()

    already_completed: Set[Tuple[str, int]] = set()
    natures_seen: Set[str] = set()
    failures: List[str] = []
    completed_runs = 0
    failed_runs = 0
    cancelled = False

    if skip_completed:
        existing_runs = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == experiment_id).all()
        for er in existing_runs:
            if er.status == "completed":
                already_completed.add((er.config_id, er.run_number))
                completed_runs += 1
                natures_seen.add(er.execution_nature)
    else:
        # Clear prior scorecards only on fresh run; preserve completed experiments as immutable
        db.query(ReviewerScorecard).filter(ReviewerScorecard.experiment_id == experiment_id).delete()
        db.commit()

    for cfg_row in cfg_rows:
        spec = ReviewerConfigSpec.model_validate(cfg_row.spec_json)
        for run_num in range(1, exp.run_count + 1):
            if (cfg_row.id, run_num) in already_completed:
                continue
            db.refresh(exp)
            if exp.cancel_requested:
                cancelled = True
                break

            run_id = f"erun-{uuid.uuid4().hex[:10]}"
            seed = (exp.random_seed or 42) + run_num

            try:
                preds, nature, cl_dict, err_msg, rejected_outputs = _execute_single_config_run(
                    db=db,
                    settings=settings,
                    spec=spec,
                    files=reviewer_files,
                    dataset_name=ds.name,
                    run_seed=seed,
                )
            except Exception as exc:
                preds, nature, cl_dict, err_msg, rejected_outputs = [], ("mock" if spec.use_mock_when_unconfigured else "live"), {"total_duration_ms": 1, "failure_count": 1}, f"{type(exc).__name__}: {exc}", []

            natures_seen.add(nature)

            if err_msg is not None:
                failed_runs += 1
                failures.append(f"{spec.label} (run {run_num}): {err_msg}")
                db.add(
                    ExperimentRun(
                        id=run_id,
                        experiment_id=experiment_id,
                        config_id=cfg_row.id,
                        run_number=run_num,
                        status="failed",
                        execution_nature=nature,
                        duration_ms=int(cl_dict.get("total_duration_ms", 1)),
                        error_message=err_msg,
                        metrics_json={},
                        cost_latency_json=cl_dict,
                    )
                )
                db.flush()
                for rej in rejected_outputs:
                    db.add(
                        BenchmarkRejectedOutput(
                            run_id=run_id,
                            experiment_id=experiment_id,
                            agent_or_stage=rej.get("agent_or_stage", "llm"),
                            reason=rej.get("reason", "rejected"),
                            detail=rej.get("detail", ""),
                            raw_excerpt=rej.get("raw_excerpt", ""),
                        )
                    )
                db.commit()
                continue

            # OFFLINE EVALUATION (matching happens strictly AFTER reviewer finishes!)
            # For strict line-based rules, exclude patch-ambiguous defects flagged exclude_from_strict
            eval_defects = (
                [d for d in evaluator_defects if not d.exclude_from_strict]
                if MatchingRuleType(matching_cfg.rule_type) in (MatchingRuleType.EXACT_LINE, MatchingRuleType.LINE_WINDOW)
                else evaluator_defects
            )
            if not eval_defects:
                eval_defects = evaluator_defects

            match_res = match_predictions_to_ground_truth(preds, eval_defects, matching_cfg)
            metrics = compute_metrics(
                matching=match_res,
                predictions=preds,
                ground_truth=eval_defects,
                negative_examples_count=ds.negative_examples_count,
                agent_failure_rate=0.0,
            )
            cl_dict["f1_per_second"] = (
                round(metrics.f1 / max(0.001, cl_dict.get("total_duration_ms", 1) / 1000.0), 4)
            )

            db.add(
                ExperimentRun(
                    id=run_id,
                    experiment_id=experiment_id,
                    config_id=cfg_row.id,
                    run_number=run_num,
                    status="completed",
                    execution_nature=nature,
                    duration_ms=int(cl_dict.get("total_duration_ms", 1)),
                    static_duration_ms=int(cl_dict.get("static_duration_ms", 0)),
                    ai_only_duration_ms=int(cl_dict.get("ai_only_duration_ms", 0)),
                    metrics_json=metrics.model_dump(mode="json"),
                    cost_latency_json=cl_dict,
                )
            )
            db.flush()

            for p in preds:
                db.add(
                    BenchmarkPrediction(
                        run_id=run_id,
                        finding_id=p.finding_id,
                        file_path=p.file_path,
                        line_start=p.line_start,
                        line_end=p.line_end,
                        category=p.category,
                        severity=p.severity,
                        title=p.title,
                        confidence=p.confidence,
                        is_cross_file=1 if p.is_cross_file else 0,
                        rejected_by_verification=1 if p.rejected_by_verification else 0,
                        payload_json=p.model_dump(mode="json"),
                    )
                )

            for m in match_res.audit_log:
                db.add(
                    BenchmarkMatch(
                        run_id=run_id,
                        prediction_id=m.prediction_id,
                        ground_truth_id=m.ground_truth_id,
                        decision=m.decision,
                        rule_used=m.rule_used,
                        rule_version=m.rule_version,
                        ambiguity_note=m.ambiguity_note,
                        payload_json=m.model_dump(mode="json"),
                    )
                )

            for rej in rejected_outputs:
                db.add(
                    BenchmarkRejectedOutput(
                        run_id=run_id,
                        experiment_id=experiment_id,
                        agent_or_stage=rej.get("agent_or_stage", "llm"),
                        reason=rej.get("reason", "rejected"),
                        detail=rej.get("detail", ""),
                        raw_excerpt=rej.get("raw_excerpt", ""),
                    )
                )

            completed_runs += 1
            db.commit()

        if cancelled:
            break

    # Final status & nature labeling (never label mock as live!)
    if "live" in natures_seen and "mock" not in natures_seen:
        exp.execution_nature = "live"
    elif "mock" in natures_seen:
        exp.execution_nature = "mock"
    else:
        exp.execution_nature = "deterministic"

    if cancelled:
        exp.status = ExperimentStatus.CANCELLED.value
    elif completed_runs > 0 and failed_runs == 0:
        exp.status = ExperimentStatus.COMPLETED.value
    elif completed_runs > 0 and failed_runs > 0:
        exp.status = ExperimentStatus.PARTIALLY_COMPLETED.value
    else:
        exp.status = ExperimentStatus.FAILED.value

    exp.failure_details_json = failures
    exp.completed_at = datetime.now(timezone.utc)
    db.commit()

    # Build & persist Reviewer Scorecards for completed configurations (replace if resuming)
    if skip_completed:
        db.query(ReviewerScorecard).filter(ReviewerScorecard.experiment_id == experiment_id).delete()
        db.flush()
    detail = get_experiment_detail(db, experiment_id)
    assert detail is not None
    for agg in detail.aggregates:
        if agg.runs_completed > 0:
            persist_scorecard(
                db,
                experiment_id=experiment_id,
                dataset_id=ds.id,
                dataset_version=ds.version,
                agg=agg,
            )
    db.commit()
    return detail


def cancel_experiment(db: Session, experiment_id: str) -> bool:
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        return False
    exp.cancel_requested = 1
    if exp.status in (ExperimentStatus.DRAFT.value, ExperimentStatus.QUEUED.value):
        exp.status = ExperimentStatus.CANCELLED.value
    db.commit()
    return True


def list_experiments(db: Session) -> List[ExperimentSummary]:
    rows = db.query(Experiment).order_by(desc(Experiment.created_at)).all()
    summaries: List[ExperimentSummary] = []
    for r in rows:
        ds = db.query(Dataset).filter(Dataset.id == r.dataset_id).first()
        cfgs = db.query(ExperimentConfiguration).filter(ExperimentConfiguration.experiment_id == r.id).count()
        runs = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == r.id).all()
        summaries.append(
            ExperimentSummary(
                experiment_id=r.id,
                name=r.name,
                description=r.description,
                research_question=r.research_question,
                hypothesis=r.hypothesis,
                dataset_id=r.dataset_id,
                dataset_name=ds.name if ds else r.dataset_id,
                dataset_version=r.dataset_version,
                dataset_checksum=r.dataset_checksum,
                ground_truth_version=r.ground_truth_version,
                run_count=r.run_count,
                random_seed=r.random_seed,
                status=r.status,
                execution_nature=r.execution_nature,
                created_at=r.created_at,
                started_at=r.started_at,
                completed_at=r.completed_at,
                configurations_count=cfgs,
                runs_total=len(runs),
                runs_completed=sum(1 for x in runs if x.status == "completed"),
                runs_failed=sum(1 for x in runs if x.status == "failed"),
                notes=r.notes,
                failure_details=list(r.failure_details_json or []),
            )
        )
    return summaries


def get_experiment_detail(db: Session, experiment_id: str) -> Optional[ExperimentDetailResponse]:
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        return None
    ds = db.query(Dataset).filter(Dataset.id == exp.dataset_id).first()
    cfg_rows = (
        db.query(ExperimentConfiguration)
        .filter(ExperimentConfiguration.experiment_id == experiment_id)
        .order_by(ExperimentConfiguration.id)
        .all()
    )
    all_runs = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == experiment_id).all()
    specs = [ReviewerConfigSpec.model_validate(c.spec_json) for c in cfg_rows]

    aggregates: List[ConfigRunAggregate] = []
    f1_series_by_label: Dict[str, List[float]] = {}

    for c_row, spec in zip(cfg_rows, specs):
        c_runs = [r for r in all_runs if r.config_id == c_row.id]
        ok_runs = [r for r in c_runs if r.status == "completed" and r.metrics_json]
        fail_runs = [r for r in c_runs if r.status == "failed"]
        if not ok_runs and not fail_runs:
            continue

        nature = c_runs[0].execution_nature if c_runs else ("deterministic" if not spec.use_llm else "live")
        if not ok_runs:
            continue

        from app.benchmarking.schemas import CostLatencySummary, MetricsSummary
        m_objs = [MetricsSummary.model_validate(r.metrics_json) for r in ok_runs]
        cl_objs = [CostLatencySummary.model_validate(r.cost_latency_json) for r in ok_runs]

        f1_vals = [m.f1 for m in m_objs]
        rec_vals = [m.recall for m in m_objs]
        prec_vals = [m.precision for m in m_objs]
        lat_vals = [float(cl.total_duration_ms) for cl in cl_objs]
        f1_series_by_label[f"{spec.preset}: {spec.label}"] = f1_vals

        detected_sets = []
        for r in ok_runs:
            ms = db.query(BenchmarkMatch).filter(
                BenchmarkMatch.run_id == r.id,
                BenchmarkMatch.decision.in_(["true_positive", "ambiguous"]),
            ).all()
            detected_sets.append({m.ground_truth_id for m in ms if m.ground_truth_id})

        aggregates.append(
            ConfigRunAggregate(
                config_id=spec.config_id,
                preset=str(spec.preset),
                label=spec.label,
                provider=spec.provider,
                model=spec.model,
                prompt_version=spec.prompt_version,
                execution_nature=nature,
                runs_completed=len(ok_runs),
                runs_failed=len(fail_runs),
                metrics=m_objs[-1],  # Latest representative run details; mean/CI in stats fields
                cost_latency=cl_objs[-1],
                f1_stats=summarize_values(f1_vals, seed=exp.random_seed or 42),
                recall_stats=summarize_values(rec_vals, seed=exp.random_seed or 42),
                precision_stats=summarize_values(prec_vals, seed=exp.random_seed or 42),
                latency_stats=summarize_values(lat_vals, seed=exp.random_seed or 42),
                run_consistency=compute_run_consistency(detected_sets),
            )
        )

    paired = []
    labels = list(f1_series_by_label.keys())
    for i in range(len(labels) - 1):
        paired.append(
            paired_comparison(labels[i], f1_series_by_label[labels[i]], labels[i + 1], f1_series_by_label[labels[i + 1]])
        )

    return ExperimentDetailResponse(
        experiment_id=exp.id,
        name=exp.name,
        description=exp.description,
        research_question=exp.research_question,
        hypothesis=exp.hypothesis,
        dataset_id=exp.dataset_id,
        dataset_name=ds.name if ds else exp.dataset_id,
        dataset_version=exp.dataset_version,
        dataset_checksum=exp.dataset_checksum,
        ground_truth_version=exp.ground_truth_version,
        run_count=exp.run_count,
        random_seed=exp.random_seed,
        status=exp.status,
        execution_nature=exp.execution_nature,
        created_at=exp.created_at,
        started_at=exp.started_at,
        completed_at=exp.completed_at,
        configurations_count=len(specs),
        runs_total=len(all_runs),
        runs_completed=sum(1 for r in all_runs if r.status == "completed"),
        runs_failed=sum(1 for r in all_runs if r.status == "failed"),
        notes=exp.notes,
        failure_details=list(exp.failure_details_json or []),
        configurations=specs,
        matching_config=MatchingConfig.model_validate(exp.matching_config_json or {}),
        aggregates=aggregates,
        paired_comparisons=paired,
    )


def get_rejected_outputs(db: Session, experiment_id: str) -> List[RejectedOutputRecord]:
    """Return all preserved rejected/invalid model outputs for an experiment."""
    rows = (
        db.query(BenchmarkRejectedOutput)
        .filter(BenchmarkRejectedOutput.experiment_id == experiment_id)
        .order_by(BenchmarkRejectedOutput.id)
        .all()
    )
    return [
        RejectedOutputRecord(
            id=r.id,
            run_id=r.run_id,
            experiment_id=r.experiment_id,
            agent_or_stage=r.agent_or_stage,
            reason=r.reason,
            detail=r.detail,
            raw_excerpt=r.raw_excerpt,
            created_at=r.created_at,
        )
        for r in rows
    ]


def compute_agent_contribution_stats(db: Session, experiment_id: str) -> Optional[List[AgentContributionRow]]:
    """Aggregate per-agent defect detection contribution, including accidental valid-defect rejections."""
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        return None

    gt_list = load_evaluator_defects(db, exp.dataset_id)
    matching_cfg = MatchingConfig.model_validate(exp.matching_config_json or {})
    runs = db.query(ExperimentRun).filter(ExperimentRun.experiment_id == experiment_id, ExperimentRun.status == "completed").all()

    stats: Dict[str, Dict[str, int]] = {}

    def _bucket(name: str) -> Dict[str, int]:
        if name not in stats:
            stats[name] = {
                "candidate_findings": 0,
                "true_positives": 0,
                "unique_true_positives": 0,
                "false_positives": 0,
                "duplicates": 0,
                "verification_rejected": 0,
                "valid_defects_rejected": 0,
            }
        return stats[name]

    for run in runs:
        preds = db.query(BenchmarkPrediction).filter(BenchmarkPrediction.run_id == run.id).all()
        matches = db.query(BenchmarkMatch).filter(BenchmarkMatch.run_id == run.id).all()
        pred_by_id = {p.finding_id: p for p in preds}

        # Map each matched GT defect to the set of agents that detected it in this run
        gt_detectors: Dict[str, Set[str]] = {}
        for m in matches:
            if not m.prediction_id:
                continue
            p = pred_by_id.get(m.prediction_id)
            if not p:
                continue
            agents = list((p.payload_json or {}).get("detected_by") or ["unknown"])
            for ag in agents:
                b = _bucket(ag)
                if m.decision in ("true_positive", "ambiguous"):
                    b["true_positives"] += 1
                    if m.ground_truth_id:
                        gt_detectors.setdefault(m.ground_truth_id, set()).add(ag)
                elif m.decision == "false_positive":
                    b["false_positives"] += 1
                elif m.decision == "duplicate":
                    b["duplicates"] += 1

        for _gt_id, detectors in gt_detectors.items():
            if len(detectors) == 1:
                sole_agent = next(iter(detectors))
                _bucket(sole_agent)["unique_true_positives"] += 1

        # Count candidates & detect whether verification accidentally rejected a genuine GT defect
        for p in preds:
            agents = list((p.payload_json or {}).get("detected_by") or ["unknown"])
            for ag in agents:
                _bucket(ag)["candidate_findings"] += 1
            if p.rejected_by_verification:
                # Re-score the rejected finding temporarily to check if it overlapped a real GT defect
                temp_rec = PredictedFindingRecord(
                    finding_id=p.finding_id,
                    file_path=p.file_path,
                    line_start=p.line_start,
                    line_end=p.line_end,
                    category=p.category,
                    severity=p.severity,
                    title=p.title,
                    confidence=p.confidence,
                    rejected_by_verification=False,
                )
                re_match = match_predictions_to_ground_truth([temp_rec], gt_list, matching_cfg)
                hit_gt = len(re_match.matched_gt_ids) > 0
                for ag in agents:
                    _bucket(ag)["verification_rejected"] += 1
                    if hit_gt:
                        _bucket(ag)["valid_defects_rejected"] += 1

    return [
        AgentContributionRow(agent_name=name, **vals)
        for name, vals in sorted(stats.items(), key=lambda kv: (-kv[1]["unique_true_positives"], -kv[1]["true_positives"], kv[0]))
    ]


def compute_prompt_ablation_report(db: Session, dataset_id: Optional[str] = None) -> List[PromptAblationRow]:
    """Compare completed experiment runs across prompt versions on the same dataset."""
    query = db.query(ReviewerScorecard)
    if dataset_id:
        query = query.filter(ReviewerScorecard.dataset_id == dataset_id)
    rows = query.order_by(ReviewerScorecard.dataset_id, ReviewerScorecard.prompt_version, desc(ReviewerScorecard.f1)).all()

    out: List[PromptAblationRow] = []
    for r in rows:
        exp = db.query(Experiment).filter(Experiment.id == r.experiment_id).first()
        ds = db.query(Dataset).filter(Dataset.id == r.dataset_id).first()
        total_defects = (ds.single_file_defect_count + ds.cross_file_defect_count) if ds else 0
        split_warn = (
            f"Dataset has {total_defects} defect(s) (< 50): too small for reliable dev/val/held-out split; "
            "treat ablation deltas as exploratory only."
            if total_defects < 50
            else "Check that final evaluation split was held out during prompt tuning."
        )
        run_sample = (
            db.query(ExperimentRun)
            .filter(
                ExperimentRun.experiment_id == r.experiment_id,
                ExperimentRun.config_id == f"{r.experiment_id}-{r.config_id}",
                ExperimentRun.status == "completed",
            )
            .order_by(desc(ExperimentRun.created_at))
            .first()
        )
        cl = (run_sample.cost_latency_json or {}) if run_sample else {}
        out.append(
            PromptAblationRow(
                experiment_id=r.experiment_id,
                experiment_name=exp.name if exp else r.experiment_id,
                dataset_id=r.dataset_id,
                dataset_version=r.dataset_version,
                preset=r.preset,
                label=r.label,
                prompt_version=r.prompt_version,
                provider=r.provider,
                model=r.model,
                execution_nature=r.execution_nature,
                precision=r.precision,
                recall=r.recall,
                f1=r.f1,
                avg_latency_ms=r.avg_latency_ms,
                input_tokens=cl.get("input_tokens"),
                output_tokens=cl.get("output_tokens"),
                estimated_cost_usd=r.estimated_cost_usd,
                split_warning=split_warn,
            )
        )
    return out
