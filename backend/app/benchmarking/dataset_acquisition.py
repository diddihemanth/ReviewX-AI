"""Guided & manual BugsInPy-compatible real dataset acquisition without code execution."""

from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.orm import Session

from app.benchmarking.bugfix_gt_adapter import extract_ground_truth_from_patch
from app.benchmarking.dataset_manager import (
    _compute_dataset_checksum,
    _resolve_safe_root,
    _row_to_info,
    load_reviewer_files,
)
from app.benchmarking.schemas import BugsInPyImportRequest, DatasetInfo
from app.core.config import Settings
from app.models.benchmark import Dataset, DatasetDefect
from app.utils.file_handler import ExtractedFile


def parse_bugsinpy_kv(text: str) -> Dict[str, str]:
    """Parse key=\"value\" or key=value lines from BugsInPy bug.info / project.info safely."""
    parsed: Dict[str, str] = {}
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key:
            parsed[key] = val
    return parsed


def _compute_files_sha256(files: List[ExtractedFile]) -> str:
    h = hashlib.sha256()
    for f in sorted(files, key=lambda x: x.path):
        h.update(f.path.encode("utf-8"))
        h.update(b"\x00")
        h.update(f.content.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _normalize_source_map_for_diff(files: List[ExtractedFile]) -> Dict[str, str]:
    """Build path lookup supporting both prefixed ('buggy/pkg/mod.py') and stripped ('pkg/mod.py') keys."""
    lookup: Dict[str, str] = {}
    for f in files:
        lookup[f.path] = f.content
        if "/" in f.path:
            stripped = f.path.split("/", 1)[1]
            lookup.setdefault(stripped, f.content)
    return lookup


def import_bugsinpy_snapshot(
    db: Session,
    req: BugsInPyImportRequest,
    settings: Settings,
) -> Tuple[Optional[DatasetInfo], Dict[str, Any]]:
    """Safely import a BugsInPy-style buggy snapshot (+ optional evaluator-only fixed checksum).

    - Never executes setup.sh, run_test.sh, or any Python files.
    - Never overwrites an existing dataset.
    - Rejects path traversal outside workspace root.
    - Flags ambiguous patch regions rather than forcing false precision.
    """
    errors: List[str] = []
    warnings: List[str] = []

    bug_meta = parse_bugsinpy_kv(req.bug_info_text)
    proj_meta = parse_bugsinpy_kv(req.project_info_text)

    buggy_rev = bug_meta.get("buggy_commit_id", "")
    fixed_rev = bug_meta.get("fixed_commit_id", "")
    source_url = req.source_url.strip() or proj_meta.get("github_url", "https://github.com/soarsmu/BugsInPy")

    try:
        buggy_files = load_reviewer_files(req.buggy_source_root, settings)
    except ValueError as exc:
        return None, {"valid": False, "errors": [str(exc)], "warnings": warnings}

    if not buggy_files:
        return None, {"valid": False, "errors": ["No Python source files found in buggy_source_root."], "warnings": warnings}

    buggy_checksum = _compute_files_sha256(buggy_files)

    # Optional evaluator-only fixed snapshot: checksummed only, NEVER stored inside reviewer source_root
    fixed_checksum = ""
    if req.fixed_source_root:
        try:
            buggy_root_resolved = _resolve_safe_root(req.buggy_source_root)
            fixed_root_resolved = _resolve_safe_root(req.fixed_source_root)
            if fixed_root_resolved == buggy_root_resolved or fixed_root_resolved.is_relative_to(buggy_root_resolved):
                errors.append(
                    "Isolation violation: fixed_source_root must be strictly separate from buggy_source_root."
                )
            else:
                fixed_files = load_reviewer_files(req.fixed_source_root, settings)
                if fixed_files:
                    fixed_checksum = _compute_files_sha256(fixed_files)
                else:
                    warnings.append("fixed_source_root contained no Python files; fixed_checksum left empty.")
        except ValueError as exc:
            errors.append(f"Invalid fixed_source_root: {exc}")

    if errors:
        return None, {"valid": False, "errors": errors, "warnings": warnings}

    source_lookup = _normalize_source_map_for_diff(buggy_files)
    extraction = extract_ground_truth_from_patch(
        req.patch_text,
        defect_id_prefix=f"BIP-{req.project_name.upper().replace('-', '_')}-{req.bug_id}",
        buggy_sources=source_lookup,
        description=req.defect_description,
        category=req.defect_category,
        severity=req.severity,
        expected_behavior=req.expected_behavior,
        actual_behavior=req.actual_behavior,
    )
    warnings.extend(extraction.warnings)

    if not extraction.candidates:
        return None, {
            "valid": False,
            "errors": ["Patch contained no valid Python production hunks to extract ground truth from."],
            "warnings": warnings,
            "test_files_skipped": extraction.test_files_skipped,
        }

    # Resolve each candidate file_path to the exact path load_reviewer_files() will emit
    exact_paths = {f.path for f in buggy_files}
    mapped_defects = []
    for cand in extraction.candidates:
        resolved_path = cand.file_path
        if resolved_path not in exact_paths:
            suffix_matches = [p for p in exact_paths if p.endswith("/" + cand.file_path) or cand.file_path.endswith("/" + p)]
            if len(suffix_matches) == 1:
                resolved_path = suffix_matches[0]
            else:
                errors.append(
                    f"Patch references '{cand.file_path}' which could not be uniquely matched in buggy_source_root."
                )
                continue
        rel_mapped = []
        for rf in cand.related_files:
            if rf in exact_paths:
                rel_mapped.append(rf)
            else:
                sm = [p for p in exact_paths if p.endswith("/" + rf) or rf.endswith("/" + p)]
                rel_mapped.append(sm[0] if len(sm) == 1 else rf)
        mapped_defects.append(cand.model_copy(update={"file_path": resolved_path, "related_files": rel_mapped}))

    if errors or not mapped_defects:
        return None, {"valid": False, "errors": errors or ["No defects mapped cleanly."], "warnings": warnings}

    ds_checksum = _compute_dataset_checksum(buggy_files, mapped_defects)

    # Never overwrite an existing dataset with identical name + version + checksum
    dup = (
        db.query(Dataset)
        .filter(Dataset.name == req.name.strip(), Dataset.version == req.version.strip())
        .first()
    )
    if dup is not None:
        return None, {
            "valid": False,
            "errors": [
                f"Dataset '{req.name}' v{req.version} already exists (id={dup.id}). "
                "Existing datasets are immutable and will not be overwritten."
            ],
            "warnings": warnings,
        }

    ds_id = f"ds-bip-{uuid.uuid4().hex[:8]}"
    single_count = sum(1 for d in mapped_defects if not d.is_cross_file)
    cross_count = sum(1 for d in mapped_defects if d.is_cross_file)
    ambiguous_count = sum(1 for d in mapped_defects if d.ambiguous)
    acq_ts = datetime.now(timezone.utc).isoformat()
    val_status = "validated_with_ambiguities" if ambiguous_count > 0 else "validated"

    provenance_parts = [f"bugsinpy:{req.project_name}#{req.bug_id}"]
    if bug_meta.get("python_version"):
        provenance_parts.append(f"py{bug_meta['python_version']}")

    row = Dataset(
        id=ds_id,
        name=req.name.strip(),
        version=req.version.strip(),
        checksum=ds_checksum,
        source_root=req.buggy_source_root.replace("\\", "/").strip(),
        provenance=" | ".join(provenance_parts),
        license=req.license.strip(),
        is_synthetic=1 if req.is_synthetic else 0,
        notes=req.notes.strip() or f"Imported from BugsInPy-compatible snapshot ({req.project_name} bug #{req.bug_id}). Fixed code and patches excluded from reviewer input.",
        ground_truth_version=f"patch-{req.version.strip()}",
        file_count=len(buggy_files),
        single_file_defect_count=single_count,
        cross_file_defect_count=cross_count,
        negative_examples_count=0,
        source_url=source_url,
        buggy_revision=buggy_rev,
        fixed_revision=fixed_rev,
        buggy_checksum=buggy_checksum,
        fixed_checksum=fixed_checksum,
        validation_status=val_status,
        acquisition_timestamp=acq_ts,
        ambiguous_defect_count=ambiguous_count,
        fixed_code_excluded=1,
    )
    db.add(row)
    db.flush()

    for d in mapped_defects:
        db.add(
            DatasetDefect(
                dataset_id=ds_id,
                defect_id=d.defect_id,
                file_path=d.file_path,
                line_start=d.line_start,
                line_end=d.line_end,
                severity=d.severity,
                category=d.category,
                title=d.title,
                description=d.description,
                expected_behavior=d.expected_behavior,
                actual_behavior=d.actual_behavior,
                is_cross_file=1 if d.is_cross_file else 0,
                related_files_json=d.related_files,
                ambiguous=1 if d.ambiguous else 0,
                mapping_confidence=d.mapping_confidence,
                modified_function=d.modified_function,
                exclude_from_strict=1 if d.exclude_from_strict else 0,
                ambiguity_reason=d.ambiguity_reason,
            )
        )

    db.commit()
    db.refresh(row)

    report = {
        "valid": True,
        "dataset_id": ds_id,
        "validation_status": val_status,
        "checked_files": len(buggy_files),
        "imported_defects": len(mapped_defects),
        "ambiguous_defects": ambiguous_count,
        "excluded_from_strict": sum(1 for d in mapped_defects if d.exclude_from_strict),
        "test_files_skipped": extraction.test_files_skipped,
        "buggy_revision": buggy_rev,
        "fixed_revision": fixed_rev,
        "buggy_checksum": buggy_checksum,
        "fixed_checksum": fixed_checksum,
        "fixed_code_excluded": True,
        "warnings": warnings,
        "errors": [],
        "defects_summary": [
            {
                "defect_id": d.defect_id,
                "file_path": d.file_path,
                "line_range": f"{d.line_start}-{d.line_end}",
                "modified_function": d.modified_function,
                "ambiguous": d.ambiguous,
                "exclude_from_strict": d.exclude_from_strict,
                "mapping_confidence": d.mapping_confidence,
                "ambiguity_reason": d.ambiguity_reason,
            }
            for d in mapped_defects
        ],
    }
    return _row_to_info(row), report
