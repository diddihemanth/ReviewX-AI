"""Strict Pydantic schemas for Phase 4 benchmarking, experiments, metrics, scorecards, and reports."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ExperimentStatus(str, Enum):
    DRAFT = "draft"
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIALLY_COMPLETED = "partially_completed"


class ConfigPreset(str, Enum):
    A_STATIC = "A"              # Static Analysis Only
    B_SINGLE_LLM = "B"          # Static Analysis + Single LLM Reviewer
    C_REPO_INTEL = "C"          # Static Analysis + Repository Intelligence
    D_MULTI_AGENT = "D"         # Static + Repo Intel + Multi-Agent (no verify)
    E_MULTI_AGENT_VERIFY = "E"  # Static + Repo Intel + Multi-Agent + Verification
    F_CUSTOM = "F"              # Custom Reviewer Pipeline


class MatchingRuleType(str, Enum):
    EXACT_LINE = "exact_line"
    LINE_WINDOW = "line_window"
    FILE_AND_CATEGORY = "file_and_category"
    SOURCE_REGION_OVERLAP = "source_region_overlap"
    FUNCTION_LEVEL = "function_level"


class ExecutionNature(str, Enum):
    DETERMINISTIC = "deterministic"
    MOCK = "mock"
    LIVE = "live"


class DatasetDefectSpec(BaseModel):
    defect_id: str
    file_path: str
    line_start: int = Field(..., ge=1)
    line_end: int = Field(..., ge=1)
    severity: str
    category: str
    title: str
    description: str = ""
    expected_behavior: str = ""
    actual_behavior: str = ""
    is_cross_file: bool = False
    related_files: List[str] = Field(default_factory=list)
    ambiguous: bool = False
    mapping_confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    modified_function: Optional[str] = None
    exclude_from_strict: bool = False
    ambiguity_reason: str = ""


class DatasetInfo(BaseModel):
    dataset_id: str
    name: str
    version: str
    checksum: str
    provenance: str
    license: str = "internal-synthetic"
    is_synthetic: bool = True
    notes: str = ""
    source_root: str
    file_count: int
    single_file_defect_count: int
    cross_file_defect_count: int
    total_defect_count: int
    negative_examples_count: int = 0
    ground_truth_version: str = "1.0"
    source_url: str = ""
    buggy_revision: str = ""
    fixed_revision: str = ""
    buggy_checksum: str = ""
    fixed_checksum: str = ""
    validation_status: str = "validated"
    acquisition_timestamp: str = ""
    ambiguous_defect_count: int = 0
    fixed_code_excluded: bool = True
    created_at: Optional[datetime] = None


class DatasetImportRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    version: str = Field(default="1.0.0", min_length=1, max_length=40)
    source_root: str = Field(..., min_length=1, description="Workspace-relative path to source files")
    manifest: Dict[str, Any]
    provenance: str = Field(default="user-imported")
    license: str = Field(default="unspecified")
    is_synthetic: bool = Field(default=True)
    notes: str = Field(default="")


class DatasetValidationReport(BaseModel):
    valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    checked_files: int = 0
    checked_defects: int = 0


class ReviewerConfigSpec(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    config_id: str = Field(default="")
    preset: ConfigPreset
    label: str
    description: str = ""
    use_repository_context: bool = False
    use_multi_agent: bool = False
    use_static_analysis: bool = True
    enabled_agents: List[str] = Field(default_factory=lambda: ["logic_reviewer", "security_reviewer", "performance_reviewer"])
    enable_verification: bool = False
    verification_mode: str = "hard_reject"  # hard_reject | soft_downgrade | calibrated
    enable_test_generation: bool = False
    execution_mode: str = "sequential"  # sequential | parallel
    max_concurrency: int = Field(default=3, ge=1, le=5)
    timeout_seconds: int = Field(default=45, ge=5, le=180)
    max_retries: int = Field(default=1, ge=0, le=3)
    provider: str = "gemini"
    model: str = "gemini-2.5-flash"
    prompt_version: str = "v1.0"
    use_llm: bool = True
    use_mock_when_unconfigured: bool = False  # Never silently mix mock with live; must opt in!


class MatchingConfig(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    rule_type: MatchingRuleType = MatchingRuleType.LINE_WINDOW
    line_tolerance: int = Field(default=2, ge=0, le=10)
    require_category_match: bool = False
    exclude_code_quality_observations: bool = False
    rule_version: str = "matcher-v1.0"


class ExperimentCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="")
    research_question: str = Field(default="Which reviewer configuration achieves the best precision-recall tradeoff?")
    hypothesis: str = Field(default="Repository-aware multi-agent review with verification improves F1 over single-file baselines.")
    dataset_id: str
    configurations: List[ReviewerConfigSpec] = Field(..., min_length=1)
    matching_config: MatchingConfig = Field(default_factory=MatchingConfig)
    run_count: int = Field(default=1, ge=1, le=10)
    random_seed: Optional[int] = 42
    notes: str = Field(default="")


class PredictedFindingRecord(BaseModel):
    finding_id: str
    file_path: str
    line_start: int
    line_end: int
    category: str
    severity: str
    title: str
    description: str = ""
    evidence: str = ""
    suggested_fix: str = ""
    confidence: float = 0.7
    is_cross_file: bool = False
    detected_by: List[str] = Field(default_factory=list)
    verification_status: str = "unverified"
    rejected_by_verification: bool = False
    has_invalid_path: bool = False
    has_invalid_line: bool = False
    rule_id: Optional[str] = None
    defect_classification: str = "potential_risk"
    # Phase 16 candidate audit telemetry (optional, backward compatible)
    verification_reason: str = ""
    verified_by: Optional[str] = None
    confidence_before_verification: Optional[float] = None
    was_downgraded: bool = False
    verification_mode: str = "hard_reject"


class MatchAuditItem(BaseModel):
    prediction_id: Optional[str] = None
    ground_truth_id: Optional[str] = None
    decision: str  # true_positive | false_positive | false_negative | duplicate | ambiguous
    rule_used: str
    rule_version: str
    ambiguity_note: Optional[str] = None
    prediction_title: Optional[str] = None
    ground_truth_title: Optional[str] = None
    file_path: str = ""
    line_range: str = ""


class MetricsSummary(BaseModel):
    tp: int
    fp: int
    fn: int
    tn: Optional[int] = None
    precision: float
    recall: float
    f1: float
    accuracy: Optional[float] = None
    specificity: Optional[float] = None
    false_positive_rate: Optional[float] = None
    single_file_recall: float
    cross_file_recall: float
    security_recall: Optional[float] = None
    logic_recall: Optional[float] = None
    performance_recall: Optional[float] = None
    severity_recall: Dict[str, float] = Field(default_factory=dict)
    verification_rejection_rate: float = 0.0
    duplicate_finding_rate: float = 0.0
    hallucinated_path_rate: float = 0.0
    invalid_line_rate: float = 0.0
    unsupported_finding_rate: float = 0.0
    agent_failure_rate: float = 0.0
    avg_confidence: Optional[float] = None
    calibration_note: str = "Insufficient labeled dataset size for reliable calibration curve."
    negative_examples_note: str = "Dataset defines no negative-example population; TN, Specificity, and FPR are omitted."


class CostLatencySummary(BaseModel):
    total_duration_ms: int
    static_duration_ms: int = 0
    ai_only_duration_ms: int = 0
    per_agent_duration_ms: Dict[str, int] = Field(default_factory=dict)
    timeout_count: int = 0
    retry_count: int = 0
    failure_count: int = 0
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    token_usage_source: str = "unavailable"  # provider_reported | estimated | unavailable
    estimated_cost_usd: Optional[float] = None
    actual_cost_usd: Optional[float] = None
    pricing_version: str = "pricing-v1.0"
    cost_note: str = ""
    f1_per_second: Optional[float] = None
    cost_per_confirmed_defect: Optional[float] = None
    defects_per_dollar: Optional[float] = None


class StatisticalSummary(BaseModel):
    sample_size: int
    mean: float
    median: float
    std_dev: float
    min_val: float
    max_val: float
    ci_95_low: Optional[float] = None
    ci_95_high: Optional[float] = None
    analysis_type: str = "exploratory"
    note: str = ""


class ConfigRunAggregate(BaseModel):
    config_id: str
    preset: str
    label: str
    provider: str
    model: str
    prompt_version: str
    execution_nature: str  # deterministic | mock | live
    runs_completed: int
    runs_failed: int
    metrics: MetricsSummary
    cost_latency: CostLatencySummary
    f1_stats: StatisticalSummary
    recall_stats: StatisticalSummary
    precision_stats: StatisticalSummary
    latency_stats: StatisticalSummary
    run_consistency: float = 1.0


class ExperimentSummary(BaseModel):
    experiment_id: str
    name: str
    description: str
    research_question: str
    hypothesis: str
    dataset_id: str
    dataset_name: str
    dataset_version: str
    dataset_checksum: str
    ground_truth_version: str
    run_count: int
    random_seed: Optional[int]
    status: str
    execution_nature: str
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    configurations_count: int = 0
    runs_total: int = 0
    runs_completed: int = 0
    runs_failed: int = 0
    notes: str = ""
    failure_details: List[str] = Field(default_factory=list)


class ExperimentDetailResponse(ExperimentSummary):
    configurations: List[ReviewerConfigSpec] = Field(default_factory=list)
    matching_config: MatchingConfig
    aggregates: List[ConfigRunAggregate] = Field(default_factory=list)
    paired_comparisons: List[Dict[str, Any]] = Field(default_factory=list)


class ErrorAnalysisResponse(BaseModel):
    experiment_id: str
    missed_defects: List[Dict[str, Any]] = Field(default_factory=list)
    false_positives: List[Dict[str, Any]] = Field(default_factory=list)
    duplicate_findings: List[Dict[str, Any]] = Field(default_factory=list)
    ambiguous_matches: List[Dict[str, Any]] = Field(default_factory=list)
    hallucinated_paths: List[Dict[str, Any]] = Field(default_factory=list)
    invalid_lines: List[Dict[str, Any]] = Field(default_factory=list)
    severity_mismatches: List[Dict[str, Any]] = Field(default_factory=list)
    category_mismatches: List[Dict[str, Any]] = Field(default_factory=list)
    verification_rejections: List[Dict[str, Any]] = Field(default_factory=list)
    cross_file_misses: List[Dict[str, Any]] = Field(default_factory=list)


class ScorecardEntry(BaseModel):
    scorecard_id: str
    experiment_id: str
    config_id: str
    preset: str
    label: str
    provider: str
    model: str
    prompt_version: str
    dataset_id: str
    dataset_version: str
    execution_nature: str  # deterministic | mock | live
    run_count: int
    precision: float
    recall: float
    f1: float
    single_file_recall: float
    cross_file_recall: float
    security_recall: Optional[float] = None
    false_positive_rate: Optional[float] = None
    hallucination_rate: float
    avg_latency_ms: float
    estimated_cost_usd: Optional[float] = None
    actual_cost_usd: Optional[float] = None
    verification_rejection_rate: float
    failure_rate: float
    stability_score: float
    evaluated_at: datetime


class LeaderboardResponse(BaseModel):
    dataset_id: str
    dataset_version: str
    execution_nature: str
    sort_by: str
    fairness_note: str
    entries: List[ScorecardEntry]


class BenchmarkStatisticsResponse(BaseModel):
    total_datasets: int
    total_experiments: int
    completed_experiments: int
    total_runs: int
    total_scorecards: int
    live_scorecards: int
    mock_scorecards: int
    deterministic_scorecards: int


class PatchInspectRequest(BaseModel):
    patch_text: str = Field(..., min_length=1)
    defect_id_prefix: str = Field(default="BUG")
    buggy_sources: Dict[str, str] = Field(default_factory=dict)


class BugsInPyImportRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    version: str = Field(default="1.0.0", min_length=1, max_length=40)
    project_name: str = Field(..., min_length=1, max_length=120)
    bug_id: str = Field(default="1", min_length=1, max_length=40)
    buggy_source_root: str = Field(..., min_length=1, description="Workspace-relative path to buggy source snapshot")
    fixed_source_root: Optional[str] = Field(default=None, description="Optional workspace-relative evaluator-only fixed snapshot")
    source_url: str = Field(default="https://github.com/soarsmu/BugsInPy")
    license: str = Field(default="MIT (framework) / check upstream project license")
    bug_info_text: str = Field(default="", description="Contents of BugsInPy bug.info")
    project_info_text: str = Field(default="", description="Contents of BugsInPy project.info")
    patch_text: str = Field(..., min_length=1, description="Contents of BugsInPy bug_patch.txt (unified diff)")
    defect_description: str = Field(default="")
    defect_category: str = Field(default="Logic Error")
    severity: str = Field(default="High")
    expected_behavior: str = Field(default="")
    actual_behavior: str = Field(default="")
    is_synthetic: bool = Field(default=False, description="Set True for synthetic test fixtures; False for authentic BugsInPy bugs")
    notes: str = Field(default="")


class RejectedOutputRecord(BaseModel):
    id: int
    run_id: str
    experiment_id: str
    agent_or_stage: str
    reason: str
    detail: str
    raw_excerpt: str
    created_at: Optional[datetime] = None


class AgentContributionRow(BaseModel):
    agent_name: str
    candidate_findings: int
    true_positives: int
    unique_true_positives: int
    false_positives: int
    duplicates: int
    verification_rejected: int
    valid_defects_rejected: int


class PromptAblationRow(BaseModel):
    experiment_id: str
    experiment_name: str
    dataset_id: str
    dataset_version: str
    preset: str
    label: str
    prompt_version: str
    provider: str
    model: str
    execution_nature: str
    precision: float
    recall: float
    f1: float
    avg_latency_ms: float
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None
    split_warning: str
