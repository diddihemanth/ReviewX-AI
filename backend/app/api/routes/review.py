"""Code review submission and report retrieval routes."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import require_live_llm_access
from app.database.connection import get_db
from app.schemas.review import CodeReviewRequest, ReviewReport
from app.services.review_service import (
    delete_review_by_id,
    execute_review_pipeline,
    get_review_by_id,
)
from app.utils.file_handler import (
    FileValidationError,
    extract_python_files_from_zip,
    load_sample_project_files,
    validate_code_snippet,
    validate_single_file,
)

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.post("/code", response_model=ReviewReport, status_code=status.HTTP_201_CREATED)
def review_code_snippet(
    request: Request,
    payload: CodeReviewRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReviewReport:
    require_live_llm_access(request, settings, payload.use_llm)
    try:
        extracted = validate_code_snippet(payload.filename, payload.code, settings)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return execute_review_pipeline(
        db=db,
        files=[extracted],
        submission_type="code",
        project_name=payload.project_name,
        settings=settings,
        use_llm=payload.use_llm,
    )


@router.post("/upload", response_model=ReviewReport, status_code=status.HTTP_201_CREATED)
async def review_uploaded_file(
    request: Request,
    file: UploadFile = File(...),
    project_name: str = Form(default=""),
    use_llm: bool = Form(default=True),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReviewReport:
    require_live_llm_access(request, settings, use_llm)
    filename = file.filename or ""
    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    try:
        extracted = validate_single_file(filename, raw_bytes, settings)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    name = project_name.strip() or filename
    return execute_review_pipeline(
        db=db,
        files=[extracted],
        submission_type="upload",
        project_name=name,
        settings=settings,
        use_llm=use_llm,
    )


@router.post("/repository", response_model=ReviewReport, status_code=status.HTTP_201_CREATED)
async def review_repository_zip(
    request: Request,
    file: UploadFile = File(...),
    project_name: str = Form(default=""),
    use_llm: bool = Form(default=True),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReviewReport:
    require_live_llm_access(request, settings, use_llm)
    filename = (file.filename or "").lower()
    if not filename.endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported archive type. Please upload a .zip archive containing Python files.",
        )

    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    try:
        extracted_files, warnings = extract_python_files_from_zip(raw_bytes, settings)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    default_name = (file.filename or "repository").rsplit(".", 1)[0]
    name = project_name.strip() or default_name
    return execute_review_pipeline(
        db=db,
        files=extracted_files,
        submission_type="repository",
        project_name=name,
        settings=settings,
        use_llm=use_llm,
        initial_warnings=warnings,
    )


@router.post("/sample", response_model=ReviewReport, status_code=status.HTTP_201_CREATED)
def review_sample_project(
    request: Request,
    use_llm: bool = True,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReviewReport:
    require_live_llm_access(request, settings, use_llm)
    try:
        files = load_sample_project_files(settings.sample_project_dir, settings)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return execute_review_pipeline(
        db=db,
        files=files,
        submission_type="sample",
        project_name="Sample Python Project",
        settings=settings,
        use_llm=use_llm,
        initial_warnings=[
            "Evaluating sample_project/app source files only (ground_truth.json is strictly excluded)."
        ],
    )


@router.get("/{review_id}", response_model=ReviewReport)
def get_review(review_id: str, db: Session = Depends(get_db)) -> ReviewReport:
    report = get_review_by_id(db=db, review_id=review_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review '{review_id}' not found.",
        )
    return report


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_review(review_id: str, db: Session = Depends(get_db)) -> None:
    deleted = delete_review_by_id(db=db, review_id=review_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review '{review_id}' not found.",
        )
