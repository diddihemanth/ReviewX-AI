"""Dashboard analytics and safe non-secret settings endpoints."""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.analyzers.static_analyzer import is_semgrep_available
from app.benchmarking.live_validator import validate_live_provider
from app.core.config import Settings, get_settings
from app.core.rate_limit import require_live_llm_access
from app.database.connection import get_db
from app.services.llm_service import list_gemini_models
from app.schemas.review import DashboardStatsResponse, HealthResponse, SettingsStatusResponse
from app.services.review_service import get_dashboard_stats

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardStatsResponse)
def dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsResponse:
    return get_dashboard_stats(db)


@router.get("/health", response_model=HealthResponse)
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    db_dialect = "sqlite" if settings.database_url.startswith("sqlite") else "postgresql"
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        database=db_dialect,
        llm_provider=settings.llm_provider,
        llm_configured=settings.has_api_key(),
        public_live_llm_enabled=settings.enable_public_live_llm,
        semgrep_available=is_semgrep_available(),
    )


@router.get("/settings/provider-diagnostics")
def provider_diagnostics(
    request: Request,
    provider: str | None = Query(default=None),
    model: str | None = Query(default=None),
    probe: bool = Query(default=False),
    settings: Settings = Depends(get_settings),
):
    """Return safe, non-secret LLM provider readiness and optional live connection test."""
    require_live_llm_access(request, settings, probe)
    return validate_live_provider(
        settings,
        provider_name=provider,
        model_name=model,
        probe_connectivity=probe,
    )


@router.get("/settings/gemini-models")
def gemini_models_diagnostic(
    request: Request,
    settings: Settings = Depends(get_settings),
):
    """Safely list generateContent-capable Gemini models available to the configured API key."""
    require_live_llm_access(request, settings, True)
    return list_gemini_models(settings)


@router.get("/settings/status", response_model=SettingsStatusResponse)
def settings_status(settings: Settings = Depends(get_settings)) -> SettingsStatusResponse:
    sample_dir = settings.sample_project_dir
    sample_files = list(sample_dir.rglob("*.py")) if sample_dir.exists() else []
    db_dialect = "sqlite" if settings.database_url.startswith("sqlite") else "postgresql"

    providers = [
        {
            "id": "gemini",
            "name": "Google Gemini",
            "configured": settings.has_api_key("gemini"),
            "active": True,
            "env_var": "GEMINI_API_KEY",
            "status": "supported",
        },
    ]

    return SettingsStatusResponse(
        app_name=settings.app_name,
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
        llm_temperature=settings.llm_temperature,
        llm_timeout_seconds=settings.llm_timeout_seconds,
        providers=providers,
        max_upload_size_mb=settings.max_upload_size_mb,
        max_zip_files=settings.max_zip_files,
        max_zip_uncompressed_mb=settings.max_zip_uncompressed_mb,
        enable_semgrep=settings.enable_semgrep,
        semgrep_available=is_semgrep_available(),
        database_dialect=db_dialect,
        sample_project_available=len(sample_files) > 0,
        sample_file_count=len(sample_files),
    )
