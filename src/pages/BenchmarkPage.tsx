import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  BarChart3,
  Download,
  FileText,
  FlaskConical,
  Loader2,
  Play,
  RefreshCw,
} from "lucide-react";
import { api, formatDuration } from "../api/client";
import type {
  BenchmarkStatisticsResponse,
  ConfigRunAggregate,
  DatasetInfo,
  ErrorAnalysisResponse,
  ExperimentDetailResponse,
  ExperimentSummary,
  LeaderboardResponse,
  ReviewerConfigSpec,
} from "../types/review";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";

type BenchTab =
  | "experiments"
  | "datasets"
  | "results"
  | "errors"
  | "leaderboard"
  | "report"
  | "design";

interface BenchmarkPageProps {
  onNotify: (type: "success" | "error" | "info", title: string, description?: string) => void;
}

function NatureBadge({ nature }: { nature: string }) {
  const cls =
    nature === "live"
      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
      : nature === "mock"
        ? "border-amber-500/35 bg-amber-500/10 text-amber-300"
        : "border-blue-500/35 bg-blue-500/10 text-blue-300";
  return (
    <span className={`rounded border px-2 py-0.5 font-mono text-[10px] uppercase ${cls}`}>
      {nature}
    </span>
  );
}

function ComparisonBars({
  title,
  items,
  unit = "",
}: {
  title: string;
  items: Array<{ label: string; value: number; color: string; sub?: string }>;
  unit?: string;
}) {
  const max = Math.max(0.01, ...items.map((i) => i.value));
  return (
    <div className="panel p-4">
      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">{title}</h4>
      <div className="mt-3 space-y-2.5">
        {items.map((item) => {
          const pct = Math.max(item.value > 0 ? 4 : 0, Math.round((item.value / max) * 100));
          return (
            <div key={item.label} className="text-xs">
              <div className="mb-1 flex items-center justify-between gap-2">
                <span className="truncate text-slate-300">{item.label}</span>
                <span className="shrink-0 font-mono text-slate-200">
                  {unit === "%" ? `${(item.value * 100).toFixed(1)}%` : `${item.value}${unit}`}
                  {item.sub ? <span className="ml-1 text-slate-500">{item.sub}</span> : null}
                </span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-canvas">
                <div className={`h-full rounded-full ${item.color}`} style={{ width: `${pct}%` }} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function PrecisionRecallPlot({ aggregates }: { aggregates: ConfigRunAggregate[] }) {
  const colors = ["#38bdf8", "#a78bfa", "#22c55e", "#eab308", "#f97316", "#ec4899"];
  return (
    <div className="panel p-4">
      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
        Precision vs Recall Tradeoff
      </h4>
      <svg viewBox="0 0 360 220" className="mt-2 h-52 w-full rounded bg-canvas">
        {[0, 0.25, 0.5, 0.75, 1].map((tick) => (
          <g key={tick}>
            <line x1={40} y1={190 - tick * 160} x2={340} y2={190 - tick * 160} stroke="#1e293b" strokeWidth={1} />
            <text x={34} y={194 - tick * 160} textAnchor="end" fontSize={9} fill="#64748b">
              {tick.toFixed(2)}
            </text>
            <line x1={40 + tick * 300} y1={30} x2={40 + tick * 300} y2={190} stroke="#1e293b" strokeWidth={1} />
            <text x={40 + tick * 300} y={204} textAnchor="middle" fontSize={9} fill="#64748b">
              {tick.toFixed(2)}
            </text>
          </g>
        ))}
        <text x={190} y={217} textAnchor="middle" fontSize={10} fill="#94a3b8">
          Recall
        </text>
        <text x={12} y={110} textAnchor="middle" fontSize={10} fill="#94a3b8" transform="rotate(-90 12 110)">
          Precision
        </text>
        {aggregates.map((a, idx) => {
          const cx = 40 + a.metrics.recall * 300;
          const cy = 190 - a.metrics.precision * 160;
          const color = colors[idx % colors.length];
          return (
            <g key={a.config_id}>
              <circle cx={cx} cy={cy} r={6} fill={color} opacity={0.9} />
              <text x={cx + 8} y={cy - 6} fontSize={9} fill="#e2e8f0">
                {a.preset}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function BenchmarkPage({ onNotify }: BenchmarkPageProps) {
  const [tab, setTab] = useState<BenchTab>("experiments");
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [presets, setPresets] = useState<ReviewerConfigSpec[]>([]);
  const [empiricalPresets, setEmpiricalPresets] = useState<ReviewerConfigSpec[]>([]);
  const [presetMode, setPresetMode] = useState<"standard" | "empirical">("standard");
  const [experiments, setExperiments] = useState<ExperimentSummary[]>([]);
  const [stats, setStats] = useState<BenchmarkStatisticsResponse | null>(null);
  const [activeExp, setActiveExp] = useState<ExperimentDetailResponse | null>(null);
  const [errorAnalysis, setErrorAnalysis] = useState<ErrorAnalysisResponse | null>(null);
  const [rejectedOutputs, setRejectedOutputs] = useState<
    Array<{ id: number; run_id: string; agent_or_stage: string; reason: string; detail: string; raw_excerpt: string }>
  >([]);
  const [agentContributions, setAgentContributions] = useState<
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
  >([]);
  const [promptAblation, setPromptAblation] = useState<
    Array<{
      experiment_id: string;
      experiment_name: string;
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
  >([]);
  const [acqGuideMd, setAcqGuideMd] = useState<string>("");
  const [patchText, setPatchText] = useState<string>("");
  const [patchPreview, setPatchPreview] = useState<{
    ambiguous_count: number;
    excluded_from_strict_count: number;
    test_files_skipped: string[];
    warnings: string[];
    candidates: Array<{
      defect_id: string;
      file_path: string;
      line_start: number;
      line_end: number;
      modified_function: string | null;
      ambiguous: boolean;
      mapping_confidence: number;
      ambiguity_reason: string;
    }>;
  } | null>(null);
  const [reportMd, setReportMd] = useState<string>("");
  const [paperMd, setPaperMd] = useState<string>("");
  const [designMd, setDesignMd] = useState<string>("");
  const [liveStatus, setLiveStatus] = useState<{
    provider: string;
    model: string;
    ready_for_live: boolean;
    status: string;
    message: string;
  } | null>(null);
  const [promptItems, setPromptItems] = useState<
    Array<{ filename: string; agent: string; version: string; checksum_sha256: string; estimated_tokens: number }>
  >([]);
  const [leaderboard, setLeaderboard] = useState<LeaderboardResponse | null>(null);

  // Builder state
  const [expName, setExpName] = useState("Phase 4 Ablation: A–E Comparison");
  const [researchQ, setResearchQ] = useState(
    "Does repository-aware multi-agent review with verification improve F1 and cross-file recall over single-file baselines?"
  );
  const [selectedDatasetId, setSelectedDatasetId] = useState("ds-sample-v1");
  const [enabledPresets, setEnabledPresets] = useState<string[]>(["A", "B", "C", "D", "E"]);
  const [runCount, setRunCount] = useState(1);
  const [optInMock, setOptInMock] = useState(true);
  const [matchingRule, setMatchingRule] = useState("line_window");
  const [lineTol, setLineTol] = useState(2);
  const [running, setRunning] = useState(false);

  // Leaderboard filters
  const [lbNature, setLbNature] = useState<"live" | "mock" | "deterministic">("live");
  const [lbSort, setLbSort] = useState("f1");
  const [expFilter, setExpFilter] = useState<"all" | "live" | "mock" | "deterministic">("all");

  const loadAll = async (openExpId?: string) => {
    try {
      const [ds, ps, eps, exps, st, lr, pr, rd, guide, ab] = await Promise.all([
        api.benchmarkDatasets(),
        api.benchmarkPresets(),
        api.benchmarkEmpiricalPresets().catch(() => []),
        api.benchmarkExperiments(),
        api.benchmarkStats(),
        api.liveReadiness(),
        api.promptRegistry(),
        api.getResearchDesign().catch(() => ""),
        api.getDatasetAcquisitionGuide().catch(() => ""),
        api.getPromptAblation().catch(() => []),
      ]);
      setDatasets(ds);
      setPresets(ps);
      setEmpiricalPresets(eps);
      setExperiments(exps);
      setStats(st);
      setLiveStatus(lr);
      if (lr?.ready_for_live) setOptInMock(false);
      setPromptItems(pr.prompts);
      setDesignMd(rd);
      setAcqGuideMd(guide);
      setPromptAblation(ab);
      if (ds[0] && !selectedDatasetId) setSelectedDatasetId(ds[0].dataset_id);
      const target = openExpId ?? exps[0]?.experiment_id;
      if (target) {
        await openExperiment(target);
      }
    } catch (err) {
      onNotify("error", "Benchmark load failed", err instanceof Error ? err.message : undefined);
    }
  };

  const openExperiment = async (expId: string) => {
    try {
      const [detail, ea, rej, contrib] = await Promise.all([
        api.getExperiment(expId),
        api.getExperimentErrorAnalysis(expId),
        api.getRejectedOutputs(expId).catch(() => []),
        api.getAgentContributions(expId).catch(() => []),
      ]);
      setActiveExp(detail);
      setErrorAnalysis(ea);
      setRejectedOutputs(rej);
      setAgentContributions(contrib);
      const [md, paper] = await Promise.all([
        api.getExperimentReportText(expId, "markdown"),
        api.getExperimentPaperDraft(expId),
      ]);
      setReportMd(md);
      setPaperMd(paper);
    } catch (err) {
      onNotify("error", "Failed to open experiment", err instanceof Error ? err.message : undefined);
    }
  };

  const loadLeaderboard = async (nature = lbNature, sortBy = lbSort) => {
    const ds = datasets.find((d) => d.dataset_id === selectedDatasetId) ?? datasets[0];
    if (!ds) return;
    try {
      const res = await api.benchmarkLeaderboard({
        dataset_id: ds.dataset_id,
        dataset_version: ds.version,
        execution_nature: nature,
        sort_by: sortBy,
      });
      setLeaderboard(res);
    } catch {
      // Non-fatal
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  useEffect(() => {
    if (datasets.length > 0 && tab === "leaderboard") {
      void loadLeaderboard();
    }
  }, [datasets, tab, lbNature, lbSort, selectedDatasetId]);

  const activePresetList = presetMode === "empirical" && empiricalPresets.length > 0 ? empiricalPresets : presets;

  const handleCreateAndRun = async () => {
    const chosen = activePresetList
      .filter((p) => enabledPresets.includes(p.preset))
      .map((p) => ({ ...p, use_mock_when_unconfigured: p.use_llm ? optInMock : false }));
    if (chosen.length === 0) {
      onNotify("error", "Select at least one configuration");
      return;
    }

    setRunning(true);
    try {
      const created = await api.createExperiment({
        name: expName.trim() || "Benchmark Experiment",
        research_question: researchQ.trim(),
        dataset_id: selectedDatasetId,
        configurations: chosen,
        matching_config: {
          rule_type: matchingRule,
          line_tolerance: lineTol,
          require_category_match: false,
          rule_version: "matcher-v1.0",
        },
        run_count: runCount,
        random_seed: 42,
      });
      const finished = await api.runExperiment(created.experiment_id);
      await loadAll(finished.experiment_id);
      setTab("results");
      onNotify(
        "success",
        "Experiment completed",
        `${finished.name}: ${finished.runs_completed}/${finished.runs_total} run(s) (${finished.execution_nature})`
      );
    } catch (err) {
      onNotify("error", "Experiment failed", err instanceof Error ? err.message : undefined);
    } finally {
      setRunning(false);
    }
  };

  const handleDownload = async (fmt: "markdown" | "csv" | "json") => {
    if (!activeExp) return;
    try {
      const content = await api.getExperimentReportText(activeExp.experiment_id, fmt);
      const ext = fmt === "markdown" ? "md" : fmt;
      const mime = fmt === "json" ? "application/json" : fmt === "csv" ? "text/csv" : "text/markdown";
      const blob = new Blob([content], { type: mime });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${activeExp.experiment_id}.${ext}`;
      a.click();
      URL.revokeObjectURL(url);
      onNotify("success", `Exported ${ext.toUpperCase()} report`);
    } catch (err) {
      onNotify("error", "Export failed", err instanceof Error ? err.message : undefined);
    }
  };

  const togglePreset = (code: string) => {
    setEnabledPresets((prev) =>
      prev.includes(code) ? prev.filter((x) => x !== code) : [...prev, code].sort()
    );
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Registered Datasets"
          value={stats?.total_datasets ?? 0}
          hint="Ground truth strictly isolated"
          icon={FlaskConical}
          tone="accent"
        />
        <StatCard
          label="Experiments"
          value={stats?.total_experiments ?? 0}
          hint={`${stats?.completed_experiments ?? 0} completed`}
          icon={BarChart3}
        />
        <StatCard
          label="Total Benchmark Runs"
          value={stats?.total_runs ?? 0}
          icon={RefreshCw}
        />
        <StatCard
          label="Scorecards"
          value={stats?.total_scorecards ?? 0}
          hint={`${stats?.live_scorecards ?? 0} live · ${stats?.mock_scorecards ?? 0} mock · ${stats?.deterministic_scorecards ?? 0} det.`}
          icon={Award}
          tone="success"
        />
      </div>

      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        {[
          { id: "experiments" as const, label: "Experiments & Builder" },
          { id: "datasets" as const, label: "Datasets & Prompts" },
          { id: "results" as const, label: "Results & Charts" },
          { id: "errors" as const, label: "Error Analysis" },
          { id: "leaderboard" as const, label: "Scorecards & Leaderboard" },
          { id: "report" as const, label: "Paper & Report" },
          { id: "design" as const, label: "Research Design" },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors ${
              tab === t.id
                ? "bg-accent-muted text-blue-300 ring-1 ring-accent/35"
                : "text-slate-400 hover:bg-elevated hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab 1: Experiments & Builder */}
      {tab === "experiments" && (
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="panel space-y-4 p-5 lg:col-span-3">
            <h3 className="text-sm font-semibold text-slate-100">Experiment Builder</h3>

            {liveStatus && (
              <div
                className={`rounded border px-3 py-2 text-xs ${
                  liveStatus.ready_for_live
                    ? "border-emerald-500/35 bg-emerald-500/5 text-emerald-200"
                    : "border-amber-500/35 bg-amber-500/5 text-amber-200"
                }`}
              >
                <span className="font-semibold">
                  Live Provider Readiness ({liveStatus.provider}/{liveStatus.model}):{" "}
                  {liveStatus.status}
                </span>
                <p className="mt-0.5 text-[11px] opacity-90">{liveStatus.message}</p>
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Experiment Name</label>
                <input
                  type="text"
                  value={expName}
                  onChange={(e) => setExpName(e.target.value)}
                  className="input-dark text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Dataset</label>
                <select
                  value={selectedDatasetId}
                  onChange={(e) => setSelectedDatasetId(e.target.value)}
                  className="input-dark text-xs"
                >
                  {datasets.map((d) => (
                    <option key={d.dataset_id} value={d.dataset_id}>
                      {d.name} ({d.total_defect_count} defects)
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-400">Research Question</label>
              <input
                type="text"
                value={researchQ}
                onChange={(e) => setResearchQ(e.target.value)}
                className="input-dark text-xs"
              />
            </div>

            <div>
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="text-xs font-medium text-slate-400">Reviewer Configurations</p>
                <div className="flex gap-1 text-[11px]">
                  <button
                    type="button"
                    onClick={() => {
                      setPresetMode("standard");
                      setEnabledPresets(["A", "B", "C", "D", "E"]);
                    }}
                    className={`rounded px-2 py-0.5 ${presetMode === "standard" ? "bg-accent-muted text-blue-300" : "text-slate-500 hover:text-slate-300"}`}
                  >
                    A–E Standard
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setPresetMode("empirical");
                      setEnabledPresets(["A", "B", "C", "D", "E", "F"]);
                    }}
                    className={`rounded px-2 py-0.5 ${presetMode === "empirical" ? "bg-accent-muted text-blue-300" : "text-slate-500 hover:text-slate-300"}`}
                  >
                    A–F Empirical (incl. LLM-Only)
                  </button>
                </div>
              </div>
              <div className="grid gap-2 sm:grid-cols-2">
                {activePresetList.map((p) => {
                  const checked = enabledPresets.includes(p.preset);
                  return (
                    <label
                      key={p.preset}
                      className={`flex cursor-pointer items-start gap-2.5 rounded border p-2.5 text-xs ${
                        checked ? "border-accent/40 bg-accent-muted/40" : "border-border bg-canvas/60"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => togglePreset(p.preset)}
                        className="mt-0.5 h-3.5 w-3.5 accent-accent"
                      />
                      <div>
                        <p className="font-medium text-slate-100">
                          {p.preset}: {p.label}
                        </p>
                        <p className="text-[11px] text-slate-400">{p.description}</p>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Matching Rule</label>
                <select
                  value={matchingRule}
                  onChange={(e) => setMatchingRule(e.target.value)}
                  className="input-dark text-xs"
                >
                  <option value="line_window">Line Window</option>
                  <option value="exact_line">Exact Line</option>
                  <option value="file_and_category">File & Category</option>
                  <option value="source_region_overlap">Region Overlap</option>
                  <option value="function_level">Function Level (Real-World Patches)</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Line Tolerance (±)</label>
                <input
                  type="number"
                  min={0}
                  max={10}
                  value={lineTol}
                  onChange={(e) => setLineTol(Math.max(0, Math.min(10, Number(e.target.value) || 0)))}
                  className="input-dark font-mono text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Repeated Runs</label>
                <input
                  type="number"
                  min={1}
                  max={5}
                  value={runCount}
                  onChange={(e) => setRunCount(Math.max(1, Math.min(5, Number(e.target.value) || 1)))}
                  className="input-dark font-mono text-xs"
                />
              </div>
            </div>

            <label className="flex cursor-pointer items-start gap-2 rounded border border-amber-500/25 bg-amber-500/5 p-3 text-xs text-amber-200">
              <input
                type="checkbox"
                checked={optInMock}
                onChange={(e) => setOptInMock(e.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 accent-amber-400"
              />
              <span>
                Opt in to <strong>mock LLM fallback</strong> when no provider API key is configured.
                Mock runs are labeled <code className="font-mono">mock</code> and strictly excluded
                from the live-model leaderboard.
              </span>
            </label>

            <button
              type="button"
              onClick={() => void handleCreateAndRun()}
              disabled={running}
              className="btn-primary w-full text-xs"
            >
              {running ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Running Experiment...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  Create & Execute Experiment
                </>
              )}
            </button>
          </div>

          <div className="panel overflow-hidden lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <span>Recorded Experiments ({experiments.filter((e) => expFilter === "all" || e.execution_nature === expFilter).length})</span>
              <div className="flex gap-1 font-mono text-[10px] font-normal normal-case">
                {(["all", "live", "deterministic", "mock"] as const).map((f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => setExpFilter(f)}
                    className={`rounded px-1.5 py-0.5 ${
                      expFilter === f ? "bg-accent-muted text-blue-300" : "text-slate-500 hover:text-slate-300"
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>
            </div>
            <div className="max-h-[540px] divide-y divide-border overflow-y-auto">
              {experiments.filter((e) => expFilter === "all" || e.execution_nature === expFilter).length === 0 ? (
                <p className="p-6 text-center text-xs text-slate-500">
                  No {expFilter === "all" ? "" : `${expFilter} `}experiments recorded yet.
                </p>
              ) : (
                experiments
                  .filter((e) => expFilter === "all" || e.execution_nature === expFilter)
                  .map((exp) => (
                  <button
                    key={exp.experiment_id}
                    type="button"
                    onClick={() => {
                      void openExperiment(exp.experiment_id);
                      setTab("results");
                    }}
                    className={`w-full px-4 py-3 text-left text-xs transition-colors hover:bg-elevated ${
                      activeExp?.experiment_id === exp.experiment_id ? "bg-accent-muted/40" : ""
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-slate-100">{exp.name}</span>
                      <NatureBadge nature={exp.execution_nature} />
                    </div>
                    <p className="mt-1 font-mono text-[10px] text-slate-500">
                      {exp.experiment_id} · {exp.status} · {exp.runs_completed}/{exp.runs_total} runs
                    </p>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* Tab: Datasets & Prompts (Phase 5) */}
      {tab === "datasets" && (
        <div className="space-y-5">
          <div className="panel overflow-hidden">
            <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Registered Datasets & Provenance ({datasets.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-canvas/50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Dataset</th>
                    <th className="px-3 py-2.5 font-medium">Type</th>
                    <th className="px-3 py-2.5 font-medium">Version</th>
                    <th className="px-3 py-2.5 font-medium">Defects (S / CF)</th>
                    <th className="px-3 py-2.5 font-medium">License / Provenance</th>
                    <th className="px-4 py-2.5 font-medium">Checksum</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {datasets.map((d) => (
                    <tr key={d.dataset_id} className="hover:bg-elevated/60">
                      <td className="px-4 py-2.5 font-medium text-slate-100">
                        {d.name}
                        <div className="font-mono text-[10px] text-slate-500">{d.source_root}</div>
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`rounded border px-2 py-0.5 text-[10px] uppercase ${
                            d.is_synthetic
                              ? "border-amber-500/35 bg-amber-500/10 text-amber-300"
                              : "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                          }`}
                        >
                          {d.is_synthetic ? "synthetic" : "real-world"}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-slate-300">v{d.version}</td>
                      <td className="px-3 py-2.5 font-mono text-slate-200">
                        {d.total_defect_count} ({d.single_file_defect_count} / {d.cross_file_defect_count})
                      </td>
                      <td className="px-3 py-2.5 text-slate-400">
                        {d.license} · {d.provenance}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-400">
                        {d.checksum.slice(0, 14)}…
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="panel overflow-hidden">
            <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Versioned Prompt Registry ({promptItems.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-canvas/50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Agent</th>
                    <th className="px-3 py-2.5 font-medium">Version</th>
                    <th className="px-3 py-2.5 font-medium">File</th>
                    <th className="px-3 py-2.5 font-medium">Est. Tokens</th>
                    <th className="px-4 py-2.5 font-medium">SHA-256</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono">
                  {promptItems.map((p) => (
                    <tr key={p.filename} className="hover:bg-elevated/60">
                      <td className="px-4 py-2 text-slate-200">{p.agent}</td>
                      <td className="px-3 py-2 text-blue-300">{p.version}</td>
                      <td className="px-3 py-2 text-slate-400">{p.filename}</td>
                      <td className="px-3 py-2 text-slate-300">{p.estimated_tokens}</td>
                      <td className="px-4 py-2 text-[11px] text-slate-500">{p.checksum_sha256.slice(0, 16)}…</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="panel space-y-3 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Real Dataset Acquisition (BugsInPy) — Patch GT Previewer
              </h4>
              <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[10px] text-slate-400">
                No code execution · Fixed code excluded from reviewers
              </span>
            </div>
            <textarea
              value={patchText}
              onChange={(e) => setPatchText(e.target.value)}
              rows={5}
              placeholder="Paste a unified diff (e.g., BugsInPy bug_patch.txt) to preview extracted ground-truth candidate lines and ambiguity flags..."
              className="input-dark font-mono text-[11px]"
            />
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={async () => {
                  if (!patchText.trim()) return;
                  try {
                    const res = await api.inspectPatchGT({ patch_text: patchText, defect_id_prefix: "BIP-PREVIEW" });
                    setPatchPreview(res);
                    onNotify("success", "Patch inspected", `${res.candidates.length} candidate(s), ${res.ambiguous_count} ambiguous`);
                  } catch (err) {
                    onNotify("error", "Patch inspection failed", err instanceof Error ? err.message : undefined);
                  }
                }}
                className="btn-secondary py-1.5 text-xs"
              >
                Inspect Patch GT
              </button>
              {patchPreview && (
                <span className="font-mono text-[11px] text-slate-400">
                  {patchPreview.candidates.length} candidate(s) · {patchPreview.ambiguous_count} ambiguous ·{" "}
                  {patchPreview.excluded_from_strict_count} excluded from strict · {patchPreview.test_files_skipped.length} test file(s) skipped
                </span>
              )}
            </div>
            {patchPreview && patchPreview.candidates.length > 0 && (
              <div className="space-y-1.5 text-xs">
                {patchPreview.candidates.map((c) => (
                  <div key={c.defect_id} className="rounded border border-border bg-canvas px-3 py-2 font-mono text-[11px]">
                    <span className="text-slate-100">{c.defect_id}</span> · {c.file_path}:L{c.line_start}-{c.line_end}
                    {c.modified_function ? <span className="text-blue-300"> ({c.modified_function})</span> : null}
                    <span className="ml-2 text-slate-400">conf={c.mapping_confidence}</span>
                    {c.ambiguous && (
                      <span className="ml-2 rounded border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                        ambiguous: {c.ambiguity_reason}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            )}
            {acqGuideMd && (
              <details className="rounded border border-border bg-canvas/60 p-3 text-xs">
                <summary className="cursor-pointer font-medium text-slate-300">
                  View Manual BugsInPy Acquisition & Licensing Guide
                </summary>
                <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-slate-400">
                  {acqGuideMd}
                </pre>
              </details>
            )}
          </div>

          <div className="panel overflow-hidden">
            <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Prompt Ablation Comparison ({promptAblation.length})
            </div>
            {promptAblation.length === 0 ? (
              <p className="p-4 text-xs text-slate-500">No completed experiment scorecards yet for prompt ablation.</p>
            ) : (
              <div className="space-y-2 p-4">
                <p className="rounded border border-amber-500/25 bg-amber-500/5 px-3 py-1.5 text-[11px] text-amber-200">
                  {promptAblation[0].split_warning}
                </p>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-border bg-canvas/50 text-slate-500">
                      <tr>
                        <th className="px-3 py-2 font-medium">Prompt</th>
                        <th className="px-3 py-2 font-medium">Config</th>
                        <th className="px-3 py-2 font-medium">Nature</th>
                        <th className="px-3 py-2 font-medium">F1</th>
                        <th className="px-3 py-2 font-medium">Precision</th>
                        <th className="px-3 py-2 font-medium">Recall</th>
                        <th className="px-3 py-2 font-medium">Latency</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border font-mono">
                      {promptAblation.slice(0, 12).map((r, idx) => (
                        <tr key={`${r.experiment_id}-${r.preset}-${idx}`} className="hover:bg-elevated/60">
                          <td className="px-3 py-2 text-blue-300">{r.prompt_version}</td>
                          <td className="px-3 py-2 font-sans text-slate-200">{r.preset}: {r.label}</td>
                          <td className="px-3 py-2"><NatureBadge nature={r.execution_nature} /></td>
                          <td className="px-3 py-2 text-emerald-300">{r.f1.toFixed(4)}</td>
                          <td className="px-3 py-2 text-slate-300">{r.precision.toFixed(4)}</td>
                          <td className="px-3 py-2 text-slate-300">{r.recall.toFixed(4)}</td>
                          <td className="px-3 py-2 text-slate-400">{formatDuration(r.avg_latency_ms)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 2: Results & Charts */}
      {tab === "results" &&
        (activeExp ? (
          <div className="space-y-5">
            <div className="panel flex flex-wrap items-center justify-between gap-3 p-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold text-slate-100">{activeExp.name}</h3>
                  <NatureBadge nature={activeExp.execution_nature} />
                  <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[10px] text-slate-400">
                    {activeExp.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {activeExp.dataset_name} v{activeExp.dataset_version} · checksum{" "}
                  <code className="font-mono">{activeExp.dataset_checksum.slice(0, 12)}</code> ·
                  matcher `{activeExp.matching_config.rule_type}` (±{activeExp.matching_config.line_tolerance})
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      const cloned = await api.cloneExperiment(activeExp.experiment_id);
                      await loadAll(cloned.experiment_id);
                      onNotify("success", "Experiment cloned", cloned.experiment_id);
                    } catch (err) {
                      onNotify("error", "Clone failed", err instanceof Error ? err.message : undefined);
                    }
                  }}
                  className="btn-secondary py-1.5 text-xs"
                >
                  Clone
                </button>
                <a
                  href={api.downloadResearchPackageUrl(activeExp.experiment_id)}
                  className="btn-primary py-1.5 text-xs"
                  download
                >
                  <Download className="h-3.5 w-3.5" /> Research Package (.zip)
                </a>
                <button type="button" onClick={() => void handleDownload("markdown")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> Markdown
                </button>
                <button type="button" onClick={() => void handleDownload("csv")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> CSV
                </button>
                <button type="button" onClick={() => void handleDownload("json")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> JSON
                </button>
              </div>
            </div>

            {activeExp.execution_nature === "mock" && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-amber-200">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  This experiment includes <strong>mock LLM provider runs</strong> because no live
                  API key was configured. Mock results validate pipeline behavior only and are
                  strictly excluded from the live-model leaderboard.
                </span>
              </div>
            )}

            <div className="panel overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-canvas/50 text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Configuration</th>
                      <th className="px-3 py-2.5 font-medium">Nature</th>
                      <th className="px-3 py-2.5 font-medium">TP / FP / FN</th>
                      <th className="px-3 py-2.5 font-medium">Precision</th>
                      <th className="px-3 py-2.5 font-medium">Recall</th>
                      <th className="px-3 py-2.5 font-medium">F1</th>
                      <th className="px-3 py-2.5 font-medium">Cross-File</th>
                      <th className="px-3 py-2.5 font-medium">Latency</th>
                      <th className="px-3 py-2.5 font-medium">Tokens (in/out)</th>
                      <th className="px-3 py-2.5 font-medium">Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border font-mono">
                    {activeExp.aggregates.map((a) => (
                      <tr key={a.config_id} className="hover:bg-elevated/60">
                        <td className="px-4 py-2.5 font-sans font-medium text-slate-100">
                          {a.preset}: {a.label}
                          <div className="font-mono text-[10px] font-normal text-slate-500">
                            {a.model} · {a.runs_completed} run(s)
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <NatureBadge nature={a.execution_nature} />
                        </td>
                        <td className="px-3 py-2.5 text-slate-200">
                          {a.metrics.tp} / {a.metrics.fp} / {a.metrics.fn}
                        </td>
                        <td className="px-3 py-2.5 text-slate-200">{a.metrics.precision.toFixed(4)}</td>
                        <td className="px-3 py-2.5 text-slate-200">{a.metrics.recall.toFixed(4)}</td>
                        <td className="px-3 py-2.5 font-semibold text-emerald-300">
                          {a.metrics.f1.toFixed(4)}
                        </td>
                        <td className="px-3 py-2.5 text-violet-300">
                          {(a.metrics.cross_file_recall * 100).toFixed(0)}%
                        </td>
                        <td className="px-3 py-2.5 text-slate-400">
                          {formatDuration(a.cost_latency.total_duration_ms)}
                        </td>
                        <td className="px-3 py-2.5 text-slate-300">
                          {a.cost_latency.token_usage_source === "provider_reported" &&
                          (a.cost_latency.input_tokens !== null || a.cost_latency.output_tokens !== null) ? (
                            <span title="Provider-reported actual tokens">
                              {a.cost_latency.input_tokens ?? 0} / {a.cost_latency.output_tokens ?? 0}
                            </span>
                          ) : a.execution_nature === "deterministic" ? (
                            <span className="text-slate-500">0 / 0</span>
                          ) : (
                            <span className="text-slate-500" title={a.cost_latency.token_usage_source}>
                              N/A
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-slate-400">
                          {a.cost_latency.actual_cost_usd !== null
                            ? `$${a.cost_latency.actual_cost_usd.toFixed(4)}`
                            : a.cost_latency.estimated_cost_usd !== null
                              ? `~$${a.cost_latency.estimated_cost_usd.toFixed(4)}`
                              : "N/A"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <PrecisionRecallPlot aggregates={activeExp.aggregates} />
              <ComparisonBars
                title="F1 Score Comparison"
                unit="%"
                items={activeExp.aggregates.map((a) => ({
                  label: `${a.preset}: ${a.label}`,
                  value: a.metrics.f1,
                  color: a.execution_nature === "mock" ? "bg-amber-400" : "bg-emerald-500",
                }))}
              />
              <ComparisonBars
                title="Cross-File Defect Recall"
                unit="%"
                items={activeExp.aggregates.map((a) => ({
                  label: `${a.preset}: ${a.label}`,
                  value: a.metrics.cross_file_recall,
                  color: "bg-violet-500",
                }))}
              />
              <ComparisonBars
                title="Total Pipeline Latency (ms)"
                unit=" ms"
                items={activeExp.aggregates.map((a) => ({
                  label: `${a.preset}: ${a.label}`,
                  value: a.cost_latency.total_duration_ms,
                  color: "bg-accent",
                }))}
              />
            </div>

            {activeExp.paired_comparisons.length > 0 && (
              <div className="panel p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Paired Statistical Comparisons
                </h4>
                <div className="mt-2.5 space-y-2 text-xs">
                  {activeExp.paired_comparisons.map((p, i) => (
                    <div key={i} className="rounded border border-border bg-canvas px-3 py-2">
                      <span className="font-medium text-slate-200">
                        {p.left} → {p.right}
                      </span>
                      <span className="ml-3 font-mono text-emerald-300">
                        ΔF1 = {p.delta_mean_f1 >= 0 ? "+" : ""}
                        {p.delta_mean_f1}
                      </span>
                      <p className="mt-0.5 text-[11px] text-slate-500">{p.note}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <EmptyState
            icon={BarChart3}
            title="No experiment selected"
            description="Create and run an experiment in the Experiments & Builder tab to inspect metrics and charts."
          />
        ))}

      {/* Tab 3: Error Analysis */}
      {tab === "errors" &&
        (errorAnalysis ? (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <StatCard label="Missed Defects (FN)" value={errorAnalysis.missed_defects.length} icon={AlertTriangle} />
              <StatCard label="False Positives (FP)" value={errorAnalysis.false_positives.length} icon={AlertTriangle} />
              <StatCard label="Verification Rejects" value={errorAnalysis.verification_rejections.length} icon={Award} />
              <StatCard label="Cross-File Misses" value={errorAnalysis.cross_file_misses.length} icon={FlaskConical} />
              <StatCard label="Hallucinated Paths" value={errorAnalysis.hallucinated_paths.length} icon={AlertTriangle} />
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="panel p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Missed Defects ({errorAnalysis.missed_defects.length})
                </h4>
                <div className="mt-2.5 max-h-80 space-y-2 overflow-y-auto text-xs">
                  {errorAnalysis.missed_defects.length === 0 ? (
                    <p className="text-slate-500">Zero missed defects.</p>
                  ) : (
                    errorAnalysis.missed_defects.map((m, i) => (
                      <div key={i} className="rounded border border-border bg-canvas p-2.5">
                        <p className="font-medium text-slate-100">
                          {String(m.defect_id)}: {String(m.title)}
                        </p>
                        <p className="mt-0.5 font-mono text-[10px] text-slate-500">
                          {String(m.configuration)} · {String(m.file_path)}:L{String(m.line_range)} ·{" "}
                          {String(m.severity)}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="panel p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  False Positives & Rejections ({errorAnalysis.false_positives.length} FP /{" "}
                  {errorAnalysis.verification_rejections.length} rejected)
                </h4>
                <div className="mt-2.5 max-h-80 space-y-2 overflow-y-auto text-xs">
                  {errorAnalysis.false_positives.map((fp, i) => (
                    <div key={`fp-${i}`} className="rounded border border-red-500/25 bg-red-500/5 p-2.5">
                      <p className="font-medium text-red-200">{String(fp.title)}</p>
                      <p className="mt-0.5 font-mono text-[10px] text-slate-400">
                        {String(fp.configuration)} · {String(fp.file_path)}:L{String(fp.line_range)}
                      </p>
                    </div>
                  ))}
                  {errorAnalysis.verification_rejections.map((r, i) => (
                    <div key={`rej-${i}`} className="rounded border border-emerald-500/25 bg-emerald-500/5 p-2.5">
                      <p className="font-medium text-emerald-200">
                        Rejected by verification: {String(r.title)}
                      </p>
                      <p className="mt-0.5 font-mono text-[10px] text-slate-400">
                        {String(r.configuration)} · {String(r.file_path)}
                      </p>
                    </div>
                  ))}
                  {errorAnalysis.false_positives.length === 0 &&
                    errorAnalysis.verification_rejections.length === 0 && (
                      <p className="text-slate-500">Zero false positives or verification rejections.</p>
                    )}
                </div>
              </div>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <div className="panel overflow-hidden">
                <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Multi-Agent Contribution Analysis ({agentContributions.length})
                </div>
                {agentContributions.length === 0 ? (
                  <p className="p-4 text-xs text-slate-500">No completed runs with agent attribution recorded.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border bg-canvas/50 text-slate-500">
                        <tr>
                          <th className="px-3 py-2 font-medium">Agent</th>
                          <th className="px-2 py-2 font-medium">TP</th>
                          <th className="px-2 py-2 font-medium">Uniq TP</th>
                          <th className="px-2 py-2 font-medium">FP</th>
                          <th className="px-2 py-2 font-medium">Rej</th>
                          <th className="px-2 py-2 font-medium">Valid Rej</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border font-mono">
                        {agentContributions.map((c) => (
                          <tr key={c.agent_name} className="hover:bg-elevated/60">
                            <td className="px-3 py-2 text-slate-200">{c.agent_name}</td>
                            <td className="px-2 py-2 text-emerald-300">{c.true_positives}</td>
                            <td className="px-2 py-2 text-blue-300">{c.unique_true_positives}</td>
                            <td className="px-2 py-2 text-red-300">{c.false_positives}</td>
                            <td className="px-2 py-2 text-slate-300">{c.verification_rejected}</td>
                            <td className="px-2 py-2 text-amber-300">{c.valid_defects_rejected}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="panel overflow-hidden">
                <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Preserved Rejected Model Outputs ({rejectedOutputs.length})
                </div>
                <div className="max-h-64 space-y-2 overflow-y-auto p-3 text-xs">
                  {rejectedOutputs.length === 0 ? (
                    <p className="text-slate-500">No rejected or malformed model outputs recorded for this experiment.</p>
                  ) : (
                    rejectedOutputs.map((ro) => (
                      <div key={ro.id} className="rounded border border-amber-500/25 bg-amber-500/5 p-2.5">
                        <p className="font-mono text-[11px] font-medium text-amber-200">
                          {ro.agent_or_stage} · {ro.reason}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">{ro.detail}</p>
                        {ro.raw_excerpt && (
                          <pre className="mt-1 truncate rounded bg-canvas px-2 py-1 font-mono text-[10px] text-slate-500">
                            {ro.raw_excerpt}
                          </pre>
                        )}
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        ) : (
          <EmptyState
            icon={AlertTriangle}
            title="No error analysis yet"
            description="Run an experiment to inspect missed defects, false positives, and verification rejections."
          />
        ))}

      {/* Tab 4: Scorecards & Leaderboard */}
      {tab === "leaderboard" && (
        <div className="space-y-4">
          <div className="panel flex flex-wrap items-center gap-3 p-4 text-xs">
            <select
              value={lbNature}
              onChange={(e) => setLbNature(e.target.value as typeof lbNature)}
              className="rounded border border-border bg-canvas px-3 py-1.5 text-slate-200"
            >
              <option value="live">Live LLM Leaderboard (strictly separated)</option>
              <option value="deterministic">Deterministic Static Leaderboard</option>
              <option value="mock">Mock Ablation Leaderboard</option>
            </select>
            <select
              value={lbSort}
              onChange={(e) => setLbSort(e.target.value)}
              className="rounded border border-border bg-canvas px-3 py-1.5 text-slate-200"
            >
              <option value="f1">Rank by: Highest F1</option>
              <option value="precision">Highest Precision</option>
              <option value="recall">Highest Recall</option>
              <option value="cross_file">Best Cross-File Recall</option>
              <option value="security">Best Security Recall</option>
              <option value="latency">Lowest Latency</option>
              <option value="cost">Lowest Cost</option>
            </select>
            {leaderboard && (
              <p className="text-[11px] text-slate-500">{leaderboard.fairness_note}</p>
            )}
          </div>

          {!leaderboard || leaderboard.entries.length === 0 ? (
            <EmptyState
              icon={Award}
              title={`No ${lbNature} scorecard entries yet`}
              description="Mock providers never appear in the live-model leaderboard. Run an experiment under this evaluation mode to populate entries."
            />
          ) : (
            <div className="panel overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-canvas/50 text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">#</th>
                      <th className="px-4 py-2.5 font-medium">Configuration</th>
                      <th className="px-3 py-2.5 font-medium">Model</th>
                      <th className="px-3 py-2.5 font-medium">F1</th>
                      <th className="px-3 py-2.5 font-medium">Precision</th>
                      <th className="px-3 py-2.5 font-medium">Recall</th>
                      <th className="px-3 py-2.5 font-medium">Cross-File</th>
                      <th className="px-3 py-2.5 font-medium">Stability</th>
                      <th className="px-3 py-2.5 font-medium">Latency</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border font-mono">
                    {leaderboard.entries.map((e, i) => (
                      <tr key={e.scorecard_id} className="hover:bg-elevated/60">
                        <td className="px-4 py-2.5 text-slate-500">{i + 1}</td>
                        <td className="px-4 py-2.5 font-sans font-medium text-slate-100">
                          {e.preset}: {e.label}
                        </td>
                        <td className="px-3 py-2.5 text-slate-400">{e.model}</td>
                        <td className="px-3 py-2.5 font-semibold text-emerald-300">{e.f1.toFixed(4)}</td>
                        <td className="px-3 py-2.5 text-slate-200">{e.precision.toFixed(4)}</td>
                        <td className="px-3 py-2.5 text-slate-200">{e.recall.toFixed(4)}</td>
                        <td className="px-3 py-2.5 text-violet-300">
                          {(e.cross_file_recall * 100).toFixed(0)}%
                        </td>
                        <td className="px-3 py-2.5 text-slate-300">
                          {(e.stability_score * 100).toFixed(0)}%
                        </td>
                        <td className="px-3 py-2.5 text-slate-400">
                          {formatDuration(e.avg_latency_ms)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 5: Research Paper Draft & Report */}
      {tab === "report" &&
        (activeExp ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-slate-400">
                Includes measured results only; literature review & conclusions marked <code className="font-mono">[TODO]</code>. Zero fabricated citations.
              </p>
              <div className="flex flex-wrap gap-2">
                <a
                  href={api.downloadResearchPackageUrl(activeExp.experiment_id)}
                  className="btn-primary py-1.5 text-xs"
                  download
                >
                  <Download className="h-3.5 w-3.5" /> Full Research Package (.zip)
                </a>
                <button type="button" onClick={() => void handleDownload("markdown")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> Experiment MD
                </button>
                <button type="button" onClick={() => void handleDownload("markdown")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> Markdown
                </button>
                <button type="button" onClick={() => void handleDownload("csv")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> CSV
                </button>
                <button type="button" onClick={() => void handleDownload("json")} className="btn-secondary py-1.5 text-xs">
                  <Download className="h-3.5 w-3.5" /> JSON
                </button>
              </div>
            </div>
            <pre className="panel max-h-[580px] overflow-auto whitespace-pre-wrap p-5 font-mono text-xs leading-6 text-slate-200">
              {paperMd || reportMd}
            </pre>
          </div>
        ) : (
          <EmptyState
            icon={FileText}
            title="No paper draft generated yet"
            description="Select or execute an experiment to preview and export its paper draft and full reproducible ZIP research package."
          />
        ))}

      {/* Tab 6: Research Design & Threats to Validity */}
      {tab === "design" && (
        <pre className="panel max-h-[680px] overflow-auto whitespace-pre-wrap p-5 font-mono text-xs leading-6 text-slate-200">
          {designMd || "Research design document unavailable."}
        </pre>
      )}
    </div>
  );
}
