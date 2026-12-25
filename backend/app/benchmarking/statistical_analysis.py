"""Repeated-run statistical aggregation with explicit sample-size and assumption transparency."""

import random
import statistics
from typing import Any, Dict, List, Optional, Set

from app.benchmarking.schemas import StatisticalSummary


def summarize_values(values: List[float], seed: int = 42) -> StatisticalSummary:
    """Compute mean, median, std dev, min/max, and bootstrap 95% CI when sample size allows."""
    if not values:
        return StatisticalSummary(
            sample_size=0,
            mean=0.0,
            median=0.0,
            std_dev=0.0,
            min_val=0.0,
            max_val=0.0,
            analysis_type="exploratory",
            note="No observations recorded.",
        )

    n = len(values)
    mean_v = statistics.fmean(values)
    med_v = statistics.median(values)
    std_v = statistics.stdev(values) if n >= 2 else 0.0
    min_v = min(values)
    max_v = max(values)

    ci_low: Optional[float] = None
    ci_high: Optional[float] = None
    if n >= 3:
        rng = random.Random(seed)
        boots = sorted(
            statistics.fmean([rng.choice(values) for _ in range(n)]) for _ in range(500)
        )
        ci_low = round(boots[int(0.025 * len(boots))], 4)
        ci_high = round(boots[min(len(boots) - 1, int(0.975 * len(boots)))], 4)
        note = f"Exploratory bootstrap 95% CI across n={n} repeated runs; do not generalize beyond dataset."
    elif n == 2:
        note = "Sample size n=2 is too small for reliable confidence intervals."
    else:
        note = "Single run (n=1); variability and confidence intervals cannot be estimated."

    return StatisticalSummary(
        sample_size=n,
        mean=round(mean_v, 4),
        median=round(med_v, 4),
        std_dev=round(std_v, 4),
        min_val=round(min_v, 4),
        max_val=round(max_v, 4),
        ci_95_low=ci_low,
        ci_95_high=ci_high,
        analysis_type="exploratory" if n < 10 else "confirmatory_candidate",
        note=note,
    )


def compute_run_consistency(detected_sets: List[Set[str]]) -> float:
    """Average pairwise Jaccard overlap of detected GT defects across repeated runs."""
    n = len(detected_sets)
    if n <= 1:
        return 1.0
    scores: List[float] = []
    for i in range(n):
        for j in range(i + 1, n):
            union = detected_sets[i] | detected_sets[j]
            if not union:
                scores.append(1.0)
            else:
                scores.append(len(detected_sets[i] & detected_sets[j]) / len(union))
    return round(statistics.fmean(scores), 4) if scores else 1.0


def paired_comparison(
    label_a: str,
    scores_a: List[float],
    label_b: str,
    scores_b: List[float],
) -> Dict[str, Any]:
    """Compare two configurations on identical dataset defects with Cohen's d when valid."""
    n = min(len(scores_a), len(scores_b))
    if n == 0:
        return {"left": label_a, "right": label_b, "sample_size": 0, "delta_mean": 0.0}

    diffs = [scores_b[i] - scores_a[i] for i in range(n)]
    delta_mean = round(statistics.fmean(diffs), 4)
    cohens_d: Optional[float] = None
    note = f"Paired comparison over n={n} run(s). Exploratory only."

    if n >= 2:
        sd = statistics.stdev(diffs)
        if sd > 1e-9:
            cohens_d = round(statistics.fmean(diffs) / sd, 4)
        else:
            note = f"Paired difference is constant (sd=0) across n={n} runs; delta={delta_mean}."
    else:
        note = "Single paired run (n=1); significance testing is not valid."

    return {
        "left": label_a,
        "right": label_b,
        "sample_size": n,
        "delta_mean_f1": delta_mean,
        "cohens_d": cohens_d,
        "statistically_significant": False,  # Never claim significance from small planted benchmarks
        "note": note,
    }
