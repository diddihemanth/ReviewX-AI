import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileCode2,
  FileSearch2,
  Filter,
  PlaySquare,
  Search,
} from "lucide-react";
import { formatDuration, formatRelativeDate, healthColorClass } from "../api/client";
import type { NavPage, ReviewReport, Severity } from "../types/review";
import { CodeViewer } from "../components/CodeViewer";
import { DistributionChart } from "../components/DistributionChart";
import { EmptyState } from "../components/EmptyState";
import { FindingCard } from "../components/FindingCard";

interface ReviewResultsPageProps {
  report: ReviewReport | null;
  onNavigate: (page: NavPage) => void;
}

const SEVERITIES: ("All" | Severity)[] = ["All", "Critical", "High", "Medium", "Low"];

export function ReviewResultsPage({ report, onNavigate }: ReviewResultsPageProps) {
  const [severityFilter, setSeverityFilter] = useState<"All" | Severity>("All");
  const [categoryFilter, setCategoryFilter] = useState<string>("All");
  const [fileFilter, setFileFilter] = useState<string>("All");
  const [crossFileOnly, setCrossFileOnly] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeTab, setActiveTab] = useState<"findings" | "files" | "complexity" | "context">("findings");
  const [selectedSourceFile, setSelectedSourceFile] = useState<string | null>(null);
  const [highlightRange, setHighlightRange] = useState<{ start: number; end: number } | null>(null);

  const filteredFindings = useMemo(() => {
    if (!report) return [];
    const q = searchQuery.trim().toLowerCase();
    return report.findings.filter((f) => {
      if (severityFilter !== "All" && f.severity !== severityFilter) return false;
      if (categoryFilter !== "All" && f.category !== categoryFilter) return false;
      if (fileFilter !== "All" && f.file_path !== fileFilter) return false;
      if (crossFileOnly && !f.is_cross_file) return false;
      if (q) {
        const hay = `${f.id} ${f.title} ${f.explanation} ${f.file_path} ${f.category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [report, severityFilter, categoryFilter, fileFilter, crossFileOnly, searchQuery]);

  if (!report) {
    return (
      <EmptyState
        icon={FileSearch2}
        title="No review selected"
        description="Submit Python code, upload a repository archive, or open a past review from history to inspect findings."
        action={
          <button type="button" onClick={() => onNavigate("new-review")} className="btn-primary">
            <PlaySquare className="h-4 w-4" />
            Start New Review
          </button>
        }
      />
    );
  }

  const categories = ["All", ...Object.keys(report.category_counts)];
  const files = ["All", ...Object.keys(report.file_counts)];
  const activeSourcePath =
    selectedSourceFile && report.source_files.some((f) => f.path === selectedSourceFile)
      ? selectedSourceFile
      : report.source_files[0]?.path ?? null;
  const activeSource = report.source_files.find((f) => f.path === activeSourcePath) ?? null;

  const severityBars = [
    { label: "Critical", value: report.severity_counts.Critical, colorClass: "bg-red-500" },
    { label: "High", value: report.severity_counts.High, colorClass: "bg-orange-500" },
    { label: "Medium", value: report.severity_counts.Medium, colorClass: "bg-amber-400" },
    { label: "Low", value: report.severity_counts.Low, colorClass: "bg-sky-400" },
  ];

  const categoryBars = Object.entries(report.category_counts).map(([label, value]) => ({
    label,
    value,
    colorClass: "bg-accent",
  }));

  const fileBars = Object.entries(report.file_counts).map(([label, value]) => ({
    label,
    value,
    colorClass: "bg-violet-500",
  }));

  const breakdown = report.metrics?.pipeline_breakdown;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header Summary */}
      <div className="panel p-5">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-300">
                <CheckCircle2 className="h-3 w-3" />
                {report.status}
              </span>
              <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-xs text-slate-400">
                {report.review_id}
              </span>
              <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-xs text-slate-400">
                {report.submission_type}
              </span>
              <span
                className={`rounded border px-2 py-0.5 font-mono text-xs ${
                  report.llm_used
                    ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                    : report.warnings.some((w) => w.includes("failed ["))
                      ? "border-amber-500/35 bg-amber-500/10 text-amber-300"
                      : "border-blue-500/35 bg-blue-500/10 text-blue-300"
                }`}
              >
                {report.llm_used
                  ? `AI + Static: ${report.llm_provider} (${report.llm_model})`
                  : report.warnings.some((w) => w.includes("failed ["))
                    ? `Partial (AI failed — Static Only)`
                    : "Static AST Only"}
              </span>
            </div>

            <h2 className="mt-2.5 text-xl font-semibold tracking-tight text-slate-100">
              {report.project_name}
            </h2>
            <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-slate-400">
              {report.summary_text}
            </p>
          </div>

          <div className="grid shrink-0 grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-md border border-border bg-canvas px-3.5 py-2.5 text-center">
              <p className="text-[10px] uppercase tracking-wider text-slate-500">Health</p>
              <p className={`mt-1 font-mono text-xl font-semibold ${healthColorClass(report.health_score)}`}>
                {report.health_score}
              </p>
            </div>
            <div className="rounded-md border border-border bg-canvas px-3.5 py-2.5 text-center">
              <p className="text-[10px] uppercase tracking-wider text-slate-500">Findings</p>
              <p className="mt-1 font-mono text-xl font-semibold text-slate-100">
                {report.total_findings}
              </p>
            </div>
            <div className="rounded-md border border-border bg-canvas px-3.5 py-2.5 text-center">
              <p className="text-[10px] uppercase tracking-wider text-slate-500">Files</p>
              <p className="mt-1 font-mono text-xl font-semibold text-slate-100">
                {report.files_analyzed}
              </p>
            </div>
            <div className="rounded-md border border-border bg-canvas px-3.5 py-2.5 text-center">
              <p className="text-[10px] uppercase tracking-wider text-slate-500">Duration</p>
              <p className="mt-1 font-mono text-xl font-semibold text-slate-100">
                {formatDuration(report.duration_ms)}
              </p>
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-border pt-3 text-xs text-slate-500">
          <span>Analyzed {report.lines_analyzed.toLocaleString()} lines</span>
          <span>Completed {formatRelativeDate(report.created_at)}</span>
          <span className="font-mono">SHA-256: {report.source_code_hash.slice(0, 12)}</span>
          {breakdown && (
            <>
              <span>Verified: {breakdown.verified_count}</span>
              <span>Potential risks: {breakdown.potential_risk_count}</span>
              {breakdown.deduplicated_count > 0 && (
                <span>Deduplicated: {breakdown.deduplicated_count}</span>
              )}
            </>
          )}
        </div>

        {report.warnings.length > 0 && (
          <div className="mt-3 space-y-1.5">
            {report.warnings.map((w, i) => (
              <div
                key={i}
                className="flex items-start gap-2 rounded-md border border-amber-500/25 bg-amber-500/5 px-3 py-2 text-xs text-amber-200"
              >
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{w}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Distribution Charts */}
      <div className="grid gap-4 lg:grid-cols-3">
        <DistributionChart title="Severity Distribution" items={severityBars} />
        <DistributionChart title="Findings by Category" items={categoryBars} />
        <DistributionChart title="File-wise Breakdown" items={fileBars} />
      </div>

      {/* View Switcher */}
      <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3">
        {[
          { id: "findings" as const, label: `Findings (${filteredFindings.length})` },
          { id: "files" as const, label: `Source Explorer (${report.source_files.length})` },
          { id: "complexity" as const, label: "AST Complexity Metrics" },
          ...(report.repository_context
            ? [{ id: "context" as const, label: `Repository Context (${report.repository_context.items.length})` }]
            : []),
        ].map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors ${
              activeTab === tab.id
                ? "bg-accent-muted text-blue-300 ring-1 ring-accent/35"
                : "text-slate-400 hover:bg-elevated hover:text-slate-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Findings Tab */}
      {activeTab === "findings" && (
        <div className="space-y-4">
          <div className="panel flex flex-wrap items-center gap-3 p-3.5">
            <div className="flex items-center gap-1.5 text-xs font-medium text-slate-400">
              <Filter className="h-3.5 w-3.5" />
              Filters
            </div>

            <select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value as "All" | Severity)}
              className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs text-slate-200 focus:border-accent focus:outline-none"
              aria-label="Filter by severity"
            >
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  Severity: {s}
                </option>
              ))}
            </select>

            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-md border border-border bg-canvas px-2.5 py-1.5 text-xs text-slate-200 focus:border-accent focus:outline-none"
              aria-label="Filter by category"
            >
              {categories.map((c) => (
                <option key={c} value={c}>
                  Category: {c}
                </option>
              ))}
            </select>

            <select
              value={fileFilter}
              onChange={(e) => setFileFilter(e.target.value)}
              className="rounded-md border border-border bg-canvas px-2.5 py-1.5 font-mono text-xs text-slate-200 focus:border-accent focus:outline-none"
              aria-label="Filter by file"
            >
              {files.map((f) => (
                <option key={f} value={f}>
                  File: {f}
                </option>
              ))}
            </select>

            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={crossFileOnly}
                onChange={(e) => setCrossFileOnly(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-border bg-canvas accent-violet-500"
              />
              Cross-file only
            </label>

            <div className="relative min-w-[180px] flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search title, ID, explanation..."
                className="w-full rounded-md border border-border bg-canvas py-1.5 pl-8 pr-3 text-xs text-slate-200 placeholder-slate-500 focus:border-accent focus:outline-none"
              />
            </div>

            {(severityFilter !== "All" ||
              categoryFilter !== "All" ||
              fileFilter !== "All" ||
              searchQuery) && (
              <button
                type="button"
                onClick={() => {
                  setSeverityFilter("All");
                  setCategoryFilter("All");
                  setFileFilter("All");
                  setSearchQuery("");
                }}
                className="text-xs font-medium text-accent hover:text-accent-hover"
              >
                Reset
              </button>
            )}
          </div>

          {filteredFindings.length === 0 ? (
            <EmptyState
              icon={CheckCircle2}
              title={report.total_findings === 0 ? "No issues detected" : "No findings match current filters"}
              description={
                report.total_findings === 0
                  ? "The submitted source code passed all active checks without flagged defects."
                  : "Adjust or reset your severity, category, or file filters to view all findings."
              }
            />
          ) : (
            <div className="space-y-3">
              {filteredFindings.map((finding, idx) => (
                <FindingCard
                  key={finding.id}
                  finding={finding}
                  defaultExpanded={idx === 0}
                  onJumpToFile={(filePath, lineStart, lineEnd) => {
                    setSelectedSourceFile(filePath);
                    setHighlightRange({ start: lineStart, end: lineEnd });
                    setActiveTab("files");
                  }}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Source Explorer Tab */}
      {activeTab === "files" && (
        <div className="grid gap-4 lg:grid-cols-4">
          <div className="panel overflow-hidden lg:col-span-1">
            <div className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Files
            </div>
            <div className="divide-y divide-border">
              {report.source_files.map((sf) => {
                const count = report.file_counts[sf.path] ?? 0;
                const active = activeSourcePath === sf.path;
                return (
                  <button
                    key={sf.path}
                    type="button"
                    onClick={() => {
                      setSelectedSourceFile(sf.path);
                      setHighlightRange(null);
                    }}
                    className={`flex w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-xs transition-colors ${
                      active
                        ? "bg-accent-muted text-blue-300"
                        : "text-slate-300 hover:bg-elevated"
                    }`}
                  >
                    <span className="flex min-w-0 items-center gap-2 font-mono">
                      <FileCode2 className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{sf.path}</span>
                    </span>
                    <span
                      className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] ${
                        count > 0 ? "bg-red-500/15 text-red-300" : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="lg:col-span-3">
            {activeSource ? (
              <div className="panel p-4">
                <div className="mb-3 flex items-center justify-between">
                  <p className="font-mono text-xs font-medium text-slate-200">{activeSource.path}</p>
                  <p className="text-xs text-slate-500">
                    {activeSource.line_count} lines
                    {highlightRange
                      ? ` · Highlighting L${highlightRange.start}–L${highlightRange.end}`
                      : ""}
                  </p>
                </div>
                <CodeViewer
                  code={activeSource.content}
                  highlightStart={highlightRange?.start}
                  highlightEnd={highlightRange?.end}
                  findings={report.findings.filter((f) => f.file_path === activeSource.path)}
                  maxHeightClass="max-h-[540px]"
                />
              </div>
            ) : (
              <EmptyState
                icon={FileCode2}
                title="No source file available"
                description="Source snapshots were not stored for this review."
              />
            )}
          </div>
        </div>
      )}

      {/* AST Complexity Tab */}
      {activeTab === "complexity" && (
        <div className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-canvas/50 text-xs uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">File Path</th>
                  <th className="px-4 py-3 font-medium">LOC</th>
                  <th className="px-4 py-3 font-medium">Functions</th>
                  <th className="px-4 py-3 font-medium">Classes</th>
                  <th className="px-4 py-3 font-medium">Avg Complexity</th>
                  <th className="px-4 py-3 font-medium">Max Complexity</th>
                  <th className="px-5 py-3 font-medium">Max Nesting</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {report.complexity_metrics.map((m) => (
                  <tr key={m.file_path} className="hover:bg-elevated/60">
                    <td className="px-5 py-3 font-mono text-xs text-slate-200">{m.file_path}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">{m.lines_of_code}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">{m.functions}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">{m.classes}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-300">
                      {m.avg_function_complexity}
                    </td>
                    <td
                      className={`px-4 py-3 font-mono text-xs font-medium ${
                        m.max_function_complexity >= 10 ? "text-amber-400" : "text-emerald-400"
                      }`}
                    >
                      {m.max_function_complexity}
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-slate-300">
                      {m.max_nesting_depth}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Repository Context Tab */}
      {activeTab === "context" && report.repository_context && (
        <div className="space-y-4">
          <div className="panel p-5">
            <h3 className="text-sm font-semibold text-slate-100">Retrieved Cross-File Context Report</h3>
            <div className="mt-3 grid gap-3 text-xs sm:grid-cols-4">
              <div className="rounded border border-border bg-canvas p-3">
                <p className="text-slate-500">Context Size</p>
                <p className="mt-1 font-mono text-sm text-slate-100">
                  {report.repository_context.total_context_chars.toLocaleString()} /{" "}
                  {report.repository_context.max_context_chars.toLocaleString()} chars
                </p>
              </div>
              <div className="rounded border border-border bg-canvas p-3">
                <p className="text-slate-500">Est. Tokens</p>
                <p className="mt-1 font-mono text-sm text-slate-100">
                  ~{report.repository_context.estimated_tokens.toLocaleString()}
                </p>
              </div>
              <div className="rounded border border-border bg-canvas p-3">
                <p className="text-slate-500">Selected Files</p>
                <p className="mt-1 font-mono text-sm text-slate-100">
                  {report.repository_context.selected_files.length}
                </p>
              </div>
              <div className="rounded border border-border bg-canvas p-3">
                <p className="text-slate-500">Completeness</p>
                <p className={`mt-1 font-mono text-sm ${report.repository_context.truncated ? "text-amber-300" : "text-emerald-300"}`}>
                  {report.repository_context.completeness_status
                    ? report.repository_context.completeness_status.toUpperCase()
                    : report.repository_context.truncated
                      ? "PARTIAL"
                      : "COMPLETE"}
                </p>
              </div>
            </div>

            {(report.repository_context.target_function ||
              report.repository_context.truncation_warning ||
              (report.repository_context.included_imports && report.repository_context.included_imports.length > 0)) && (
              <div className="mt-3 space-y-2 text-xs">
                <div className="flex flex-wrap gap-3 font-mono text-[11px] text-slate-300">
                  {report.repository_context.target_function && (
                    <span className="rounded border border-accent/35 bg-accent-muted/40 px-2 py-0.5 text-blue-300">
                      Target: {report.repository_context.target_function}
                    </span>
                  )}
                  {(report.repository_context.callers_included ?? 0) > 0 ||
                  (report.repository_context.callees_included ?? 0) > 0 ? (
                    <span className="rounded border border-border bg-canvas px-2 py-0.5">
                      Callers: {report.repository_context.callers_included ?? 0} · Callees:{" "}
                      {report.repository_context.callees_included ?? 0}
                    </span>
                  ) : null}
                  {report.repository_context.included_imports &&
                    report.repository_context.included_imports.length > 0 && (
                      <span className="rounded border border-border bg-canvas px-2 py-0.5 text-slate-400">
                        Imports: {report.repository_context.included_imports.join(", ")}
                      </span>
                    )}
                </div>
                {report.repository_context.truncation_warning && (
                  <p className="rounded border border-amber-500/30 bg-amber-500/5 px-3 py-2 text-[11px] text-amber-200">
                    {report.repository_context.truncation_warning}
                  </p>
                )}
              </div>
            )}

            {report.metrics?.circular_dependencies_observations &&
              report.metrics.circular_dependencies_observations.length > 0 && (
                <div className="mt-4 rounded border border-amber-500/25 bg-amber-500/5 p-3 text-xs text-amber-200">
                  <p className="font-semibold">Architectural observations (circular imports):</p>
                  {report.metrics.circular_dependencies_observations.map((cycle, i) => (
                    <p key={i} className="mt-1 font-mono text-[11px]">
                      {cycle.join(" → ")}
                    </p>
                  ))}
                </div>
              )}
          </div>

          <div className="panel overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-canvas/50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">File</th>
                    <th className="px-4 py-2.5 font-medium">Symbol</th>
                    <th className="px-4 py-2.5 font-medium">Lines</th>
                    <th className="px-4 py-2.5 font-medium">Score</th>
                    <th className="px-4 py-2.5 font-medium">Selection Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {report.repository_context.items.map((item, idx) => (
                    <tr key={idx} className="hover:bg-elevated/60">
                      <td className="px-4 py-2 font-mono text-slate-200">{item.file_path}</td>
                      <td className="px-4 py-2 font-mono text-blue-300">{item.symbol_name}</td>
                      <td className="px-4 py-2 font-mono text-slate-400">
                        L{item.start_line}–L{item.end_line}
                      </td>
                      <td className="px-4 py-2 font-mono text-emerald-300">{item.score.toFixed(2)}</td>
                      <td className="px-4 py-2 text-slate-400">{item.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
