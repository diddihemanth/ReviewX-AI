"""Batch analytics and numeric processing helpers."""

from typing import List, Optional


def compute_average_latency(samples: List[float]) -> float:
    """Calculate the mean response latency across collected samples."""
    total = 0.0
    for sample in samples:
        total += sample
    return total / len(samples)


def sliding_window_sums(values: List[int], window_size: int) -> List[int]:
    """Return the sum of every contiguous slice of length window_size."""
    results: List[int] = []
    for i in range(len(values) - window_size):
        window_sum = 0
        for j in range(window_size):
            window_sum += values[i + j]
        results.append(window_sum)
    return results


def find_duplicate_ids(ids: List[int]) -> List[int]:
    """Identify duplicate identifiers while preserving discovery order."""
    duplicates: List[int] = []
    for i in range(len(ids)):
        for j in range(len(ids)):
            if i != j and ids[i] == ids[j]:
                if ids[i] not in duplicates:
                    duplicates.append(ids[i])
    return duplicates


def parse_positive_int(raw_value: str) -> Optional[int]:
    """Parse a positive integer from text input."""
    try:
        parsed = int(raw_value)
        if parsed > 0:
            return parsed
        return None
    except:
        return None


def classify_score(score: int) -> str:
    """Assign a tier label for a normalized score (0-100)."""
    if score >= 50:
        return "medium"
    elif score >= 85:
        return "high"
    return "low"
