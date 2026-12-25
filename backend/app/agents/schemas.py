"""Strict Pydantic schemas for Phase 3 Multi-Agent AI Code Review."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class AgentFindingStatus(str, Enum):
    CONFIRMED_DEFECT = "Confirmed Defect"
    POTENTIAL_RISK = "Potential Risk"
    ARCHITECTURAL_OBSERVATION = "Architectural Observation"
    NEEDS_HUMAN_REVIEW = "Needs Human Review"


class AgentSeverity(str, Enum):
    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"
    INFORMATIONAL = "Informational"


class VerificationDecisionType(str, Enum):
    VERIFIED = "Verified"
    REJECTED = "Rejected"
    NEEDS_HUMAN_REVIEW = "Needs human review"
    DUPLICATE = "Duplicate"
    INSUFFICIENT_EVIDENCE = "Insufficient evidence"


class ExecutionMode(str, Enum):
    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"


class VerificationMode(str, Enum):
    """Configurable verification strictness policy (Phase 16)."""

    HARD_REJECT = "hard_reject"
    SOFT_DOWNGRADE = "soft_downgrade"
    CALIBRATED = "calibrated"


AGENT_SEVERITY_RANK = {
    AgentSeverity.CRITICAL: 5,
    AgentSeverity.HIGH: 4,
    AgentSeverity.MEDIUM: 3,
    AgentSeverity.LOW: 2,
    AgentSeverity.INFORMATIONAL: 1,
}


class RawAgentFinding(BaseModel):
    """Schema accepted from reviewer agent structured JSON output."""

    category: str = Field(default="Logic Error")
    title: str = Field(..., min_length=3, max_length=220)
    description: str = Field(..., min_length=5)
    file_path: str = Field(..., min_length=1)
    line_start: int = Field(..., ge=1)
    line_end: Optional[int] = Field(default=None, ge=1)
    severity: str = Field(default="Medium")
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    status: str = Field(default="Potential Risk")
    evidence: str = Field(default="")
    reasoning: str = Field(default="")
    suggested_fix: str = Field(default="Review and remediate the flagged code path.")
    related_files: List[str] = Field(default_factory=list)
    related_symbols: List[str] = Field(default_factory=list)


class RawAgentReviewOutput(BaseModel):
    summary: str = Field(default="")
    findings: List[RawAgentFinding] = Field(default_factory=list)


class CandidateAgentFinding(BaseModel):
    """Normalized candidate finding produced by a specialized reviewer or static pass."""

    model_config = ConfigDict(use_enum_values=True)

    finding_id: str
    agent_name: str
    category: str
    title: str
    description: str
    file_path: str
    line_start: int = Field(..., ge=1)
    line_end: int = Field(..., ge=1)
    severity: AgentSeverity
    confidence: float = Field(..., ge=0.0, le=1.0)
    status: AgentFindingStatus = Field(default=AgentFindingStatus.POTENTIAL_RISK)
    evidence: str = Field(default="")
    reasoning: str = Field(default="")
    suggested_fix: str = Field(default="")
    related_files: List[str] = Field(default_factory=list)
    related_symbols: List[str] = Field(default_factory=list)
    rule_id: Optional[str] = None
    is_cross_file: bool = False
    verification_status: str = "pending"
    verification_reason: str = ""
    ground_truth_id: Optional[str] = None  # Populated ONLY by offline evaluation harness


class GeneratedTestItem(BaseModel):
    test_id: str
    title: str
    target_file: str
    target_symbol: str = ""
    test_type: str = "unit"  # regression | boundary | unit | security
    framework: str = "pytest"
    description: str = ""
    related_finding_hint: str = ""
    test_code: str
    validation_status: str = "proposed"  # proposed | syntactically_validated | syntax_error
    syntax_error: Optional[str] = None
    executed: bool = False  # Always False: untrusted code is never auto-executed


class RawTestGenOutput(BaseModel):
    framework: str = "pytest"
    summary: str = ""
    tests: List[Dict[str, Any]] = Field(default_factory=list)


class RawVerificationDecision(BaseModel):
    candidate_id: str
    decision: str
    reason: str = Field(..., min_length=3)
    adjusted_severity: Optional[str] = None
    adjusted_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    duplicate_of: Optional[str] = None


class RawVerificationOutput(BaseModel):
    summary: str = ""
    decisions: List[RawVerificationDecision] = Field(default_factory=list)


class VerificationDecisionRecord(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    candidate_id: str
    agent_name: str
    decision: VerificationDecisionType
    reason: str
    severity_before: str
    severity_after: str
    confidence_before: float
    confidence_after: float
    verified_by: str
    duplicate_of: Optional[str] = None


class ConsolidatedFinding(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    finding_id: str
    category: str
    title: str
    description: str
    file_path: str
    line_start: int
    line_end: int
    severity: AgentSeverity
    confidence_before_verification: float
    confidence_after_verification: float
    status: AgentFindingStatus
    evidence: str
    reasoning: str
    suggested_fix: str
    related_files: List[str] = Field(default_factory=list)
    related_symbols: List[str] = Field(default_factory=list)
    is_cross_file: bool = False
    detected_by: List[str] = Field(default_factory=list)
    agent_explanations: Dict[str, str] = Field(default_factory=dict)
    verified_by: Optional[str] = None
    verification_status: str
    verification_reason: str = ""
    rejected_by_verification: bool = False
    was_downgraded: bool = False
    verification_mode: str = "hard_reject"
    has_disagreement: bool = False
    disagreement_details: Optional[str] = None
    rule_id: Optional[str] = None


class AgentExecutionRecord(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    agent_name: str
    status: AgentStatus
    provider: str = "none"
    model: str = "none"
    prompt_version: str = "v1.0"
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: int = 0
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    usage_is_actual: bool = False
    estimated_tokens: int = 0
    findings_count: int = 0
    error_message: Optional[str] = None
    summary: str = ""


class MultiAgentConfig(BaseModel):
    execution_mode: ExecutionMode = ExecutionMode.SEQUENTIAL
    max_concurrency: int = Field(default=3, ge=1, le=5)
    timeout_seconds: int = Field(default=45, ge=5, le=180)
    max_retries: int = Field(default=1, ge=0, le=3)
    agent_token_budget: int = Field(default=12_000, ge=1000, le=100_000)
    enable_logic_reviewer: bool = True
    enable_security_reviewer: bool = True
    enable_performance_reviewer: bool = True
    enable_test_generation: bool = True
    enable_verification: bool = True
    verification_mode: VerificationMode = VerificationMode.HARD_REJECT
    provider_override: Optional[str] = None
    model_override: Optional[str] = None
    per_agent_models: Dict[str, str] = Field(default_factory=dict)


class MultiAgentReviewRequest(BaseModel):
    repository_id: Optional[str] = None
    use_sample_repository: bool = False
    code: Optional[str] = Field(default=None, max_length=200_000)
    filename: str = Field(default="snippet.py", max_length=120)
    project_name: Optional[str] = Field(default=None, max_length=120)
    query: Optional[str] = Field(default=None, max_length=500)
    target_files: List[str] = Field(default_factory=list)
    use_llm: bool = True
    config_override: Optional[MultiAgentConfig] = None


class MultiAgentReport(BaseModel):
    review_id: str
    repository_id: Optional[str] = None
    project_name: str
    created_at: datetime
    execution_mode: str
    status: str
    duration_ms: int
    llm_used: bool
    summary: str
    config: MultiAgentConfig
    agents: List[AgentExecutionRecord] = Field(default_factory=list)
    consolidated_findings: List[ConsolidatedFinding] = Field(default_factory=list)
    rejected_findings: List[ConsolidatedFinding] = Field(default_factory=list)
    candidate_findings_count: int = 0
    confirmed_count: int = 0
    potential_risk_count: int = 0
    rejected_count: int = 0
    duplicate_count: int = 0
    disagreement_count: int = 0
    verification_coverage: float = 0.0
    generated_tests: List[GeneratedTestItem] = Field(default_factory=list)
    verification_decisions: List[VerificationDecisionRecord] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    total_actual_tokens: Optional[int] = None
    total_estimated_tokens: int = 0
    usage_is_actual: bool = False


class MultiAgentStatisticsResponse(BaseModel):
    total_reviews: int
    total_agent_runs: int
    failed_agent_runs: int
    agent_failure_rate: float
    total_candidate_findings: int
    total_verified_findings: int
    total_rejected_findings: int
    total_duplicate_findings: int
    verification_rejection_rate: float
    duplicate_finding_rate: float
    avg_review_duration_ms: float
    per_agent_avg_duration_ms: Dict[str, float] = Field(default_factory=dict)
    per_agent_failure_count: Dict[str, int] = Field(default_factory=dict)
    total_actual_tokens: Optional[int] = None
    total_estimated_tokens: int = 0
