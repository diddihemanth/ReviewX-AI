"""REST API routes for Repository Intelligence & cross-file reviews."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import require_live_llm_access
from app.database.connection import get_db
from app.repository_intelligence.intelligence_service import (
    analyze_and_index_repository,
    delete_repository,
    get_last_repository_context,
    get_repository_call_graph,
    get_repository_dependencies,
    get_repository_detail,
    get_repository_file_content,
    get_repository_symbols,
    list_repositories,
    run_repository_aware_review,
    search_repository,
)
from app.schemas.repository import (
    CallGraphResponse,
    DependencyGraphResponse,
    RepositoryContextReport,
    RepositoryDetailResponse,
    RepositoryListResponse,
    RepositoryReviewRequest,
    SearchRequest,
    SearchResponse,
    SymbolListResponse,
)
from app.schemas.review import ReviewReport
from app.utils.file_handler import (
    FileValidationError,
    extract_python_files_from_zip,
    load_sample_project_files,
)

router = APIRouter(prefix="/repositories", tags=["repository-intelligence"])


@router.get("", response_model=RepositoryListResponse)
def list_indexed_repositories(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> RepositoryListResponse:
    items, total = list_repositories(db=db, limit=limit, offset=offset)
    return RepositoryListResponse(items=items, total=total)


@router.post("/analyze", response_model=RepositoryDetailResponse, status_code=status.HTTP_201_CREATED)
async def analyze_repository(
    file: UploadFile = File(...),
    name: str = Form(default=""),
    repository_id: str = Form(default=""),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RepositoryDetailResponse:
    filename = (file.filename or "").lower()
    if not filename.endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported archive type. Upload a .zip archive containing Python source files.",
        )

    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    try:
        extracted_files, _warnings = extract_python_files_from_zip(raw_bytes, settings)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    repo_name = name.strip() or (file.filename or "repository").rsplit(".", 1)[0]
    existing_id = repository_id.strip() or None
    return analyze_and_index_repository(
        db=db,
        files=extracted_files,
        name=repo_name,
        source_type="zip",
        settings=settings,
        existing_repository_id=existing_id,
    )


@router.post("/analyze-sample", response_model=RepositoryDetailResponse, status_code=status.HTTP_201_CREATED)
def analyze_sample_repository(
    repository_id: str = Query(default=""),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RepositoryDetailResponse:
    try:
        files = load_sample_project_files(settings.sample_project_dir, settings)
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    return analyze_and_index_repository(
        db=db,
        files=files,
        name="Sample Python Repository",
        source_type="sample",
        settings=settings,
        existing_repository_id=repository_id.strip() or None,
    )


@router.get("/{repository_id}", response_model=RepositoryDetailResponse)
def get_repository(
    repository_id: str,
    db: Session = Depends(get_db),
) -> RepositoryDetailResponse:
    detail = get_repository_detail(db=db, repository_id=repository_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return detail


@router.delete("/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_repository(
    repository_id: str,
    db: Session = Depends(get_db),
) -> None:
    deleted = delete_repository(db=db, repository_id=repository_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )


@router.get("/{repository_id}/symbols", response_model=SymbolListResponse)
def list_symbols(
    repository_id: str,
    file_path: str | None = Query(default=None),
    symbol_type: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> SymbolListResponse:
    if get_repository_detail(db, repository_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    items, total = get_repository_symbols(
        db=db,
        repository_id=repository_id,
        file_path=file_path,
        symbol_type=symbol_type,
        limit=limit,
        offset=offset,
    )
    return SymbolListResponse(repository_id=repository_id, items=items, total=total)


@router.get("/{repository_id}/dependencies", response_model=DependencyGraphResponse)
def get_dependencies(
    repository_id: str,
    db: Session = Depends(get_db),
) -> DependencyGraphResponse:
    graph = get_repository_dependencies(db=db, repository_id=repository_id)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return graph


@router.get("/{repository_id}/call-graph", response_model=CallGraphResponse)
def get_call_graph(
    repository_id: str,
    symbol: str | None = Query(default=None),
    limit: int = Query(default=300, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> CallGraphResponse:
    graph = get_repository_call_graph(
        db=db,
        repository_id=repository_id,
        symbol_query=symbol,
        limit=limit,
    )
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return graph


@router.get("/{repository_id}/files/content")
def get_file_content(
    repository_id: str,
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    if ".." in path.replace("\\", "/").split("/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
    data = get_repository_file_content(db=db, repository_id=repository_id, file_path=path)
    if data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source file not found.")
    return data


@router.post("/{repository_id}/search", response_model=SearchResponse)
def search_code(
    repository_id: str,
    payload: SearchRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SearchResponse:
    allowed_modes = {"hybrid", "semantic", "keyword", "symbol"}
    mode = payload.mode.lower()
    if mode not in allowed_modes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported search mode '{payload.mode}'. Use one of: {sorted(allowed_modes)}",
        )
    res = search_repository(
        db=db,
        repository_id=repository_id,
        query=payload.query,
        settings=settings,
        mode=mode,
        path_prefix=payload.path_prefix,
        top_k=payload.top_k,
    )
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return res


@router.post("/{repository_id}/review", response_model=ReviewReport, status_code=status.HTTP_201_CREATED)
def review_repository(
    repository_id: str,
    request: Request,
    payload: RepositoryReviewRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReviewReport:
    require_live_llm_access(request, settings, payload.use_llm)
    report = run_repository_aware_review(
        db=db,
        repository_id=repository_id,
        settings=settings,
        query=payload.query,
        target_files=payload.target_files,
        use_llm=payload.use_llm,
        max_context_chars=payload.max_context_chars,
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return report


@router.get("/{repository_id}/context", response_model=RepositoryContextReport)
def get_context(
    repository_id: str,
    query: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RepositoryContextReport:
    ctx = get_last_repository_context(
        db=db,
        repository_id=repository_id,
        settings=settings,
        query=query,
    )
    if ctx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Repository '{repository_id}' not found.",
        )
    return ctx
