"""Request and response schemas for reviews, history, dashboard, and health."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.finding import Finding


class CodeReviewRequest(BaseModel):
    """Payload for POST /api/reviews/code."""

    code: str = Field(..., min_length=1, max_length=200_000)
    filename: str = Field(default="snippet.py", min_length=1, max_length=120)
    project_name: str = Field(default="Code Snippet", min_length=1, max_length=120)
    use_llm: bool = Field(default=True)

    @field_validator("code")
    @classmethod
    def reject_blank_code(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Source code cannot be empty or whitespace only.")
        return value

    @field_validator("filename")
    @classmethod
    def validate_python_filename(cls, value: str) -> str:
        cleaned = value.strip().replace("\\", "/")
        if ".." in cleaned.split("/"):
            raise ValueError("Filename must not contain path traversal segments.")
        if not cleaned.endswith(".py"):
            cleaned = f"{cleaned}.py"
        return cleaned


class SourceFileEntry(BaseModel):
    """Metadata and content for a reviewed Python source file."""

    path: str
    content: str
    line_count: int


class ComplexityMetric(BaseModel):
    """Per-file AST complexity summary."""

    file_path: str
    functions: int = 0
    classes: int = 0
    lines_of_code: int = 0
    max_function_complexity: int = 1
    avg_function_complexity: float = 1.0
    max_nesting_depth: int = 0


class SeverityBreakdown(BaseModel):
    Critical: int = 0
    High: int = 0
    Medium: int = 0
    Low: int = 0


class ReviewSummary(BaseModel):
    """Compact review record used in history lists and dashboard tables."""

    review_id: str
    submission_type: str
    project_name: str
    created_at: datetime
    source_code_hash: str
    status: str
    duration_ms: int
    total_findings: int
    severity_counts: SeverityBreakdown
    health_score: float
    files_analyzed: int
    lines_analyzed: int
    llm_provider: str
    llm_model: str
    llm_used: bool
    semgrep_used: bool


class ReviewReport(ReviewSummary):
    """Full review report returned by review endpoints and detail fetches."""

    summary_text: str
    error_message: Optional[str] = None
    findings: List[Finding] = Field(default_factory=list)
    category_counts: Dict[str, int] = Field(default_factory=dict)
    file_counts: Dict[str, int] = Field(default_factory=dict)
    complexity_metrics: List[ComplexityMetric] = Field(default_factory=list)
    source_files: List[SourceFileEntry] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    metrics: Dict[str, Any] = Field(default_factory=dict)
    # Optional repository intelligence metadata
    repository_id: Optional[str] = None
    repository_context: Optional[Dict[str, Any]] = None


class ReviewHistoryResponse(BaseModel):
    items: List[ReviewSummary]
    total: int


class ReviewComparisonResponse(BaseModel):
    left: ReviewSummary
    right: ReviewSummary
    delta_total_findings: int
    delta_critical: int
    delta_high: int
    delta_medium: int
    delta_low: int
    delta_health_score: float
    delta_duration_ms: int


class DashboardStatsResponse(BaseModel):
    total_reviews: int
    total_issues_detected: int
    critical_issues: int
    high_issues: int
    medium_issues: int
    low_issues: int
    average_duration_ms: float
    average_health_score: float
    recent_reviews: List[ReviewSummary]
    category_breakdown: Dict[str, int]
    submission_type_breakdown: Dict[str, int]


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    database: str
    llm_provider: str
    llm_configured: bool
    public_live_llm_enabled: bool = False
    semgrep_available: bool
    version: str = "1.0.0"


class SettingsStatusResponse(BaseModel):
    app_name: str
    llm_provider: str
    llm_model: str
    llm_temperature: float
    llm_timeout_seconds: int
    providers: List[Dict[str, Any]]
    max_upload_size_mb: int
    max_zip_files: int
    max_zip_uncompressed_mb: int
    enable_semgrep: bool
    semgrep_available: bool
    database_dialect: str
    sample_project_available: bool
    sample_file_count: int
