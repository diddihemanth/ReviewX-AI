"""Dataset management with strict separation between reviewer inputs and evaluator ground truth."""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.benchmarking.schemas import (
    DatasetDefectSpec,
    DatasetImportRequest,
    DatasetInfo,
    DatasetValidationReport,
)
from app.core.config import PROJECT_ROOT, Settings
from app.models.benchmark import Dataset, DatasetDefect
from app.utils.file_handler import ExtractedFile, EXCLUDED_GROUND_TRUTH_NAMES, IGNORED_DIRS


SAMPLE_DATASET_ID = "ds-sample-v1"


def _parse_line_range(raw: Any) -> Tuple[int, int]:
    if isinstance(raw, int):
        return raw, raw
    s = str(raw).strip()
    if "-" in s:
        a, b = s.split("-", 1)
        return int(a.strip()), int(b.strip())
    v = int(s)
    return v, v


def _resolve_safe_root(source_root: str) -> Path:
    """Resolve dataset source directory strictly inside the project root."""
    candidate = (PROJECT_ROOT / source_root).resolve()
    if not candidate.is_relative_to(PROJECT_ROOT.resolve()):
        raise ValueError("Dataset source_root must reside within the repository workspace.")
    return candidate


def _compute_dataset_checksum(files: List[ExtractedFile], defects: List[DatasetDefectSpec]) -> str:
    h = hashlib.sha256()
    for f in sorted(files, key=lambda x: x.path):
        h.update(f.path.encode("utf-8"))
        h.update(b"\x00")
        h.update(f.content.encode("utf-8"))
        h.update(b"\x00")
    for d in sorted(defects, key=lambda x: x.defect_id):
        h.update(json.dumps(d.model_dump(), sort_keys=True).encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _manifest_to_defects(manifest: Dict[str, Any]) -> Tuple[List[DatasetDefectSpec], List[str]]:
    errors: List[str] = []
    defects: List[DatasetDefectSpec] = []
    seen_ids = set()

    def _consume(raw_list: Any, is_cross_file: bool) -> None:
        if raw_list is None:
            return
        if not isinstance(raw_list, list):
            errors.append("Manifest defect list must be a JSON array.")
            return
        for idx, item in enumerate(raw_list):
            if not isinstance(item, dict):
                errors.append(f"Defect entry #{idx} is not an object.")
                continue
            did = str(item.get("id") or item.get("defect_id") or "").strip()
            if not did:
                errors.append(f"Defect entry #{idx} missing id/defect_id.")
                continue
            if did in seen_ids:
                errors.append(f"Duplicate defect ID detected: '{did}'.")
                continue
            seen_ids.add(did)

            fpath = str(item.get("file") or item.get("file_path") or "").replace("\\", "/").strip()
            if not fpath or ".." in fpath.split("/"):
                errors.append(f"Defect '{did}' has invalid file path '{fpath}'.")
                continue

            try:
                ls, le = _parse_line_range(item.get("line_range", item.get("line_start", 0)))
            except (ValueError, TypeError):
                errors.append(f"Defect '{did}' has invalid line_range.")
                continue
            if ls < 1 or le < ls:
                errors.append(f"Defect '{did}' has invalid line bounds ({ls}-{le}).")
                continue

            defects.append(
                DatasetDefectSpec(
                    defect_id=did,
                    file_path=fpath,
                    line_start=ls,
                    line_end=le,
                    severity=str(item.get("severity") or "Medium"),
                    category=str(item.get("category") or "Logic Error"),
                    title=str(item.get("title") or did),
                    description=str(item.get("description") or ""),
                    expected_behavior=str(item.get("expected_behavior") or ""),
                    actual_behavior=str(item.get("actual_behavior") or ""),
                    is_cross_file=is_cross_file or bool(item.get("is_cross_file", False)),
                    related_files=list(item.get("related_files") or [fpath]),
                )
            )

    _consume(manifest.get("defects"), is_cross_file=False)
    _consume(manifest.get("cross_file_defects"), is_cross_file=True)
    return defects, errors


def load_reviewer_files(dataset_source_root: str, settings: Settings) -> List[ExtractedFile]:
    """REVIEWER INPUT PATH ONLY: loads Python source files, strictly excluding ground truth."""
    root = _resolve_safe_root(dataset_source_root)
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Dataset source directory not found: {dataset_source_root}")

    files: List[ExtractedFile] = []
    # Include parent folder prefix (e.g. 'app/auth.py') when root is 'sample_project/app'
    prefix = root.name if root.name != "sample_project" else ""
    for candidate in sorted(root.rglob("*.py")):
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            continue
        rel = resolved.relative_to(root)
        if any(p in IGNORED_DIRS for p in rel.parts):
            continue
        if rel.name.lower() in EXCLUDED_GROUND_TRUTH_NAMES:
            continue
        raw = resolved.read_bytes()
        text = raw.decode("utf-8", errors="strict")
        if not text.strip():
            continue
        display_path = f"{prefix}/{rel.as_posix()}" if prefix else rel.as_posix()
        files.append(
            ExtractedFile(
                path=display_path,
                content=text,
                size_bytes=len(raw),
                line_count=len(text.splitlines()),
            )
        )
    return files


def load_evaluator_defects(db: Session, dataset_id: str) -> List[DatasetDefectSpec]:
    """EVALUATOR INPUT PATH ONLY: returns ground-truth defects for offline matching."""
    rows = (
        db.query(DatasetDefect)
        .filter(DatasetDefect.dataset_id == dataset_id)
        .order_by(DatasetDefect.defect_id)
        .all()
    )
    return [
        DatasetDefectSpec(
            defect_id=r.defect_id,
            file_path=r.file_path,
            line_start=r.line_start,
            line_end=r.line_end,
            severity=r.severity,
            category=r.category,
            title=r.title,
            description=r.description,
            expected_behavior=r.expected_behavior,
            actual_behavior=r.actual_behavior,
            is_cross_file=bool(r.is_cross_file),
            related_files=list(r.related_files_json or [r.file_path]),
            ambiguous=bool(getattr(r, "ambiguous", 0)),
            mapping_confidence=float(getattr(r, "mapping_confidence", 1.0) or 1.0),
            modified_function=getattr(r, "modified_function", None),
            exclude_from_strict=bool(getattr(r, "exclude_from_strict", 0)),
            ambiguity_reason=getattr(r, "ambiguity_reason", "") or "",
        )
        for r in rows
    ]


def validate_dataset_manifest(
    source_root: str,
    manifest: Dict[str, Any],
    settings: Settings,
) -> Tuple[DatasetValidationReport, List[ExtractedFile], List[DatasetDefectSpec]]:
    """Validate dataset manifest files, line ranges, and duplicate IDs without silent repair."""
    errors: List[str] = []
    warnings: List[str] = []
    try:
        files = load_reviewer_files(source_root, settings)
    except ValueError as exc:
        return DatasetValidationReport(valid=False, errors=[str(exc)]), [], []

    file_lines = {f.path: f.line_count for f in files}
    defects, parse_errors = _manifest_to_defects(manifest)
    errors.extend(parse_errors)

    if not files:
        errors.append("No Python source files found in source_root.")
    if not defects:
        errors.append("Dataset manifest contains no valid defect definitions.")

    for d in defects:
        if d.file_path not in file_lines:
            errors.append(f"Defect '{d.defect_id}' references missing file '{d.file_path}'.")
        elif d.line_end > file_lines[d.file_path]:
            errors.append(
                f"Defect '{d.defect_id}' line range {d.line_start}-{d.line_end} exceeds "
                f"{d.file_path} length ({file_lines[d.file_path]} lines)."
            )
        for rf in d.related_files:
            if rf not in file_lines:
                warnings.append(f"Defect '{d.defect_id}' related file '{rf}' not found in source_root.")

    return (
        DatasetValidationReport(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            checked_files=len(files),
            checked_defects=len(defects),
        ),
        files,
        defects,
    )


def _row_to_info(row: Dataset) -> DatasetInfo:
    return DatasetInfo(
        dataset_id=row.id,
        name=row.name,
        version=row.version,
        checksum=row.checksum,
        provenance=row.provenance,
        license=row.license,
        is_synthetic=bool(row.is_synthetic),
        notes=row.notes,
        source_root=row.source_root,
        file_count=row.file_count,
        single_file_defect_count=row.single_file_defect_count,
        cross_file_defect_count=row.cross_file_defect_count,
        total_defect_count=row.single_file_defect_count + row.cross_file_defect_count,
        negative_examples_count=row.negative_examples_count,
        ground_truth_version=row.ground_truth_version,
        source_url=getattr(row, "source_url", "") or "",
        buggy_revision=getattr(row, "buggy_revision", "") or "",
        fixed_revision=getattr(row, "fixed_revision", "") or "",
        buggy_checksum=getattr(row, "buggy_checksum", "") or "",
        fixed_checksum=getattr(row, "fixed_checksum", "") or "",
        validation_status=getattr(row, "validation_status", "validated") or "validated",
        acquisition_timestamp=getattr(row, "acquisition_timestamp", "") or "",
        ambiguous_defect_count=int(getattr(row, "ambiguous_defect_count", 0) or 0),
        fixed_code_excluded=bool(getattr(row, "fixed_code_excluded", 1)),
        created_at=row.created_at,
    )


def ensure_sample_dataset_registered(db: Session, settings: Settings) -> DatasetInfo:
    """Idempotently register the built-in 21-defect sample project without modifying it."""
    existing = db.query(Dataset).filter(Dataset.id == SAMPLE_DATASET_ID).first()
    if existing is not None:
        return _row_to_info(existing)

    gt_path = PROJECT_ROOT / "sample_project" / "ground_truth.json"
    if not gt_path.exists():
        raise ValueError("Built-in sample ground_truth.json not found.")

    manifest = json.loads(gt_path.read_text(encoding="utf-8"))
    source_root = "sample_project/app"
    val, files, defects = validate_dataset_manifest(source_root, manifest, settings)
    if not val.valid:
        raise ValueError(f"Sample dataset validation failed: {val.errors}")

    checksum = _compute_dataset_checksum(files, defects)
    single_count = sum(1 for d in defects if not d.is_cross_file)
    cross_count = sum(1 for d in defects if d.is_cross_file)

    row = Dataset(
        id=SAMPLE_DATASET_ID,
        name="ReviewX AI Sample Python Project (21 Defects)",
        version="1.0.0",
        checksum=checksum,
        source_root=source_root,
        provenance="reviewx-built-in-synthetic-benchmark",
        license="internal-synthetic",
        is_synthetic=1,
        notes="Development evaluation dataset with 18 planted single-file defects and 3 planted cross-file defects. Not a real-world benchmark.",
        ground_truth_version="1.0",
        file_count=len(files),
        single_file_defect_count=single_count,
        cross_file_defect_count=cross_count,
        negative_examples_count=0,
    )
    db.add(row)
    db.flush()

    for d in defects:
        db.add(
            DatasetDefect(
                dataset_id=row.id,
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
            )
        )
    try:
        db.commit()
        db.refresh(row)
        return _row_to_info(row)
    except IntegrityError:
        db.rollback()
        winner = db.query(Dataset).filter(Dataset.id == SAMPLE_DATASET_ID).first()
        if winner is not None:
            return _row_to_info(winner)
        raise


def import_dataset(
    db: Session, req: DatasetImportRequest, settings: Settings
) -> Tuple[Optional[DatasetInfo], DatasetValidationReport]:
    val, files, defects = validate_dataset_manifest(req.source_root, req.manifest, settings)
    if not val.valid:
        return None, val

    ds_id = f"ds-{uuid.uuid4().hex[:10]}"
    checksum = _compute_dataset_checksum(files, defects)
    single_count = sum(1 for d in defects if not d.is_cross_file)
    cross_count = sum(1 for d in defects if d.is_cross_file)
    neg_count = int(req.manifest.get("negative_examples_count", 0) or 0)

    row = Dataset(
        id=ds_id,
        name=req.name.strip(),
        version=req.version.strip(),
        checksum=checksum,
        source_root=req.source_root.replace("\\", "/").strip(),
        provenance=req.provenance.strip(),
        license=req.license.strip(),
        is_synthetic=1 if req.is_synthetic else 0,
        notes=req.notes.strip(),
        ground_truth_version=str(req.manifest.get("ground_truth_version", req.version)),
        file_count=len(files),
        single_file_defect_count=single_count,
        cross_file_defect_count=cross_count,
        negative_examples_count=neg_count,
    )
    db.add(row)
    db.flush()
    for d in defects:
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
            )
        )
    db.commit()
    db.refresh(row)
    return _row_to_info(row), val


def list_datasets(db: Session, settings: Settings) -> List[DatasetInfo]:
    ensure_sample_dataset_registered(db, settings)
    rows = db.query(Dataset).order_by(Dataset.created_at.desc()).all()
    return [_row_to_info(r) for r in rows]


def get_dataset_info(db: Session, dataset_id: str) -> Optional[DatasetInfo]:
    row = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    return _row_to_info(row) if row else None
