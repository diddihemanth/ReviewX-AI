import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  FlaskConical,
  Loader2,
  Play,
  ShieldCheck,
  Sliders,
  TestTube2,
  XCircle,
} from "lucide-react";
import { api, formatDuration } from "../api/client";
import type {
  AgentExecutionRecord,
  ConsolidatedFinding,
  MultiAgentConfig,
  MultiAgentReport,
  MultiAgentStatisticsResponse,
  RepositorySummary,
} from "../types/review";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";

type ResultTab = "consolidated" | "verified" | "risks" | "rejected" | "agents" | "verification" | "tests" | "stats";

interface MultiAgentPageProps {
  onNotify: (type: "success" | "error" | "info", title: string, description?: string) => void;
}

const DEFAULT_CFG: MultiAgentConfig = {
  execution_mode: "sequential",
  max_concurrency: 3,
  timeout_seconds: 45,
  max_retries: 1,
  agent_token_budget: 12000,
  enable_logic_reviewer: true,
  enable_security_reviewer: true,
  enable_performance_reviewer: true,
  enable_test_generation: true,
  enable_verification: true,
  verification_mode: "calibrated",
};

const AGENT_LABELS: Record<string, string> = {
  static_analysis: "Static Analysis (AST + Cross-File)",
  context_builder: "Repository Context Builder",
  logic_reviewer: "Logic Reviewer Agent",
  security_reviewer: "Security Reviewer Agent",
  performance_reviewer: "Performance Reviewer Agent",
  verification_agent: "Verification Agent",
  test_generation_agent: "Test Generation Agent",
};

function StatusChip({ status }: { status: string }) {
  if (status === "completed") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300">
        <CheckCircle2 className="h-3 w-3" />
        completed
      </span>
    );
  }
  if (status === "failed") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-red-500/35 bg-red-500/10 px-2 py-0.5 text-[11px] text-red-300">
        <XCircle className="h-3 w-3" />
        failed
      </span>
    );
  }
  if (status === "running") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-accent/40 bg-accent-muted px-2 py-0.5 text-[11px] text-blue-300">
        <Loader2 className="h-3 w-3 animate-spin" />
        running
      </span>
    );
  }
  if (status === "skipped") {
    return (
      <span className="inline-flex items-center gap-1 rounded border border-border bg-canvas px-2 py-0.5 text-[11px] text-slate-400">
        skipped
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded border border-border bg-canvas px-2 py-0.5 text-[11px] text-slate-500">
      <Clock className="h-3 w-3" />
      pending
    </span>
  );
}

function ConsolidatedCard({ item }: { item: ConsolidatedFinding }) {
  const [open, setOpen] = useState(false);
  const sevStyle =
    item.severity === "Critical"
      ? "border-red-500/40 bg-red-500/15 text-red-300"
      : item.severity === "High"
        ? "border-orange-500/40 bg-orange-500/15 text-orange-300"
        : item.severity === "Medium"
          ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
          : "border-sky-500/40 bg-sky-500/15 text-sky-300";

  return (
    <div className="panel overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((p) => !p)}
        className="flex w-full items-start gap-3 px-4 py-3.5 text-left"
      >
        <div className="mt-1 text-slate-500">
          {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs text-slate-500">{item.finding_id}</span>
            <span className={`rounded border px-2 py-0.5 text-xs font-medium ${sevStyle}`}>
              {item.severity}
            </span>
            <span className="rounded border border-border bg-canvas px-2 py-0.5 text-[11px] text-slate-300">
              {item.status}
            </span>
            {item.is_cross_file && (
              <span className="rounded border border-violet-500/35 bg-violet-500/15 px-2 py-0.5 text-[11px] text-violet-300">
                Cross-file
              </span>
            )}
            {item.has_disagreement && (
              <span className="rounded border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[11px] text-amber-300">
                Disagreement
              </span>
            )}
            <span
              className={`rounded border px-2 py-0.5 text-[11px] ${
                item.verification_status === "Verified"
                  ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                  : item.verification_status === "Rejected"
                    ? "border-red-500/35 bg-red-500/10 text-red-300"
                    : "border-slate-600 bg-slate-800/70 text-slate-300"
              }`}
            >
              {item.verification_status}
            </span>
          </div>
          <h4 className="mt-2 text-sm font-semibold text-slate-100">{item.title}</h4>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
            <span className="font-mono">
              {item.file_path}:L{item.line_start}
              {item.line_end !== item.line_start ? `–${item.line_end}` : ""}
            </span>
            <span>
              Confidence: {Math.round(item.confidence_before_verification * 100)}% →{" "}
              <span className="text-slate-200">
                {Math.round(item.confidence_after_verification * 100)}%
              </span>
            </span>
            <span>Detected by: {item.detected_by.join(", ")}</span>
          </div>
        </div>
      </button>

      {open && (
        <div className="space-y-3 border-t border-border bg-canvas/40 px-4 py-4 text-xs">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-3">
              <div>
                <p className="font-semibold uppercase tracking-wider text-slate-500">Description</p>
                <p className="mt-1 leading-relaxed text-slate-300">{item.description}</p>
              </div>
              <div className="rounded border border-emerald-500/20 bg-emerald-500/5 p-3">
                <p className="font-semibold uppercase tracking-wider text-emerald-300">Suggested Fix</p>
                <p className="mt-1 whitespace-pre-wrap text-slate-200">{item.suggested_fix}</p>
              </div>
              <div className="rounded border border-blue-500/20 bg-blue-500/5 p-3">
                <p className="font-semibold uppercase tracking-wider text-blue-300">
                  Verification ({item.verified_by ?? "unverified"})
                </p>
                <p className="mt-1 text-slate-300">{item.verification_reason}</p>
              </div>
              {item.has_disagreement && item.disagreement_details && (
                <div className="rounded border border-amber-500/25 bg-amber-500/5 p-3 text-amber-200">
                  <p className="font-semibold">Agent disagreement recorded:</p>
                  <p className="mt-1">{item.disagreement_details}</p>
                </div>
              )}
            </div>
            <div className="space-y-3">
              <div>
                <p className="font-semibold uppercase tracking-wider text-slate-500">Source Evidence</p>
                <pre className="mt-1 overflow-x-auto rounded border border-border bg-canvas p-3 font-mono text-[11px] leading-5 text-slate-200">
                  {item.evidence || "No snippet available."}
                </pre>
              </div>
              {item.related_files.length > 0 && (
                <p className="font-mono text-[11px] text-slate-400">
                  Related files: {item.related_files.join(", ")}
                </p>
              )}
              {item.related_symbols.length > 0 && (
                <p className="font-mono text-[11px] text-slate-400">
                  Related symbols: {item.related_symbols.join(" ↔ ")}
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function MultiAgentPage({ onNotify }: MultiAgentPageProps) {
  const [config, setConfig] = useState<MultiAgentConfig>(DEFAULT_CFG);
  const [repos, setRepos] = useState<RepositorySummary[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string>("");
  const [query, setQuery] = useState("logic errors security vulnerabilities performance risks");
  const [useLlm, setUseLlm] = useState(true);
  const [running, setRunning] = useState(false);
  const [savingCfg, setSavingCfg] = useState(false);
  const [report, setReport] = useState<MultiAgentReport | null>(null);
  const [stats, setStats] = useState<MultiAgentStatisticsResponse | null>(null);
  const [tab, setTab] = useState<ResultTab>("consolidated");
  const [sevFilter, setSevFilter] = useState("All");
  const [minConf, setMinConf] = useState(0);

  useEffect(() => {
    Promise.all([api.getMultiAgentConfig(), api.listRepositories(), api.getMultiAgentStats()])
      .then(([cfg, repoRes, st]) => {
        setConfig(cfg);
        setRepos(repoRes.items);
        if (repoRes.items[0]) setSelectedRepoId(repoRes.items[0].repository_id);
        setStats(st);
      })
      .catch(() => {});
  }, []);

  const handleSaveConfig = async () => {
    setSavingCfg(true);
    try {
      const saved = await api.updateMultiAgentConfig(config);
      setConfig(saved);
      onNotify("success", "Configuration saved", `Mode: ${saved.execution_mode}`);
    } catch (err) {
      onNotify("error", "Save failed", err instanceof Error ? err.message : undefined);
    } finally {
      setSavingCfg(false);
    }
  };

  const handleRun = async (useSample: boolean) => {
    setRunning(true);
    try {
      const res = await api.startMultiAgentReview({
        repository_id: useSample ? undefined : selectedRepoId || undefined,
        use_sample_repository: useSample || !selectedRepoId,
        query: query.trim() || undefined,
        use_llm: useLlm,
        config_override: config,
      });
      setReport(res);
      setTab("consolidated");
      const freshStats = await api.getMultiAgentStats();
      setStats(freshStats);
      onNotify(
        "success",
        "Multi-agent review complete",
        `${res.consolidated_findings.length} consolidated finding(s) · ${res.rejected_count} rejected`
      );
    } catch (err) {
      onNotify("error", "Multi-agent review failed", err instanceof Error ? err.message : undefined);
    } finally {
      setRunning(false);
    }
  };

  const filterList = (items: ConsolidatedFinding[]) =>
    items.filter((f) => {
      if (sevFilter !== "All" && f.severity !== sevFilter) return false;
      if (f.confidence_after_verification < minConf) return false;
      return true;
    });

  const activeList = useMemo(() => {
    if (!report) return [];
    if (tab === "verified") {
      return filterList(report.consolidated_findings.filter((f) => f.verification_status === "Verified"));
    }
    if (tab === "risks") {
      return filterList(
        report.consolidated_findings.filter((f) => f.status === "Potential Risk" || f.status === "Needs Human Review")
      );
    }
    if (tab === "rejected") {
      return filterList(report.rejected_findings);
    }
    return filterList(report.consolidated_findings);
  }, [report, tab, sevFilter, minConf]);

  const progressStages: AgentExecutionRecord[] = report
    ? report.agents
    : [
        "static_analysis",
        "context_builder",
        "logic_reviewer",
        "security_reviewer",
        "performance_reviewer",
        "verification_agent",
        "test_generation_agent",
      ].map((name) => ({
        agent_name: name,
        status: running ? "running" : "pending",
        provider: "—",
        model: "—",
        prompt_version: "v1.0",
        started_at: null,
        completed_at: null,
        duration_ms: 0,
        prompt_tokens: null,
        completion_tokens: null,
        total_tokens: null,
        usage_is_actual: false,
        estimated_tokens: 0,
        findings_count: 0,
        error_message: null,
        summary: running ? "Executing on backend..." : "Awaiting review launch",
      }));

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Configuration & Launch Panel */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="panel space-y-4 p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
                <Bot className="h-4.5 w-4.5 text-accent" />
                Multi-Agent AI Review
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Dispatch specialized Logic, Security, Performance, Test Generation, and Verification
                agents over Phase 2 repository context.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleSaveConfig()}
              disabled={savingCfg}
              className="btn-secondary py-1.5 text-xs"
            >
              <Sliders className="h-3.5 w-3.5" />
              {savingCfg ? "Saving..." : "Save Defaults"}
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Target Repository</label>
              <select
                value={selectedRepoId}
                onChange={(e) => setSelectedRepoId(e.target.value)}
                className="input-dark text-xs"
              >
                <option value="">Built-in Sample Repository</option>
                {repos.map((r) => (
                  <option key={r.repository_id} value={r.repository_id}>
                    {r.name} ({r.python_files} files)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Execution Mode</label>
              <select
                value={config.execution_mode}
                onChange={(e) =>
                  setConfig({ ...config, execution_mode: e.target.value as "sequential" | "parallel" })
                }
                className="input-dark text-xs"
              >
                <option value="sequential">Sequential (debug/rate-limit safe)</option>
                <option value="parallel">Parallel (bounded concurrency)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Max Concurrency</label>
              <input
                type="number"
                min={1}
                max={5}
                value={config.max_concurrency}
                onChange={(e) =>
                  setConfig({ ...config, max_concurrency: Math.max(1, Math.min(5, Number(e.target.value) || 1)) })
                }
                className="input-dark text-xs font-mono"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-x-5 gap-y-2 border-t border-border pt-3 text-xs text-slate-300">
            {[
              { key: "enable_logic_reviewer" as const, label: "Logic Reviewer" },
              { key: "enable_security_reviewer" as const, label: "Security Reviewer" },
              { key: "enable_performance_reviewer" as const, label: "Performance Reviewer" },
              { key: "enable_verification" as const, label: "Verification Agent" },
              { key: "enable_test_generation" as const, label: "Test Generation" },
            ].map(({ key, label }) => (
              <label key={key} className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={config[key]}
                  onChange={(e) => setConfig({ ...config, [key]: e.target.checked })}
                  className="h-3.5 w-3.5 accent-accent"
                />
                {label}
              </label>
            ))}
          </div>

          {config.enable_verification && (
            <div className="max-w-sm">
              <label className="mb-1 block text-[11px] font-medium text-slate-400">
                Verification Policy (Phase 16)
              </label>
              <select
                value={config.verification_mode ?? "calibrated"}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    verification_mode: e.target.value as "hard_reject" | "soft_downgrade" | "calibrated",
                  })
                }
                className="input-dark text-xs"
              >
                <option value="hard_reject">Hard Reject (Strict Baseline)</option>
                <option value="soft_downgrade">Soft Downgrade (Needs Human Review)</option>
                <option value="calibrated">Calibrated (Reason-First Evidence Policy)</option>
              </select>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Optional focus query for context builder..."
              className="input-dark flex-1 text-xs"
            />
            <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="h-3.5 w-3.5 accent-accent"
              />
              Use LLM
            </label>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={() => void handleRun(false)}
              disabled={running}
              className="btn-primary text-xs"
            >
              {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              Run Multi-Agent Review
            </button>
            <button
              type="button"
              onClick={() => void handleRun(true)}
              disabled={running}
              className="btn-secondary text-xs"
            >
              <FlaskConical className="h-4 w-4" />
              Run on Sample Repo
            </button>
          </div>
        </div>

        {/* Live Pipeline Status Card */}
        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-slate-100">Pipeline Execution State</h3>
          <p className="mt-0.5 text-[11px] text-slate-500">
            Real backend states per agent ({report ? report.execution_mode : config.execution_mode} mode)
          </p>
          <ul className="mt-3 space-y-2 text-xs">
            {progressStages.map((stage) => (
              <li
                key={stage.agent_name}
                className="flex items-center justify-between gap-2 rounded border border-border bg-canvas/70 px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-200">
                    {AGENT_LABELS[stage.agent_name] ?? stage.agent_name}
                  </p>
                  {stage.duration_ms > 0 && (
                    <p className="font-mono text-[10px] text-slate-500">
                      {formatDuration(stage.duration_ms)} · {stage.findings_count} item(s)
                    </p>
                  )}
                </div>
                <StatusChip status={stage.status} />
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* Report Summary & Tabs */}
      {report && (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <StatCard label="Consolidated" value={report.consolidated_findings.length} icon={Bot} tone="accent" />
            <StatCard label="Confirmed" value={report.confirmed_count} icon={ShieldCheck} tone="success" />
            <StatCard label="Rejected" value={report.rejected_count} icon={XCircle} tone={report.rejected_count > 0 ? "danger" : "default"} />
            <StatCard label="Duplicates Merged" value={report.duplicate_count} icon={AlertTriangle} />
            <StatCard
              label="Generated Tests"
              value={report.generated_tests.length}
              hint={`Disagreements: ${report.disagreement_count}`}
              icon={TestTube2}
            />
          </div>

          <div className="panel p-4 text-xs text-slate-300">
            <p className="leading-relaxed">{report.summary}</p>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 font-mono text-[11px] text-slate-500">
              <span>Review ID: {report.review_id}</span>
              <span>Duration: {formatDuration(report.duration_ms)}</span>
              <span>Verification coverage: {Math.round(report.verification_coverage * 100)}%</span>
              <span>
                Tokens:{" "}
                {report.usage_is_actual && report.total_actual_tokens !== null
                  ? `${report.total_actual_tokens.toLocaleString()} actual`
                  : `~${report.total_estimated_tokens.toLocaleString()} estimated`}
              </span>
            </div>
            {report.warnings.length > 0 && (
              <div className="mt-3 space-y-1">
                {report.warnings.map((w, i) => (
                  <p key={i} className="rounded border border-amber-500/25 bg-amber-500/5 px-2.5 py-1.5 text-[11px] text-amber-200">
                    {w}
                  </p>
                ))}
              </div>
            )}
          </div>

          <div className="flex flex-wrap gap-2 border-b border-border pb-3">
            {[
              { id: "consolidated" as const, label: `Consolidated (${report.consolidated_findings.length})` },
              { id: "verified" as const, label: `Verified (${report.consolidated_findings.filter((f) => f.verification_status === "Verified").length})` },
              { id: "risks" as const, label: `Potential Risks (${report.potential_risk_count})` },
              { id: "rejected" as const, label: `Rejected (${report.rejected_count})` },
              { id: "agents" as const, label: `Agent Runs (${report.agents.length})` },
              { id: "verification" as const, label: `Verification Log (${report.verification_decisions.length})` },
              { id: "tests" as const, label: `Generated Tests (${report.generated_tests.length})` },
              { id: "stats" as const, label: "Telemetry" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  tab === t.id
                    ? "bg-accent-muted text-blue-300 ring-1 ring-accent/35"
                    : "text-slate-400 hover:bg-elevated hover:text-slate-200"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {["consolidated", "verified", "risks", "rejected"].includes(tab) && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <select
                  value={sevFilter}
                  onChange={(e) => setSevFilter(e.target.value)}
                  className="rounded border border-border bg-canvas px-2.5 py-1.5 text-slate-200"
                >
                  <option value="All">Severity: All</option>
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Medium">Medium</option>
                  <option value="Low">Low</option>
                </select>
                <label className="flex items-center gap-2 text-slate-400">
                  Min Confidence: {Math.round(minConf * 100)}%
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={minConf}
                    onChange={(e) => setMinConf(Number(e.target.value))}
                    className="accent-accent"
                  />
                </label>
              </div>

              {activeList.length === 0 ? (
                <EmptyState
                  icon={ShieldCheck}
                  title="No findings in this view"
                  description="Adjust filters or switch tabs to inspect other verification buckets."
                />
              ) : (
                activeList.map((item) => <ConsolidatedCard key={item.finding_id} item={item} />)
              )}
            </div>
          )}

          {tab === "agents" && (
            <div className="grid gap-3 md:grid-cols-2">
              {report.agents.map((a) => (
                <div key={a.agent_name} className="panel p-4 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold text-slate-100">
                      {AGENT_LABELS[a.agent_name] ?? a.agent_name}
                    </p>
                    <StatusChip status={a.status} />
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">
                    {a.provider} / {a.model} · prompt {a.prompt_version}
                  </p>
                  <p className="mt-2 text-slate-300">{a.summary || a.error_message || "—"}</p>
                  <div className="mt-3 flex flex-wrap gap-4 font-mono text-[11px] text-slate-400">
                    <span>{formatDuration(a.duration_ms)}</span>
                    <span>{a.findings_count} output(s)</span>
                    <span>
                      {a.usage_is_actual && a.total_tokens !== null
                        ? `${a.total_tokens} actual tok`
                        : `~${a.estimated_tokens} est tok`}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "verification" && (
            <div className="panel overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-canvas/50 text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Candidate</th>
                      <th className="px-4 py-2.5 font-medium">Decision</th>
                      <th className="px-4 py-2.5 font-medium">Confidence</th>
                      <th className="px-4 py-2.5 font-medium">Verifier</th>
                      <th className="px-4 py-2.5 font-medium">Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {report.verification_decisions.map((d, i) => (
                      <tr key={i} className="hover:bg-elevated/50">
                        <td className="px-4 py-2 font-mono text-slate-200">{d.candidate_id}</td>
                        <td className="px-4 py-2 font-medium text-slate-100">{d.decision}</td>
                        <td className="px-4 py-2 font-mono text-slate-400">
                          {Math.round(d.confidence_before * 100)}% → {Math.round(d.confidence_after * 100)}%
                        </td>
                        <td className="px-4 py-2 font-mono text-slate-400">{d.verified_by}</td>
                        <td className="px-4 py-2 text-slate-300">{d.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "tests" && (
            <div className="space-y-3">
              <p className="rounded border border-blue-500/25 bg-blue-500/5 px-3 py-2 text-xs text-blue-200">
                Generated tests are kept strictly separate from source code and are{" "}
                <strong>never executed automatically</strong>. Validation status reflects{" "}
                <code className="font-mono">ast.parse</code> syntax checking only.
              </p>
              {report.generated_tests.length === 0 ? (
                <EmptyState
                  icon={TestTube2}
                  title="No generated tests"
                  description="Enable Test Generation and rerun the multi-agent review to produce regression test scaffolds."
                />
              ) : (
                report.generated_tests.map((t) => (
                  <div key={t.test_id} className="panel p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-slate-500">{t.test_id}</span>
                        <span className="font-semibold text-slate-100">{t.title}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[10px] text-slate-300">
                          {t.framework} · {t.test_type}
                        </span>
                        <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-300">
                          {t.validation_status} · not executed
                        </span>
                      </div>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">{t.description}</p>
                    <pre className="mt-2.5 overflow-x-auto rounded border border-border bg-canvas p-3 font-mono text-[11px] leading-5 text-slate-200">
                      {t.test_code}
                    </pre>
                  </div>
                ))
              )}
            </div>
          )}

          {tab === "stats" && stats && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard label="Total MA Reviews" value={stats.total_reviews} icon={Bot} />
              <StatCard
                label="Agent Failure Rate"
                value={`${(stats.agent_failure_rate * 100).toFixed(1)}%`}
                hint={`${stats.failed_agent_runs} / ${stats.total_agent_runs} runs`}
                icon={XCircle}
              />
              <StatCard
                label="Rejection Rate"
                value={`${(stats.verification_rejection_rate * 100).toFixed(1)}%`}
                hint={`${stats.total_rejected_findings} rejected`}
                icon={ShieldCheck}
              />
              <StatCard
                label="Duplicate Rate"
                value={`${(stats.duplicate_finding_rate * 100).toFixed(1)}%`}
                hint={`${stats.total_duplicate_findings} merged`}
                icon={AlertTriangle}
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
