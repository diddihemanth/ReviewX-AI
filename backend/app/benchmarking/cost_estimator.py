"""Versioned model pricing table and honest token/cost estimation (never fabricates usage)."""

from typing import Dict, Optional, Tuple

from app.benchmarking.schemas import CostLatencySummary


PRICING_VERSION = "pricing-v1.0"

# USD per 1,000,000 tokens (input_rate, output_rate). Reference rates for cost estimation only.
MODEL_PRICING_PER_M: Dict[str, Tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-sonnet": (3.00, 15.00),
}


def estimate_cost(
    *,
    model: str,
    input_tokens: Optional[int],
    output_tokens: Optional[int],
    token_usage_source: str,
    execution_nature: str,
) -> Tuple[Optional[float], Optional[float], str]:
    """Return (estimated_cost_usd, actual_cost_usd, note). Never fabricates missing values."""
    if execution_nature == "deterministic":
        return 0.0, 0.0, "Deterministic static analysis incurs zero LLM API token cost."

    if execution_nature == "mock":
        return None, None, "Mock provider run: API cost is not applicable."

    if input_tokens is None and output_tokens is None:
        return None, None, "Provider did not report token counts; cost cannot be calculated."

    key = (model or "").strip().lower()
    rates = MODEL_PRICING_PER_M.get(key)
    if rates is None:
        return None, None, f"No reference pricing entry for model '{model}' ({PRICING_VERSION})."

    in_rate, out_rate = rates
    cost = ((input_tokens or 0) / 1_000_000) * in_rate + ((output_tokens or 0) / 1_000_000) * out_rate
    cost = round(cost, 6)

    if token_usage_source == "provider_reported":
        return cost, cost, f"Computed from provider-reported token usage using {PRICING_VERSION}."
    return cost, None, f"Estimated from character-based token estimate using {PRICING_VERSION}; not authoritative billing."


def attach_efficiency_ratios(
    summary: CostLatencySummary,
    *,
    f1: float,
    confirmed_tp: int,
) -> CostLatencySummary:
    """Attach efficiency ratios with explicit zero/null guards."""
    secs = summary.total_duration_ms / 1000.0
    f1_per_sec = round(f1 / secs, 4) if secs > 0 else None

    effective_cost = summary.actual_cost_usd if summary.actual_cost_usd is not None else summary.estimated_cost_usd
    cost_per_defect: Optional[float] = None
    defects_per_dollar: Optional[float] = None
    if effective_cost is not None and effective_cost > 0:
        if confirmed_tp > 0:
            cost_per_defect = round(effective_cost / confirmed_tp, 6)
        defects_per_dollar = round(confirmed_tp / effective_cost, 2)

    return summary.model_copy(
        update={
            "f1_per_second": f1_per_sec,
            "cost_per_confirmed_defect": cost_per_defect,
            "defects_per_dollar": defects_per_dollar,
        }
    )
