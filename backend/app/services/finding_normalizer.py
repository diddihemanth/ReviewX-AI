"""Normalize, deduplicate, score, and merge AST, Semgrep, and LLM findings."""

import re
from typing import Dict, List, Set, Tuple

from app.schemas.finding import (
    Finding,
    FindingCategory,
    FindingSource,
    LLMFindingPayload,
    SEVERITY_ORDER,
    Severity,
    VerificationStatus,
)
from app.utils.file_handler import extract_snippet


_CATEGORY_ALIASES: Dict[str, FindingCategory] = {
    "logic error": FindingCategory.LOGIC_ERROR,
    "logic": FindingCategory.LOGIC_ERROR,
    "off-by-one": FindingCategory.LOGIC_ERROR,
    "runtime exception": FindingCategory.RUNTIME_EXCEPTION,
    "runtime error": FindingCategory.RUNTIME_EXCEPTION,
    "exception": FindingCategory.RUNTIME_EXCEPTION,
    "division by zero": FindingCategory.RUNTIME_EXCEPTION,
    "uninitialized": FindingCategory.RUNTIME_EXCEPTION,
    "incorrect conditional": FindingCategory.INCORRECT_CONDITIONAL,
    "conditional": FindingCategory.INCORRECT_CONDITIONAL,
    "boolean": FindingCategory.INCORRECT_CONDITIONAL,
    "unsafe input handling": FindingCategory.UNSAFE_INPUT_HANDLING,
    "unsafe input": FindingCategory.UNSAFE_INPUT_HANDLING,
    "input validation": FindingCategory.UNSAFE_INPUT_HANDLING,
    "security vulnerability": FindingCategory.SECURITY_VULNERABILITY,
    "security": FindingCategory.SECURITY_VULNERABILITY,
    "vulnerability": FindingCategory.SECURITY_VULNERABILITY,
    "injection": FindingCategory.SECURITY_VULNERABILITY,
    "inefficient algorithm": FindingCategory.INEFFICIENT_ALGORITHM,
    "performance": FindingCategory.INEFFICIENT_ALGORITHM,
    "efficiency": FindingCategory.INEFFICIENT_ALGORITHM,
    "poor error handling": FindingCategory.POOR_ERROR_HANDLING,
    "error handling": FindingCategory.POOR_ERROR_HANDLING,
    "code quality": FindingCategory.CODE_QUALITY,
    "quality": FindingCategory.CODE_QUALITY,
    "maintainability": FindingCategory.CODE_QUALITY,
}

_STOP_WORDS: Set[str] = {
    "the", "and", "for", "with", "that", "this", "from", "into", "when",
    "code", "line", "file", "potential", "possible", "issue", "detected",
    "using", "use", "via", "can", "may", "not", "without", "value", "function",
}


def normalize_severity(raw: str) -> Severity:
    val = (raw or "").strip().lower()
    if val in ("critical", "crit", "p0", "blocker"):
        return Severity.CRITICAL
    if val in ("high", "error", "p1", "major"):
        return Severity.HIGH
    if val in ("medium", "med", "warning", "moderate", "p2"):
        return Severity.MEDIUM
    return Severity.LOW


def normalize_category(raw: str) -> FindingCategory:
    val = (raw or "").strip().lower()
    if val in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[val]
    for key, mapped in _CATEGORY_ALIASES.items():
        if key in val:
            return mapped
    return FindingCategory.CODE_QUALITY


def normalize_verification_status(raw: str) -> VerificationStatus:
    val = (raw or "").strip().lower()
    if val in ("verified", "confirmed", "certain", "definite"):
        return VerificationStatus.VERIFIED
    return VerificationStatus.POTENTIAL_RISK


def _tokenize_title(title: str) -> Set[str]:
    tokens = re.findall(r"[a-z0-9_]{3,}", (title or "").lower())
    return {t for t in tokens if t not in _STOP_WORDS}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _lines_overlap(a_start: int, a_end: int, b_start: int, b_end: int, tolerance: int = 2) -> bool:
    return not (a_end + tolerance < b_start or b_end + tolerance < a_start)


def _match_source_path(raw_path: str, source_map: Dict[str, str]) -> str | None:
    """Resolve an AI-returned path against actual submitted files; return None if invalid."""
    cleaned = (raw_path or "").replace("\\", "/").strip().lstrip("./")
    if not cleaned:
        return None
    if cleaned in source_map:
        return cleaned

    # Allow unique suffix or basename match (e.g. 'auth.py' -> 'app/auth.py')
    suffix_matches = [k for k in source_map if k.endswith("/" + cleaned) or cleaned.endswith("/" + k)]
    if len(suffix_matches) == 1:
        return suffix_matches[0]

    basename = cleaned.split("/")[-1]
    base_matches = [k for k in source_map if k.split("/")[-1] == basename]
    if len(base_matches) == 1:
        return base_matches[0]

    return None


def normalize_llm_findings(
    payloads: List[LLMFindingPayload],
    source_map: Dict[str, str],
) -> Tuple[List[Finding], List[str]]:
    """Convert raw LLM findings into canonical Finding models.

    Rejects unsupported AI findings referencing non-existent file paths or
    out-of-bounds line numbers, returning (valid_findings, warnings).
    """
    normalized: List[Finding] = []
    warnings: List[str] = []
    rejected_invalid_path = 0
    rejected_invalid_line = 0
    rejected_low_confidence = 0

    for idx, item in enumerate(payloads, start=1):
        file_path = _match_source_path(item.file_path, source_map)
        if file_path is None:
            rejected_invalid_path += 1
            continue

        src = source_map[file_path]
        max_line = max(1, len(src.splitlines()))
        if item.line_start < 1 or item.line_start > max_line:
            rejected_invalid_line += 1
            continue

        confidence = round(min(max(float(item.confidence), 0.0), 1.0), 2)
        if confidence < 0.3:
            rejected_low_confidence += 1
            continue

        line_start = item.line_start
        line_end = min(max(line_start, item.line_end or line_start), max_line)
        snippet = extract_snippet(src, line_start, line_end, context=1)

        normalized.append(
            Finding(
                id=f"LLM-{idx:04d}",
                title=item.title.strip(),
                explanation=item.explanation.strip(),
                severity=normalize_severity(item.severity),
                category=normalize_category(item.category),
                file_path=file_path,
                line_start=line_start,
                line_end=line_end,
                code_snippet=snippet,
                why_problematic=item.why_problematic.strip(),
                suggested_fix=item.suggested_fix.strip(),
                confidence=confidence,
                verification_status=normalize_verification_status(item.verification_status),
                source=FindingSource.LLM,
                sources=["llm"],
                rule_id=None,
                is_cross_file=bool(item.is_cross_file or len(item.related_files) > 1),
                related_files=[p for p in item.related_files if _match_source_path(p, source_map) is not None],
                related_symbols=list(item.related_symbols or []),
                evidence=list(item.evidence or []),
            )
        )

    if rejected_invalid_path:
        warnings.append(
            f"Filtered {rejected_invalid_path} unsupported AI finding(s) referencing non-existent file path(s)."
        )
    if rejected_invalid_line:
        warnings.append(
            f"Filtered {rejected_invalid_line} unsupported AI finding(s) with out-of-bounds line number(s)."
        )
    if rejected_low_confidence:
        warnings.append(
            f"Filtered {rejected_low_confidence} low-confidence AI finding(s) (< 0.30)."
        )

    return normalized, warnings


def are_findings_duplicate(a: Finding, b: Finding) -> bool:
    """Detect whether two findings refer to the same underlying defect."""
    if a.file_path != b.file_path:
        return False
    if not _lines_overlap(a.line_start, a.line_end, b.line_start, b.line_end, tolerance=2):
        return False

    # Same deterministic rule on overlapping lines
    if a.rule_id and b.rule_id and a.rule_id == b.rule_id:
        return True

    tokens_a = _tokenize_title(a.title)
    tokens_b = _tokenize_title(b.title)
    sim = _jaccard(tokens_a, tokens_b)

    # Strong title overlap on same line range
    if sim >= 0.45:
        return True

    # Cross-category synonym matching on tight line overlap (<= 1 line apart)
    if _lines_overlap(a.line_start, a.line_end, b.line_start, b.line_end, tolerance=1):
        if a.category == b.category and sim >= 0.25:
            return True
        combined_a = f"{a.title} {a.explanation}".lower()
        combined_b = f"{b.title} {b.explanation}".lower()
        synonym_groups = [
            ("sql injection", "parameterized", "sqli"),
            ("command injection", "shell=true", "os command", "subprocess"),
            ("eval(", "exec(", "arbitrary code execution"),
            ("md5", "sha1", "weak hash", "weak cryptographic"),
            ("division by zero", "zerodivision"),
            ("bare except", "bare 'except"),
            ("silently swallowed", "silent exception", "except exception: pass"),
            ("mutable default",),
            ("unreachable", "dead code"),
            ("unboundlocal", "uninitialized"),
            ("shadowed", "always-truthy", "truthy literal"),
            ("tautolog", "always true"),
            ("nested loop", "quadratic", "o(n"),
        ]
        for group in synonym_groups:
            if any(k in combined_a for k in group) and any(k in combined_b for k in group):
                return True

    return False


def _merge_two(
    primary: Finding,
    secondary: Finding,
    source_map: Dict[str, str] | None = None,
) -> Finding:
    """Merge duplicate findings while preserving highest severity and richest detail."""
    sev_p = Severity(primary.severity)
    sev_s = Severity(secondary.severity)
    winner_sev = sev_p if SEVERITY_ORDER[sev_p] >= SEVERITY_ORDER[sev_s] else sev_s

    combined_sources = sorted(set((primary.sources or [primary.source]) + (secondary.sources or [secondary.source])))
    merged_source = FindingSource.MERGED if len(combined_sources) > 1 else FindingSource(primary.source)

    # Prefer verified status when corroborated by deterministic static analysis
    verification = (
        VerificationStatus.VERIFIED
        if (
            primary.verification_status == VerificationStatus.VERIFIED
            or secondary.verification_status == VerificationStatus.VERIFIED
        )
        else VerificationStatus.POTENTIAL_RISK
    )

    # Slight confidence lift when multiple independent engines flag the same issue
    base_conf = max(primary.confidence, secondary.confidence)
    boost = 0.05 if len(combined_sources) > 1 else 0.0
    confidence = round(min(0.99, base_conf + boost), 2)

    explanation = primary.explanation if len(primary.explanation) >= len(secondary.explanation) else secondary.explanation
    why = primary.why_problematic if len(primary.why_problematic) >= len(secondary.why_problematic) else secondary.why_problematic
    fix = primary.suggested_fix if len(primary.suggested_fix) >= len(secondary.suggested_fix) else secondary.suggested_fix

    line_start = min(primary.line_start, secondary.line_start)
    line_end = max(primary.line_end, secondary.line_end)
    snippet = primary.code_snippet
    if source_map and primary.file_path in source_map:
        snippet = extract_snippet(source_map[primary.file_path], line_start, line_end, context=1)

    return primary.model_copy(
        update={
            "severity": winner_sev,
            "line_start": line_start,
            "line_end": line_end,
            "code_snippet": snippet,
            "explanation": explanation,
            "why_problematic": why,
            "suggested_fix": fix,
            "confidence": confidence,
            "verification_status": verification,
            "source": merged_source,
            "sources": combined_sources,
            "rule_id": primary.rule_id or secondary.rule_id,
            "is_cross_file": primary.is_cross_file or secondary.is_cross_file,
            "related_files": sorted(set(primary.related_files + secondary.related_files)),
            "related_symbols": sorted(set(primary.related_symbols + secondary.related_symbols)),
            "evidence": list(dict.fromkeys(primary.evidence + secondary.evidence)),
        }
    )


def merge_and_deduplicate_findings(
    static_findings: List[Finding],
    llm_findings: List[Finding],
    source_map: Dict[str, str] | None = None,
) -> List[Finding]:
    """Merge static + AI findings, deduplicate overlaps, sort, and assign RX IDs."""
    merged: List[Finding] = []

    for candidate in list(static_findings) + list(llm_findings):
        matched_idx = None
        for idx, existing in enumerate(merged):
            if are_findings_duplicate(existing, candidate):
                matched_idx = idx
                break
        if matched_idx is not None:
            merged[matched_idx] = _merge_two(merged[matched_idx], candidate, source_map=source_map)
        else:
            merged.append(candidate)

    # Sort deterministically: severity desc, confidence desc, file path asc, line asc
    merged.sort(
        key=lambda f: (
            -SEVERITY_ORDER[Severity(f.severity)],
            -f.confidence,
            f.file_path,
            f.line_start,
        )
    )

    # Assign stable sequential finding IDs
    final: List[Finding] = []
    for idx, finding in enumerate(merged, start=1):
        final.append(
            finding.model_copy(
                update={
                    "id": f"RX-{idx:03d}",
                    "sources": finding.sources or [str(finding.source)],
                }
            )
        )
    return final


def compute_counts(findings: List[Finding]) -> Tuple[Dict[str, int], Dict[str, int], Dict[str, int]]:
    """Compute (severity_counts, category_counts, file_counts)."""
    sev_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    cat_counts: Dict[str, int] = {}
    file_counts: Dict[str, int] = {}

    for f in findings:
        sev = str(f.severity)
        sev_counts[sev] = sev_counts.get(sev, 0) + 1
        cat = str(f.category)
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
        file_counts[f.file_path] = file_counts.get(f.file_path, 0) + 1

    return sev_counts, dict(sorted(cat_counts.items(), key=lambda x: -x[1])), dict(sorted(file_counts.items(), key=lambda x: -x[1]))


def compute_health_score(severity_counts: Dict[str, int], files_analyzed: int) -> float:
    """Compute a transparent 0-100 code health score weighted by severity and scope."""
    penalty = (
        severity_counts.get("Critical", 0) * 18
        + severity_counts.get("High", 0) * 10
        + severity_counts.get("Medium", 0) * 4
        + severity_counts.get("Low", 0) * 1.5
    )
    # Mild normalization for larger multi-file repositories so score stays meaningful
    divisor = max(1.0, (max(1, files_analyzed) ** 0.5) * 0.85)
    score = max(0.0, min(100.0, 100.0 - (penalty / divisor)))
    return round(score, 1)
