"""Structured finding schemas shared across AST, static analysis, and LLM layers."""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Severity(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class FindingCategory(str, Enum):
    LOGIC_ERROR = "Logic Error"
    RUNTIME_EXCEPTION = "Runtime Exception"
    INCORRECT_CONDITIONAL = "Incorrect Conditional"
    UNSAFE_INPUT_HANDLING = "Unsafe Input Handling"
    SECURITY_VULNERABILITY = "Security Vulnerability"
    INEFFICIENT_ALGORITHM = "Inefficient Algorithm"
    POOR_ERROR_HANDLING = "Poor Error Handling"
    CODE_QUALITY = "Code Quality"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    POTENTIAL_RISK = "potential_risk"


class FindingSource(str, Enum):
    AST = "ast"
    STATIC = "static"
    SEMGREP = "semgrep"
    LLM = "llm"
    MERGED = "merged"


SEVERITY_ORDER = {
    Severity.CRITICAL: 4,
    Severity.HIGH: 3,
    Severity.MEDIUM: 2,
    Severity.LOW: 1,
}


class Finding(BaseModel):
    """Canonical unified code review finding."""

    model_config = ConfigDict(use_enum_values=True)

    id: str = Field(..., description="Unique finding ID")
    title: str = Field(..., min_length=3, max_length=200)
    explanation: str = Field(..., min_length=5)
    severity: Severity
    category: FindingCategory
    file_path: str
    line_start: int = Field(..., ge=1)
    line_end: int = Field(..., ge=1)
    code_snippet: str = Field(default="")
    why_problematic: str = Field(..., min_length=3)
    suggested_fix: str = Field(..., min_length=3)
    confidence: float = Field(..., ge=0.0, le=1.0)
    verification_status: VerificationStatus = Field(default=VerificationStatus.POTENTIAL_RISK)
    source: FindingSource = Field(default=FindingSource.AST)
    sources: List[str] = Field(default_factory=list)
    rule_id: Optional[str] = None
    # Phase 2 optional cross-file intelligence metadata (backward compatible with Phase 1)
    is_cross_file: bool = Field(default=False)
    related_files: List[str] = Field(default_factory=list)
    related_symbols: List[str] = Field(default_factory=list)
    evidence: List[str] = Field(default_factory=list)
    # Phase 8 strict separation: confirmed_defect | potential_risk | code_quality_observation
    defect_classification: str = Field(default="potential_risk")

    @field_validator("line_end")
    @classmethod
    def ensure_line_end_ge_start(cls, value: int, info) -> int:
        start = info.data.get("line_start", 1)
        return max(value, start)


class LLMFindingPayload(BaseModel):
    """Schema requested from LLM structured output before normalization."""

    title: str = Field(..., min_length=3, max_length=200)
    explanation: str = Field(..., min_length=5)
    severity: str = Field(...)
    category: str = Field(...)
    file_path: str = Field(...)
    line_start: int = Field(..., ge=1)
    line_end: Optional[int] = Field(default=None, ge=1)
    code_snippet: str = Field(default="")
    why_problematic: str = Field(..., min_length=3)
    suggested_fix: str = Field(..., min_length=3)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    verification_status: str = Field(default="potential_risk")
    is_cross_file: bool = Field(default=False)
    related_files: List[str] = Field(default_factory=list)
    related_symbols: List[str] = Field(default_factory=list)
    evidence: List[str] = Field(default_factory=list)


class LLMReviewResponse(BaseModel):
    """Top-level structured response expected from an LLM provider."""

    summary: str = Field(default="")
    findings: List[LLMFindingPayload] = Field(default_factory=list)
