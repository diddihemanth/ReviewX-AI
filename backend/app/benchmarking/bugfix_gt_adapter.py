"""Bug-fix unified diff ground-truth extraction adapter with ambiguity flagging and strict isolation.

NEVER executes imported code. Parses unified diffs statically and resolves enclosing
functions via Python AST over buggy source snapshots only.
"""

import ast
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.benchmarking.schemas import DatasetDefectSpec


_DIFF_FILE_RE = re.compile(r"^---\s+(?:a/)?(.+?)(?:\t.*)?$")
_DIFF_NEW_FILE_RE = re.compile(r"^\+\+\+\s+(?:b/)?(.+?)(?:\t.*)?$")
_HUNK_HEADER_RE = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(.*)$")


@dataclass
class DiffHunkRegion:
    file_path: str
    buggy_start: int
    buggy_count: int
    fixed_start: int
    fixed_count: int
    removed_lines: List[Tuple[int, str]] = field(default_factory=list)
    added_lines: List[str] = field(default_factory=list)
    header_context: str = ""


@dataclass
class PatchExtractionResult:
    candidates: List[DatasetDefectSpec] = field(default_factory=list)
    hunks: List[DiffHunkRegion] = field(default_factory=list)
    modified_files: List[str] = field(default_factory=list)
    test_files_skipped: List[str] = field(default_factory=list)
    ambiguous_count: int = 0
    excluded_from_strict_count: int = 0
    warnings: List[str] = field(default_factory=list)


def _is_test_path(path: str) -> bool:
    norm = path.replace("\\", "/").lower()
    parts = norm.split("/")
    name = parts[-1]
    return (
        "tests" in parts
        or "test" in parts
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


def _normalize_diff_path(raw: str) -> str:
    cleaned = raw.replace("\\", "/").strip()
    if cleaned.startswith("a/") or cleaned.startswith("b/"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("./")


def parse_unified_diff(patch_text: str) -> Tuple[List[DiffHunkRegion], List[str]]:
    """Parse a standard unified diff into file/hunk regions without executing any code."""
    hunks: List[DiffHunkRegion] = []
    warnings: List[str] = []
    current_old: Optional[str] = None
    current_new: Optional[str] = None
    active: Optional[DiffHunkRegion] = None
    buggy_line = 0

    for raw_line in patch_text.splitlines():
        m_old = _DIFF_FILE_RE.match(raw_line)
        if m_old:
            current_old = m_old.group(1).strip()
            active = None
            continue

        m_new = _DIFF_NEW_FILE_RE.match(raw_line)
        if m_new:
            current_new = m_new.group(1).strip()
            active = None
            continue

        m_hunk = _HUNK_HEADER_RE.match(raw_line)
        if m_hunk:
            target = current_old if (current_old and current_old != "/dev/null") else current_new
            if not target or target == "/dev/null":
                warnings.append("Encountered hunk without a valid target file path.")
                active = None
                continue
            norm_target = _normalize_diff_path(target)
            if ".." in norm_target.split("/"):
                warnings.append(f"Rejected suspicious diff path containing '..': {target}")
                active = None
                continue
            b_start = int(m_hunk.group(1))
            b_count = int(m_hunk.group(2) if m_hunk.group(2) is not None else "1")
            f_start = int(m_hunk.group(3))
            f_count = int(m_hunk.group(4) if m_hunk.group(4) is not None else "1")
            active = DiffHunkRegion(
                file_path=norm_target,
                buggy_start=max(1, b_start),
                buggy_count=b_count,
                fixed_start=max(1, f_start),
                fixed_count=f_count,
                header_context=(m_hunk.group(5) or "").strip(),
            )
            hunks.append(active)
            buggy_line = max(1, b_start)
            continue

        if active is None:
            continue
        if raw_line.startswith("-") and not raw_line.startswith("---"):
            active.removed_lines.append((buggy_line, raw_line[1:]))
            buggy_line += 1
        elif raw_line.startswith("+") and not raw_line.startswith("+++"):
            active.added_lines.append(raw_line[1:])
        elif raw_line.startswith(" "):
            buggy_line += 1

    return hunks, warnings


def resolve_enclosing_function(source_text: str, line_no: int) -> Optional[str]:
    """Use Python AST to find the innermost function/method enclosing line_no."""
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return None

    best_name: Optional[str] = None
    best_span = 10**9

    def _visit(node: ast.AST, prefix: str = "") -> None:
        nonlocal best_name, best_span
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                _visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                start = getattr(child, "lineno", 0)
                end = getattr(child, "end_lineno", start) or start
                if start <= line_no <= end:
                    span = end - start
                    if span <= best_span:
                        best_span = span
                        best_name = f"{prefix}{child.name}"
                _visit(child, f"{prefix}{child.name}.")

    _visit(tree)
    return best_name


def _is_whitespace_or_comment_only(lines: List[str]) -> bool:
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return False
    return True


def extract_ground_truth_from_patch(
    patch_text: str,
    *,
    defect_id_prefix: str = "BUG",
    buggy_sources: Optional[Dict[str, str]] = None,
    description: str = "",
    category: str = "Logic Error",
    severity: str = "High",
    expected_behavior: str = "",
    actual_behavior: str = "",
) -> PatchExtractionResult:
    """Extract evaluator-only candidate defect regions from a bug-fix unified diff.

    Flags ambiguous locations rather than forcing inaccurate exact-line matches.
    """
    hunks, warnings = parse_unified_diff(patch_text)
    buggy_sources = buggy_sources or {}
    result = PatchExtractionResult(warnings=warnings)

    prod_hunks: List[DiffHunkRegion] = []
    for h in hunks:
        if _is_test_path(h.file_path):
            if h.file_path not in result.test_files_skipped:
                result.test_files_skipped.append(h.file_path)
            continue
        if not h.file_path.endswith(".py"):
            warnings.append(f"Skipped non-Python diff hunk in '{h.file_path}'.")
            continue
        prod_hunks.append(h)

    result.hunks = prod_hunks
    modified_files = sorted({h.file_path for h in prod_hunks})
    result.modified_files = modified_files
    is_cross_file = len(modified_files) > 1
    sprawling = len(prod_hunks) > 4 or sum(len(h.removed_lines) + len(h.added_lines) for h in prod_hunks) > 40

    if sprawling:
        warnings.append(
            f"Patch spans {len(prod_hunks)} production hunks across {len(modified_files)} file(s); "
            "all extracted regions are flagged ambiguous for manual review."
        )

    for idx, h in enumerate(prod_hunks, start=1):
        ambiguous_reasons: List[str] = []
        confidence = 0.90
        exclude_strict = False

        if h.removed_lines:
            line_start = min(ln for ln, _ in h.removed_lines)
            line_end = max(ln for ln, _ in h.removed_lines)
            removed_texts = [t for _, t in h.removed_lines]
            if _is_whitespace_or_comment_only(removed_texts):
                ambiguous_reasons.append("Removed lines are whitespace/comments only.")
                confidence -= 0.45
                exclude_strict = True
        else:
            # Pure addition patch has no exact removed buggy line
            line_start = h.buggy_start
            line_end = max(line_start, h.buggy_start + max(0, h.buggy_count - 1))
            ambiguous_reasons.append("Pure-addition fix hunk has no removed buggy line anchor.")
            confidence -= 0.35
            exclude_strict = True

        if sprawling:
            ambiguous_reasons.append("Sprawling multi-hunk patch may include unrelated refactors.")
            confidence -= 0.25
            exclude_strict = True

        # Resolve enclosing function from buggy source if provided
        mod_func: Optional[str] = None
        src_text = buggy_sources.get(h.file_path)
        if src_text is None:
            # Match suffix if caller passed basename or subdirectory-relative keys
            suffix_hits = [k for k in buggy_sources if k.endswith("/" + h.file_path) or h.file_path.endswith("/" + k)]
            if len(suffix_hits) == 1:
                src_text = buggy_sources[suffix_hits[0]]

        if src_text is not None:
            mod_func = resolve_enclosing_function(src_text, line_start)
            max_line = max(1, len(src_text.splitlines()))
            if line_start > max_line:
                ambiguous_reasons.append(
                    f"Extracted buggy line {line_start} exceeds file length ({max_line})."
                )
                confidence -= 0.4
                exclude_strict = True
            else:
                line_end = min(max(line_start, line_end), max_line)
        elif h.header_context:
            m_fn = re.search(r"def\s+([A-Za-z_][A-Za-z0-9_]*)", h.header_context)
            if m_fn:
                mod_func = m_fn.group(1)

        ambiguous = len(ambiguous_reasons) > 0
        confidence = round(max(0.1, min(1.0, confidence)), 2)
        if ambiguous:
            result.ambiguous_count += 1
        if exclude_strict:
            result.excluded_from_strict_count += 1

        suffix = f"-H{idx}" if len(prod_hunks) > 1 else ""
        did = f"{defect_id_prefix}{suffix}"
        title = description.strip() if description.strip() else f"Bug-fix region in {h.file_path}:{line_start}"
        if mod_func and not description.strip():
            title = f"Bug-fix region in {mod_func} ({h.file_path}:{line_start})"

        result.candidates.append(
            DatasetDefectSpec(
                defect_id=did,
                file_path=h.file_path,
                line_start=line_start,
                line_end=line_end,
                severity=severity,
                category=category,
                title=title[:240],
                description=description.strip(),
                expected_behavior=expected_behavior.strip(),
                actual_behavior=actual_behavior.strip(),
                is_cross_file=is_cross_file,
                related_files=modified_files if is_cross_file else [h.file_path],
                ambiguous=ambiguous,
                mapping_confidence=confidence,
                modified_function=mod_func,
                exclude_from_strict=exclude_strict,
                ambiguity_reason=" ".join(ambiguous_reasons),
            )
        )

    return result


def assert_no_evaluator_leakage(
    reviewer_payload_text: str,
    *,
    forbidden_fixed_snippets: Optional[List[str]] = None,
    forbidden_defect_ids: Optional[List[str]] = None,
    forbidden_commit_ids: Optional[List[str]] = None,
    forbidden_gt_titles: Optional[List[str]] = None,
) -> List[str]:
    """Return a list of any evaluator-only tokens detected inside reviewer inputs."""
    violations: List[str] = []
    haystack = reviewer_payload_text or ""

    # Diff markers should never appear inside raw reviewer code prompts
    for marker in ("diff --git ", "@@ -"):
        if marker in haystack:
            violations.append(f"Unified diff marker leaked into reviewer input: '{marker.strip()}'")

    for label, items in (
        ("fixed_snippet", forbidden_fixed_snippets or []),
        ("defect_id", forbidden_defect_ids or []),
        ("commit_id", forbidden_commit_ids or []),
        ("gt_title", forbidden_gt_titles or []),
    ):
        for token in items:
            cleaned = (token or "").strip()
            if len(cleaned) >= 4 and cleaned in haystack:
                violations.append(f"Leaked {label}: '{cleaned[:48]}'")

    return violations
