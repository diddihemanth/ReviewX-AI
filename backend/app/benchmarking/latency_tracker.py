"""Latency breakdown helper tracking static analysis, AI-only, and per-agent durations."""

from typing import List, Optional

from app.agents.schemas import AgentExecutionRecord
from app.benchmarking.cost_estimator import PRICING_VERSION, attach_efficiency_ratios, estimate_cost
from app.benchmarking.schemas import CostLatencySummary


def build_cost_latency_summary(
    *,
    total_duration_ms: int,
    static_duration_ms: int,
    agent_records: List[AgentExecutionRecord],
    model: str,
    execution_nature: str,
    f1: float,
    confirmed_tp: int,
    retry_count: int = 0,
    timeout_count: int = 0,
) -> CostLatencySummary:
    per_agent = {r.agent_name: r.duration_ms for r in agent_records}
    ai_only = sum(
        r.duration_ms
        for r in agent_records
        if r.provider not in ("deterministic", "disabled", "none")
    )
    failure_count = sum(1 for r in agent_records if str(r.status) == "failed")

    actual_in = [r.prompt_tokens for r in agent_records if r.usage_is_actual and r.prompt_tokens is not None]
    actual_out = [r.completion_tokens for r in agent_records if r.usage_is_actual and r.completion_tokens is not None]
    actual_tot = [r.total_tokens for r in agent_records if r.usage_is_actual and r.total_tokens is not None]

    input_tokens: Optional[int]
    output_tokens: Optional[int]
    total_tokens: Optional[int]
    token_source: str

    if actual_tot or actual_in or actual_out:
        input_tokens = sum(actual_in) if actual_in else None
        output_tokens = sum(actual_out) if actual_out else None
        total_tokens = sum(actual_tot) if actual_tot else ((input_tokens or 0) + (output_tokens or 0))
        token_source = "provider_reported"
    elif execution_nature == "deterministic":
        input_tokens = 0
        output_tokens = 0
        total_tokens = 0
        token_source = "unavailable"
    else:
        est_total = sum(r.estimated_tokens for r in agent_records if r.provider not in ("deterministic", "disabled", "none"))
        if est_total > 0:
            input_tokens = None
            output_tokens = None
            total_tokens = est_total
            token_source = "estimated"
        else:
            input_tokens = None
            output_tokens = None
            total_tokens = None
            token_source = "unavailable"

    est_cost, act_cost, cost_note = estimate_cost(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        token_usage_source=token_source,
        execution_nature=execution_nature,
    )

    summary = CostLatencySummary(
        total_duration_ms=max(1, total_duration_ms),
        static_duration_ms=max(0, static_duration_ms),
        ai_only_duration_ms=max(0, ai_only),
        per_agent_duration_ms=per_agent,
        timeout_count=timeout_count,
        retry_count=retry_count,
        failure_count=failure_count,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        token_usage_source=token_source,
        estimated_cost_usd=est_cost,
        actual_cost_usd=act_cost,
        pricing_version=PRICING_VERSION,
        cost_note=cost_note,
    )
    return attach_efficiency_ratios(summary, f1=f1, confirmed_tp=confirmed_tp)
