export type Severity = "Critical" | "High" | "Medium" | "Low";

export type VerificationStatus = "verified" | "potential_risk";

export type NavPage =
  | "showcase"
  | "dashboard"
  | "new-review"
  | "results"
  | "repositories"
  | "multi-agent"
  | "benchmark"
  | "history"
  | "settings";

export interface Finding {
  id: string;
  title: string;
  explanation: string;
  severity: Severity;
  category: string;
  file_path: string;
  line_start: number;
  line_end: number;
  code_snippet: string;
  why_problematic: string;
  suggested_fix: string;
  confidence: number;
  verification_status: VerificationStatus;
  source: string;
  sources: string[];
  rule_id: string | null;
  is_cross_file?: boolean;
  related_files?: string[];
  related_symbols?: string[];
  evidence?: string[];
}

export interface SeverityBreakdown {
  Critical: number;
  High: number;
  Medium: number;
  Low: number;
}

export interface SourceFileEntry {
  path: string;
  content: string;
  line_count: number;
}

export interface ComplexityMetric {
  file_path: string;
  functions: number;
  classes: number;
  lines_of_code: number;
  max_function_complexity: number;
  avg_function_complexity: number;
  max_nesting_depth: number;
}

export interface ReviewSummary {
  review_id: string;
  submission_type: string;
  project_name: string;
  created_at: string;
  source_code_hash: string;
  status: string;
  duration_ms: number;
  total_findings: number;
  severity_counts: SeverityBreakdown;
  health_score: number;
  files_analyzed: number;
  lines_analyzed: number;
  llm_provider: string;
  llm_model: string;
  llm_used: boolean;
  semgrep_used: boolean;
}

export interface ReviewReport extends ReviewSummary {
  summary_text: string;
  error_message: string | null;
  findings: Finding[];
  category_counts: Record<string, number>;
  file_counts: Record<string, number>;
  complexity_metrics: ComplexityMetric[];
  source_files: SourceFileEntry[];
  warnings: string[];
  metrics: {
    pipeline_breakdown?: {
      static_raw: number;
      cross_file_static_raw?: number;
      llm_raw: number;
      merged_total: number;
      cross_file_findings?: number;
      deduplicated_count: number;
      verified_count: number;
      potential_risk_count: number;
      redactions_count?: number;
    };
    circular_dependencies_observations?: string[][];
    repository_context?: RepositoryContextReport;
  };
  repository_id?: string | null;
  repository_context?: RepositoryContextReport | null;
}

/* ==================== Repository Intelligence ==================== */

export interface SymbolInfo {
  symbol_id: string;
  symbol_type: string;
  file_path: string;
  name: string;
  parent_symbol: string | null;
  signature: string;
  start_line: number;
  end_line: number;
  decorators: string[];
  docstring: string | null;
  dependencies: string[];
  metadata: Record<string, unknown>;
}

export interface DependencyEdgeInfo {
  source_file: string;
  target_file: string | null;
  target_module: string;
  imported_names: string[];
  relationship_type: string;
  line_number: number;
  resolution_status: "resolved" | "external" | "unresolved";
}

export interface CallEdgeInfo {
  caller_symbol: string;
  callee_symbol: string;
  callee_display: string;
  source_file: string;
  target_file: string | null;
  line_number: number;
  resolution_status: "resolved" | "inferred" | "unresolved";
  is_recursive: boolean;
  arg_count: number;
  has_star_args: boolean;
}

export interface FileNodeSummary {
  path: string;
  module_name: string;
  language: string;
  line_count: number;
  size_bytes: number;
  is_entry_point: boolean;
  parse_status: string;
  parse_error: string | null;
  symbol_count: number;
  fan_in: number;
  fan_out: number;
}

export interface RepositorySummary {
  repository_id: string;
  name: string;
  source_type: string;
  status: string;
  created_at: string;
  updated_at: string;
  repo_hash: string;
  indexing_duration_ms: number;
  total_files: number;
  python_files: number;
  total_modules: number;
  total_functions: number;
  total_classes: number;
  total_symbols: number;
  total_dependencies: number;
  total_call_edges: number;
  total_chunks: number;
  parsing_failures_count: number;
  embedding_provider: string;
  embedding_model: string;
  entry_points: string[];
  circular_dependencies: string[][];
  parsing_failures: Array<{ file_path: string; error_type: string; message: string }>;
  incremental_stats: Record<string, unknown>;
}

export interface RepositoryDetailResponse extends RepositorySummary {
  files: FileNodeSummary[];
  summary: Record<string, unknown>;
}

export interface RepositoryListResponse {
  items: RepositorySummary[];
  total: number;
}

export interface SymbolListResponse {
  repository_id: string;
  items: SymbolInfo[];
  total: number;
}

export interface DependencyGraphResponse {
  repository_id: string;
  nodes: FileNodeSummary[];
  edges: DependencyEdgeInfo[];
  circular_dependencies: string[][];
  highly_connected_modules: Array<{
    file_path: string;
    fan_in: number;
    fan_out: number;
    total_connections: number;
  }>;
  isolated_modules: string[];
  dependency_chains: string[][];
  unresolved_imports: DependencyEdgeInfo[];
  external_imports: DependencyEdgeInfo[];
}

export interface CallGraphResponse {
  repository_id: string;
  edges: CallEdgeInfo[];
  total: number;
  resolved_count: number;
  inferred_count: number;
  unresolved_count: number;
  callers: CallEdgeInfo[];
  callees: CallEdgeInfo[];
}

export interface SearchResultItem {
  chunk_id: string;
  file_path: string;
  symbol_name: string;
  symbol_type: string;
  parent_symbol: string | null;
  start_line: number;
  end_line: number;
  score: number;
  semantic_score: number;
  keyword_score: number;
  symbol_score: number;
  match_reason: string;
  snippet: string;
  related_symbols: string[];
}

export interface SearchResponse {
  repository_id: string;
  query: string;
  mode: string;
  results: SearchResultItem[];
  total: number;
}

export interface ContextSelectionItem {
  file_path: string;
  symbol_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  score: number;
  reason: string;
  char_count: number;
  included: boolean;
}

export interface RepositoryContextReport {
  repository_id: string;
  query: string;
  total_context_chars: number;
  max_context_chars: number;
  estimated_tokens: number;
  selected_files: string[];
  selected_symbols: string[];
  items: ContextSelectionItem[];
  excluded_items: ContextSelectionItem[];
  truncated: boolean;
  target_function?: string | null;
  target_file?: string | null;
  included_imports?: string[];
  callers_included?: number;
  callees_included?: number;
  completeness_status?: string;
  truncation_warning?: string | null;
}

/* ==================== Multi-Agent Review ==================== */

export type AgentStatus = "pending" | "running" | "completed" | "failed" | "skipped";

export interface AgentExecutionRecord {
  agent_name: string;
  status: AgentStatus;
  provider: string;
  model: string;
  prompt_version: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  usage_is_actual: boolean;
  estimated_tokens: number;
  findings_count: number;
  error_message: string | null;
  summary: string;
}

export interface ConsolidatedFinding {
  finding_id: string;
  category: string;
  title: string;
  description: string;
  file_path: string;
  line_start: number;
  line_end: number;
  severity: "Critical" | "High" | "Medium" | "Low" | "Informational";
  confidence_before_verification: number;
  confidence_after_verification: number;
  status: string;
  evidence: string;
  reasoning: string;
  suggested_fix: string;
  related_files: string[];
  related_symbols: string[];
  is_cross_file: boolean;
  detected_by: string[];
  agent_explanations: Record<string, string>;
  verified_by: string | null;
  verification_status: string;
  verification_reason: string;
  rejected_by_verification: boolean;
  has_disagreement: boolean;
  disagreement_details: string | null;
  rule_id: string | null;
}

export interface GeneratedTestItem {
  test_id: string;
  title: string;
  target_file: string;
  target_symbol: string;
  test_type: string;
  framework: string;
  description: string;
  related_finding_hint: string;
  test_code: string;
  validation_status: string;
  syntax_error: string | null;
  executed: boolean;
}

export interface VerificationDecisionRecord {
  candidate_id: string;
  agent_name: string;
  decision: string;
  reason: string;
  severity_before: string;
  severity_after: string;
  confidence_before: number;
  confidence_after: number;
  verified_by: string;
  duplicate_of: string | null;
}

export interface MultiAgentConfig {
  execution_mode: "sequential" | "parallel";
  max_concurrency: number;
  timeout_seconds: number;
  max_retries: number;
  agent_token_budget: number;
  enable_logic_reviewer: boolean;
  enable_security_reviewer: boolean;
  enable_performance_reviewer: boolean;
  enable_test_generation: boolean;
  enable_verification: boolean;
  verification_mode?: "hard_reject" | "soft_downgrade" | "calibrated";
  provider_override?: string | null;
  model_override?: string | null;
  per_agent_models?: Record<string, string>;
}

export interface MultiAgentReport {
  review_id: string;
  repository_id: string | null;
  project_name: string;
  created_at: string;
  execution_mode: string;
  status: string;
  duration_ms: number;
  llm_used: boolean;
  summary: string;
  config: MultiAgentConfig;
  agents: AgentExecutionRecord[];
  consolidated_findings: ConsolidatedFinding[];
  rejected_findings: ConsolidatedFinding[];
  candidate_findings_count: number;
  confirmed_count: number;
  potential_risk_count: number;
  rejected_count: number;
  duplicate_count: number;
  disagreement_count: number;
  verification_coverage: number;
  generated_tests: GeneratedTestItem[];
  verification_decisions: VerificationDecisionRecord[];
  warnings: string[];
  total_actual_tokens: number | null;
  total_estimated_tokens: number;
  usage_is_actual: boolean;
}

export interface MultiAgentStatisticsResponse {
  total_reviews: number;
  total_agent_runs: number;
  failed_agent_runs: number;
  agent_failure_rate: number;
  total_candidate_findings: number;
  total_verified_findings: number;
  total_rejected_findings: number;
  total_duplicate_findings: number;
  verification_rejection_rate: number;
  duplicate_finding_rate: number;
  avg_review_duration_ms: number;
  per_agent_avg_duration_ms: Record<string, number>;
  per_agent_failure_count: Record<string, number>;
  total_actual_tokens: number | null;
  total_estimated_tokens: number;
}

/* ==================== Benchmarking & Evaluation ==================== */

export interface DatasetInfo {
  dataset_id: string;
  name: string;
  version: string;
  checksum: string;
  provenance: string;
  license: string;
  is_synthetic: boolean;
  notes: string;
  source_root: string;
  file_count: number;
  single_file_defect_count: number;
  cross_file_defect_count: number;
  total_defect_count: number;
  negative_examples_count: number;
  ground_truth_version: string;
}

export interface ReviewerConfigSpec {
  config_id: string;
  preset: string;
  label: string;
  description: string;
  use_repository_context: boolean;
  use_multi_agent: boolean;
  enabled_agents: string[];
  enable_verification: boolean;
  verification_mode?: "hard_reject" | "soft_downgrade" | "calibrated";
  enable_test_generation: boolean;
  execution_mode: string;
  max_concurrency: number;
  timeout_seconds: number;
  max_retries: number;
  provider: string;
  model: string;
  prompt_version: string;
  use_llm: boolean;
  use_mock_when_unconfigured: boolean;
}

export interface MetricsSummary {
  tp: number;
  fp: number;
  fn: number;
  tn: number | null;
  precision: number;
  recall: number;
  f1: number;
  single_file_recall: number;
  cross_file_recall: number;
  security_recall: number | null;
  logic_recall: number | null;
  performance_recall: number | null;
  severity_recall: Record<string, number>;
  verification_rejection_rate: number;
  duplicate_finding_rate: number;
  hallucinated_path_rate: number;
  invalid_line_rate: number;
  unsupported_finding_rate: number;
  agent_failure_rate: number;
  avg_confidence: number | null;
  negative_examples_note: string;
}

export interface CostLatencySummary {
  total_duration_ms: number;
  static_duration_ms: number;
  ai_only_duration_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  token_usage_source: string;
  estimated_cost_usd: number | null;
  actual_cost_usd: number | null;
  pricing_version: string;
  cost_note: string;
  f1_per_second: number | null;
}

export interface StatisticalSummary {
  sample_size: number;
  mean: number;
  median: number;
  std_dev: number;
  min_val: number;
  max_val: number;
  ci_95_low: number | null;
  ci_95_high: number | null;
  analysis_type: string;
  note: string;
}

export interface ConfigRunAggregate {
  config_id: string;
  preset: string;
  label: string;
  provider: string;
  model: string;
  prompt_version: string;
  execution_nature: string;
  runs_completed: number;
  runs_failed: number;
  metrics: MetricsSummary;
  cost_latency: CostLatencySummary;
  f1_stats: StatisticalSummary;
  recall_stats: StatisticalSummary;
  precision_stats: StatisticalSummary;
  latency_stats: StatisticalSummary;
  run_consistency: number;
}

export interface ExperimentSummary {
  experiment_id: string;
  name: string;
  description: string;
  research_question: string;
  hypothesis: string;
  dataset_id: string;
  dataset_name: string;
  dataset_version: string;
  dataset_checksum: string;
  ground_truth_version: string;
  run_count: number;
  random_seed: number | null;
  status: string;
  execution_nature: string;
  created_at: string;
  configurations_count: number;
  runs_total: number;
  runs_completed: number;
  runs_failed: number;
  notes: string;
  failure_details: string[];
}

export interface ExperimentDetailResponse extends ExperimentSummary {
  configurations: ReviewerConfigSpec[];
  matching_config: {
    rule_type: string;
    line_tolerance: number;
    require_category_match: boolean;
    rule_version: string;
  };
  aggregates: ConfigRunAggregate[];
  paired_comparisons: Array<{
    left: string;
    right: string;
    sample_size: number;
    delta_mean_f1: number;
    cohens_d: number | null;
    statistically_significant: boolean;
    note: string;
  }>;
}

export interface ErrorAnalysisResponse {
  experiment_id: string;
  missed_defects: Array<Record<string, unknown>>;
  false_positives: Array<Record<string, unknown>>;
  duplicate_findings: Array<Record<string, unknown>>;
  ambiguous_matches: Array<Record<string, unknown>>;
  hallucinated_paths: Array<Record<string, unknown>>;
  invalid_lines: Array<Record<string, unknown>>;
  severity_mismatches: Array<Record<string, unknown>>;
  category_mismatches: Array<Record<string, unknown>>;
  verification_rejections: Array<Record<string, unknown>>;
  cross_file_misses: Array<Record<string, unknown>>;
}

export interface ScorecardEntry {
  scorecard_id: string;
  experiment_id: string;
  config_id: string;
  preset: string;
  label: string;
  provider: string;
  model: string;
  prompt_version: string;
  dataset_id: string;
  dataset_version: string;
  execution_nature: string;
  run_count: number;
  precision: number;
  recall: number;
  f1: number;
  single_file_recall: number;
  cross_file_recall: number;
  security_recall: number | null;
  hallucination_rate: number;
  avg_latency_ms: number;
  estimated_cost_usd: number | null;
  actual_cost_usd: number | null;
  verification_rejection_rate: number;
  failure_rate: number;
  stability_score: number;
  evaluated_at: string;
}

export interface LeaderboardResponse {
  dataset_id: string;
  dataset_version: string;
  execution_nature: string;
  sort_by: string;
  fairness_note: string;
  entries: ScorecardEntry[];
}

export interface BenchmarkStatisticsResponse {
  total_datasets: number;
  total_experiments: number;
  completed_experiments: number;
  total_runs: number;
  total_scorecards: number;
  live_scorecards: number;
  mock_scorecards: number;
  deterministic_scorecards: number;
}

export interface ReviewHistoryResponse {
  items: ReviewSummary[];
  total: number;
}

export interface ReviewComparisonResponse {
  left: ReviewSummary;
  right: ReviewSummary;
  delta_total_findings: number;
  delta_critical: number;
  delta_high: number;
  delta_medium: number;
  delta_low: number;
  delta_health_score: number;
  delta_duration_ms: number;
}

export interface DashboardStatsResponse {
  total_reviews: number;
  total_issues_detected: number;
  critical_issues: number;
  high_issues: number;
  medium_issues: number;
  low_issues: number;
  average_duration_ms: number;
  average_health_score: number;
  recent_reviews: ReviewSummary[];
  category_breakdown: Record<string, number>;
  submission_type_breakdown: Record<string, number>;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  database: string;
  llm_provider: string;
  llm_configured: boolean;
  public_live_llm_enabled?: boolean;
  semgrep_available: boolean;
  version: string;
}

export interface ProviderStatus {
  id: string;
  name: string;
  configured: boolean;
  active: boolean;
  env_var: string;
  status: string;
}

export interface SettingsStatusResponse {
  app_name: string;
  llm_provider: string;
  llm_model: string;
  llm_temperature: number;
  llm_timeout_seconds: number;
  providers: ProviderStatus[];
  max_upload_size_mb: number;
  max_zip_files: number;
  max_zip_uncompressed_mb: number;
  enable_semgrep: boolean;
  semgrep_available: boolean;
  database_dialect: string;
  sample_project_available: boolean;
  sample_file_count: number;
}

export interface ToastMessage {
  id: string;
  type: "success" | "error" | "info";
  title: string;
  description?: string;
}
