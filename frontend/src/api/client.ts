import type {
  BenchmarkStatisticsResponse,
  CallGraphResponse,
  DashboardStatsResponse,
  DatasetInfo,
  DependencyGraphResponse,
  ErrorAnalysisResponse,
  ExperimentDetailResponse,
  ExperimentSummary,
  HealthResponse,
  LeaderboardResponse,
  MultiAgentConfig,
  MultiAgentReport,
  MultiAgentStatisticsResponse,
  RepositoryContextReport,
  RepositoryDetailResponse,
  RepositoryListResponse,
  ReviewComparisonResponse,
  ReviewHistoryResponse,
  ReviewReport,
  ReviewerConfigSpec,
  ScorecardEntry,
  SearchResponse,
  SettingsStatusResponse,
  SymbolListResponse,
} from "../types/review";

/**
 * Normalize VITE_API_BASE_URL so trailing slashes or an accidental trailing `/api`
 * never produce malformed or duplicated `/api/api/...` URLs.
 */
export function normalizeApiBase(raw?: string): string {
  const trimmed = (raw ?? "").trim().replace(/\/+$/, "");
  if (!trimmed) return "";
  return trimmed.replace(/\/api$/i, "");
}

const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL as string | undefined);

export function buildApiUrl(path: string, base: string = API_BASE): string {
  const normalizedBase = normalizeApiBase(base);
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${normalizedBase}${normalizedPath}`;
}

function describeTargetOrigin(url: string): string {
  if (/^https?:\/\//i.test(url)) {
    try {
      return new URL(url).origin;
    } catch {
      return url;
    }
  }
  return typeof window !== "undefined" ? `${window.location.origin} (relative)` : "relative origin";
}

async function fetchWithDiagnostics(url: string, path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init);
  } catch (err) {
    const origin = describeTargetOrigin(url);
    const baseMsg = err instanceof Error && err.message ? err.message : "Network error";
    throw new Error(
      `Unable to reach API at ${origin}${path} (${baseMsg}). ` +
        `Verify the backend is running, VITE_API_BASE_URL is configured correctly, and CORS_ORIGINS allows this frontend origin.`
    );
  }
}

async function readErrorDetail(res: Response, path: string): Promise<string> {
  const contentType = (res.headers.get("content-type") ?? "").toLowerCase();
  if (contentType.includes("application/json")) {
    try {
      const errBody = await res.json();
      if (errBody && typeof errBody.detail === "string") {
        return errBody.detail;
      }
      if (Array.isArray(errBody?.detail) && errBody.detail[0]?.msg) {
        return String(errBody.detail[0].msg);
      }
    } catch {
      // Fall through to generic status diagnostic
    }
  } else if (contentType.includes("text/html")) {
    return `Backend returned HTTP ${res.status} (HTML error page) for ${path}.`;
  } else if (contentType.includes("text/plain")) {
    try {
      const text = (await res.text()).trim();
      if (text) return `Request failed (${res.status}): ${text.slice(0, 180)}`;
    } catch {
      // Fall through to generic status diagnostic
    }
  }
  return `Request failed (${res.status}) for ${path}.`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = buildApiUrl(path);
  const res = await fetchWithDiagnostics(url, path, init);
  if (!res.ok) {
    throw new Error(await readErrorDetail(res, path));
  }
  if (res.status === 204) {
    return undefined as T;
  }
  const contentType = (res.headers.get("content-type") ?? "").toLowerCase();
  if (contentType.includes("text/html")) {
    const origin = describeTargetOrigin(url);
    throw new Error(
      `Expected JSON from ${path} at ${origin}, but received an HTML page instead. ` +
        `Check that VITE_API_BASE_URL points to the FastAPI backend URL.`
    );
  }
  try {
    return (await res.json()) as T;
  } catch {
    const label = contentType ? contentType.split(";")[0] : "unknown content type";
    throw new Error(`Invalid JSON response from ${path} (${label}).`);
  }
}

async function requestText(path: string, label: string): Promise<string> {
  const url = buildApiUrl(path);
  const res = await fetchWithDiagnostics(url, path);
  if (!res.ok) {
    throw new Error(`Failed to fetch ${label} (${res.status}): ${await readErrorDetail(res, path)}`);
  }
  return await res.text();
}

export const api = {
  health: () => request<HealthResponse>("/api/health"),

  settingsStatus: () => request<SettingsStatusResponse>("/api/settings/status"),

  providerDiagnostics: (provider?: string, model?: string, probe = false) => {
    const p = new URLSearchParams();
    if (provider) p.set("provider", provider);
    if (model) p.set("model", model);
    p.set("probe", String(probe));
    return request<{
      provider: string;
      model: string;
      credentials_present: boolean;
      configured: boolean;
      connectivity_checked: boolean;
      reachable: boolean | null;
      ready_for_live: boolean;
      static_only_mode: boolean;
      env_files_detected: string[];
      last_error_category: string | null;
      status: string;
      message: string;
    }>(`/api/settings/provider-diagnostics?${p.toString()}`);
  },

  dashboardStats: () => request<DashboardStatsResponse>("/api/dashboard/stats"),

  history: (limit = 50, offset = 0) =>
    request<ReviewHistoryResponse>(`/api/reviews/history?limit=${limit}&offset=${offset}`),

  getReview: (reviewId: string) => request<ReviewReport>(`/api/reviews/${encodeURIComponent(reviewId)}`),

  deleteReview: (reviewId: string) =>
    request<void>(`/api/reviews/${encodeURIComponent(reviewId)}`, { method: "DELETE" }),

  compareReviews: (leftId: string, rightId: string) =>
    request<ReviewComparisonResponse>(
      `/api/reviews/compare?left=${encodeURIComponent(leftId)}&right=${encodeURIComponent(rightId)}`
    ),

  reviewCode: (payload: {
    code: string;
    filename: string;
    project_name: string;
    use_llm: boolean;
  }) =>
    request<ReviewReport>("/api/reviews/code", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  reviewUpload: (file: File, projectName: string, useLlm: boolean) => {
    const form = new FormData();
    form.append("file", file);
    form.append("project_name", projectName);
    form.append("use_llm", String(useLlm));
    return request<ReviewReport>("/api/reviews/upload", {
      method: "POST",
      body: form,
    });
  },

  reviewRepository: (file: File, projectName: string, useLlm: boolean) => {
    const form = new FormData();
    form.append("file", file);
    form.append("project_name", projectName);
    form.append("use_llm", String(useLlm));
    return request<ReviewReport>("/api/reviews/repository", {
      method: "POST",
      body: form,
    });
  },

  reviewSample: (useLlm = true) =>
    request<ReviewReport>(`/api/reviews/sample?use_llm=${String(useLlm)}`, {
      method: "POST",
    }),

  /* ==================== Phase 2: Repository Intelligence ==================== */

  listRepositories: () => request<RepositoryListResponse>("/api/repositories"),

  getRepository: (repositoryId: string) =>
    request<RepositoryDetailResponse>(`/api/repositories/${encodeURIComponent(repositoryId)}`),

  analyzeRepositoryZip: (file: File, name = "", repositoryId = "") => {
    const form = new FormData();
    form.append("file", file);
    if (name) form.append("name", name);
    if (repositoryId) form.append("repository_id", repositoryId);
    return request<RepositoryDetailResponse>("/api/repositories/analyze", {
      method: "POST",
      body: form,
    });
  },

  analyzeSampleRepository: (repositoryId = "") =>
    request<RepositoryDetailResponse>(
      `/api/repositories/analyze-sample${repositoryId ? `?repository_id=${encodeURIComponent(repositoryId)}` : ""}`,
      { method: "POST" }
    ),

  deleteRepository: (repositoryId: string) =>
    request<void>(`/api/repositories/${encodeURIComponent(repositoryId)}`, { method: "DELETE" }),

  getRepositorySymbols: (repositoryId: string, filePath?: string, symbolType?: string) => {
    const params = new URLSearchParams();
    if (filePath) params.set("file_path", filePath);
    if (symbolType) params.set("symbol_type", symbolType);
    const qs = params.toString();
    return request<SymbolListResponse>(
      `/api/repositories/${encodeURIComponent(repositoryId)}/symbols${qs ? `?${qs}` : ""}`
    );
  },

  getRepositoryDependencies: (repositoryId: string) =>
    request<DependencyGraphResponse>(
      `/api/repositories/${encodeURIComponent(repositoryId)}/dependencies`
    ),

  getRepositoryCallGraph: (repositoryId: string, symbol?: string) => {
    const qs = symbol ? `?symbol=${encodeURIComponent(symbol)}` : "";
    return request<CallGraphResponse>(
      `/api/repositories/${encodeURIComponent(repositoryId)}/call-graph${qs}`
    );
  },

  getRepositoryFileContent: (repositoryId: string, path: string) =>
    request<{ path: string; module_name: string; language: string; line_count: number; content: string }>(
      `/api/repositories/${encodeURIComponent(repositoryId)}/files/content?path=${encodeURIComponent(path)}`
    ),

  searchRepository: (
    repositoryId: string,
    payload: { query: string; mode: string; path_prefix?: string; top_k?: number }
  ) =>
    request<SearchResponse>(`/api/repositories/${encodeURIComponent(repositoryId)}/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  reviewRepositoryIntelligent: (
    repositoryId: string,
    payload: { query?: string; target_files?: string[]; use_llm?: boolean; max_context_chars?: number }
  ) =>
    request<ReviewReport>(`/api/repositories/${encodeURIComponent(repositoryId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getRepositoryContext: (repositoryId: string, query?: string) => {
    const qs = query ? `?query=${encodeURIComponent(query)}` : "";
    return request<RepositoryContextReport>(
      `/api/repositories/${encodeURIComponent(repositoryId)}/context${qs}`
    );
  },

  /* ==================== Phase 3: Multi-Agent Review ==================== */

  getMultiAgentConfig: () => request<MultiAgentConfig>("/api/multi-agent/config"),

  updateMultiAgentConfig: (config: MultiAgentConfig) =>
    request<MultiAgentConfig>("/api/multi-agent/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(config),
    }),

  startMultiAgentReview: (payload: {
    repository_id?: string;
    use_sample_repository?: boolean;
    code?: string;
    filename?: string;
    project_name?: string;
    query?: string;
    use_llm?: boolean;
    config_override?: MultiAgentConfig;
  }) =>
    request<MultiAgentReport>("/api/multi-agent/review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getMultiAgentReview: (reviewId: string) =>
    request<MultiAgentReport>(`/api/multi-agent/review/${encodeURIComponent(reviewId)}`),

  getMultiAgentStats: () => request<MultiAgentStatisticsResponse>("/api/multi-agent/statistics"),

  /* ==================== Phase 4: Benchmarking & Research ==================== */

  benchmarkPresets: () => request<ReviewerConfigSpec[]>("/api/benchmark/presets"),

  benchmarkDatasets: () => request<DatasetInfo[]>("/api/benchmark/datasets"),

  benchmarkStats: () => request<BenchmarkStatisticsResponse>("/api/benchmark/statistics"),

  benchmarkExperiments: () => request<ExperimentSummary[]>("/api/benchmark/experiments"),

  createExperiment: (payload: {
    name: string;
    description?: string;
    research_question?: string;
    hypothesis?: string;
    dataset_id: string;
    configurations: ReviewerConfigSpec[];
    matching_config?: {
      rule_type: string;
      line_tolerance: number;
      require_category_match: boolean;
      rule_version: string;
    };
    run_count: number;
    random_seed?: number;
    notes?: string;
  }) =>
    request<ExperimentDetailResponse>("/api/benchmark/experiments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getExperiment: (experimentId: string) =>
    request<ExperimentDetailResponse>(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}`
    ),

  runExperiment: (experimentId: string) =>
    request<ExperimentDetailResponse>(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}/run`,
      { method: "POST" }
    ),

  cancelExperiment: (experimentId: string) =>
    request<{ experiment_id: string; cancel_requested: boolean }>(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}/cancel`,
      { method: "POST" }
    ),

  getExperimentErrorAnalysis: (experimentId: string) =>
    request<ErrorAnalysisResponse>(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}/error-analysis`
    ),

  getExperimentReportText: async (experimentId: string, format: "markdown" | "csv" | "json") =>
    requestText(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}/report?format=${format}`,
      `${format} report`
    ),

  benchmarkScorecards: (datasetId?: string, executionNature?: string) => {
    const p = new URLSearchParams();
    if (datasetId) p.set("dataset_id", datasetId);
    if (executionNature) p.set("execution_nature", executionNature);
    const qs = p.toString();
    return request<ScorecardEntry[]>(`/api/benchmark/scorecards${qs ? `?${qs}` : ""}`);
  },

  benchmarkLeaderboard: (params: {
    dataset_id: string;
    dataset_version: string;
    execution_nature: string;
    sort_by: string;
  }) => {
    const p = new URLSearchParams(params);
    return request<LeaderboardResponse>(`/api/benchmark/leaderboard?${p.toString()}`);
  },

  /* ==================== Phase 5: Real-World Validation & Paper ==================== */

  liveReadiness: (provider?: string, model?: string, probe = false) => {
    const p = new URLSearchParams();
    if (provider) p.set("provider", provider);
    if (model) p.set("model", model);
    p.set("probe", String(probe));
    return request<{
      provider: string;
      model: string;
      credentials_present: boolean;
      reachable: boolean | null;
      ready_for_live: boolean;
      status: string;
      message: string;
    }>(`/api/benchmark/live-readiness?${p.toString()}`);
  },

  promptRegistry: () =>
    request<{
      bundle_checksum_sha256: string;
      prompts: Array<{
        filename: string;
        agent: string;
        version: string;
        purpose: string;
        checksum_sha256: string;
        char_count: number;
        estimated_tokens: number;
      }>;
    }>("/api/benchmark/prompts"),

  cloneExperiment: (experimentId: string) =>
    request<ExperimentDetailResponse>(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}/clone`,
      { method: "POST" }
    ),

  getExperimentPaperDraft: async (experimentId: string) =>
    requestText(
      `/api/benchmark/experiments/${encodeURIComponent(experimentId)}/paper`,
      "paper draft"
    ),

  getResearchDesign: async () =>
    requestText("/api/benchmark/research-design", "research design"),

  downloadResearchPackageUrl: (experimentId: string) =>
    buildApiUrl(`/api/benchmark/experiments/${encodeURIComponent(experimentId)}/package`),

  /* ==================== Phase 6: Empirical Validation & BugsInPy ==================== */

  benchmarkEmpiricalPresets: () =>
    request<ReviewerConfigSpec[]>("/api/benchmark/presets/empirical"),

  getDatasetAcquisitionGuide: async () =>
    requestText("/api/benchmark/datasets/acquisition-guide", "acquisition guide"),

  inspectPatchGT: (payload: { patch_text: string; defect_id_prefix?: string }) =>
    request<{
      modified_files: string[];
      test_files_skipped: string[];
      ambiguous_count: number;
      excluded_from_strict_count: number;
      warnings: string[];
      candidates: Array<{
        defect_id: string;
        file_path: string;
        line_start: number;
        line_end: number;
        modified_function: string | null;
        ambiguous: boolean;
        exclude_from_strict: boolean;
        mapping_confidence: number;
        ambiguity_reason: string;
      }>;
    }>("/api/benchmark/datasets/inspect-patch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  importBugsInPy: (payload: {
    name: string;
    version: string;
    project_name: string;
    bug_id: string;
    buggy_source_root: string;
    fixed_source_root?: string;
    bug_info_text?: string;
    project_info_text?: string;
    patch_text: string;
    defect_description?: string;
    is_synthetic: boolean;
  }) =>
    request<{ dataset: DatasetInfo; report: Record<string, unknown> }>(
      "/api/benchmark/datasets/import-bugsinpy",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  getRejectedOutputs: (experimentId: string) =>
    request<
      Array<{
        id: number;
        run_id: string;
        agent_or_stage: string;
        reason: string;
        detail: string;
        raw_excerpt: string;
      }>
    >(`/api/benchmark/experiments/${encodeURIComponent(experimentId)}/rejected-outputs`),

  getAgentContributions: (experimentId: string) =>
    request<
      Array<{
        agent_name: string;
        candidate_findings: number;
        true_positives: number;
        unique_true_positives: number;
        false_positives: number;
        duplicates: number;
        verification_rejected: number;
        valid_defects_rejected: number;
      }>
    >(`/api/benchmark/experiments/${encodeURIComponent(experimentId)}/agent-contributions`),

  getPromptAblation: (datasetId?: string) => {
    const qs = datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : "";
    return request<
      Array<{
        experiment_id: string;
        experiment_name: string;
        dataset_id: string;
        preset: string;
        label: string;
        prompt_version: string;
        model: string;
        execution_nature: string;
        precision: number;
        recall: number;
        f1: number;
        avg_latency_ms: number;
        split_warning: string;
      }>
    >(`/api/benchmark/prompt-ablation${qs}`);
  },
};

export function formatDuration(ms: number): string {
  if (!Number.isFinite(ms) || ms <= 0) return "0 ms";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatRelativeDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function healthColorClass(score: number): string {
  if (score >= 80) return "text-emerald-400";
  if (score >= 55) return "text-amber-400";
  return "text-red-400";
}
