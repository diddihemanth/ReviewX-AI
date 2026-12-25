import { useEffect, useState } from "react";
import { GitCompare, History, PlaySquare, Trash2, X } from "lucide-react";
import { api, formatDuration, formatRelativeDate, healthColorClass } from "../api/client";
import type { NavPage, ReviewComparisonResponse, ReviewSummary } from "../types/review";
import { EmptyState } from "../components/EmptyState";

interface HistoryPageProps {
  onOpenReview: (reviewId: string) => void;
  onNavigate: (page: NavPage) => void;
  onNotify: (type: "success" | "error" | "info", title: string, description?: string) => void;
}

export function HistoryPage({ onOpenReview, onNavigate, onNotify }: HistoryPageProps) {
  const [items, setItems] = useState<ReviewSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<ReviewComparisonResponse | null>(null);
  const [comparing, setComparing] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.history(100, 0);
      setItems(res.items);
    } catch (err) {
      onNotify("error", "Failed to load history", err instanceof Error ? err.message : undefined);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const toggleSelect = (id: string) => {
    setComparison(null);
    setSelectedIds((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 2) return [prev[1], id];
      return [...prev, id];
    });
  };

  const handleCompare = async () => {
    if (selectedIds.length !== 2) return;
    setComparing(true);
    try {
      const result = await api.compareReviews(selectedIds[0], selectedIds[1]);
      setComparison(result);
    } catch (err) {
      onNotify("error", "Comparison failed", err instanceof Error ? err.message : undefined);
    } finally {
      setComparing(false);
    }
  };

  const handleDelete = async (event: React.MouseEvent, id: string) => {
    event.stopPropagation();
    try {
      await api.deleteReview(id);
      setItems((prev) => prev.filter((r) => r.review_id !== id));
      setSelectedIds((prev) => prev.filter((x) => x !== id));
      if (
        comparison &&
        (comparison.left.review_id === id || comparison.right.review_id === id)
      ) {
        setComparison(null);
      }
      onNotify("success", "Review deleted", id);
    } catch (err) {
      onNotify("error", "Delete failed", err instanceof Error ? err.message : undefined);
    }
  };

  const formatDelta = (value: number, invertGood = false) => {
    if (value === 0) return <span className="text-slate-400">0</span>;
    const isGood = invertGood ? value > 0 : value < 0;
    const prefix = value > 0 ? "+" : "";
    return (
      <span className={isGood ? "text-emerald-400" : "text-red-400"}>
        {prefix}
        {value}
      </span>
    );
  };

  if (loading) {
    return <div className="panel h-72 animate-pulse bg-surface/60" />;
  }

  if (items.length === 0) {
    return (
      <EmptyState
        icon={History}
        title="No review history yet"
        description="Completed code reviews are persisted automatically in SQLite. Run your first review to build an audit trail."
        action={
          <button type="button" onClick={() => onNavigate("new-review")} className="btn-primary">
            <PlaySquare className="h-4 w-4" />
            New Code Review
          </button>
        }
      />
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-400">
          {items.length} persisted review(s). Select any two rows to compare summaries.
        </p>

        <div className="flex items-center gap-2">
          {selectedIds.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setSelectedIds([]);
                setComparison(null);
              }}
              className="btn-secondary py-1.5 text-xs"
            >
              Clear selection ({selectedIds.length})
            </button>
          )}
          <button
            type="button"
            onClick={() => void handleCompare()}
            disabled={selectedIds.length !== 2 || comparing}
            className="btn-primary py-1.5 text-xs"
          >
            <GitCompare className="h-3.5 w-3.5" />
            {comparing ? "Comparing..." : "Compare Selected"}
          </button>
        </div>
      </div>

      {comparison && (
        <div className="panel p-5">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
              <GitCompare className="h-4 w-4 text-accent" />
              Summary Comparison
            </h3>
            <button
              type="button"
              onClick={() => setComparison(null)}
              className="text-slate-500 hover:text-slate-200"
              aria-label="Close comparison"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-500">
                <tr>
                  <th className="py-2 pr-4 font-medium">Metric</th>
                  <th className="py-2 pr-4 font-medium">
                    Baseline: {comparison.left.project_name} ({comparison.left.review_id})
                  </th>
                  <th className="py-2 pr-4 font-medium">
                    Target: {comparison.right.project_name} ({comparison.right.review_id})
                  </th>
                  <th className="py-2 font-medium">Delta</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border font-mono">
                <tr>
                  <td className="py-2 pr-4 font-sans text-slate-300">Total Findings</td>
                  <td className="py-2 pr-4">{comparison.left.total_findings}</td>
                  <td className="py-2 pr-4">{comparison.right.total_findings}</td>
                  <td className="py-2">{formatDelta(comparison.delta_total_findings)}</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-sans text-slate-300">Critical</td>
                  <td className="py-2 pr-4 text-red-300">{comparison.left.severity_counts.Critical}</td>
                  <td className="py-2 pr-4 text-red-300">{comparison.right.severity_counts.Critical}</td>
                  <td className="py-2">{formatDelta(comparison.delta_critical)}</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-sans text-slate-300">High</td>
                  <td className="py-2 pr-4 text-orange-300">{comparison.left.severity_counts.High}</td>
                  <td className="py-2 pr-4 text-orange-300">{comparison.right.severity_counts.High}</td>
                  <td className="py-2">{formatDelta(comparison.delta_high)}</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-sans text-slate-300">Medium</td>
                  <td className="py-2 pr-4 text-amber-300">{comparison.left.severity_counts.Medium}</td>
                  <td className="py-2 pr-4 text-amber-300">{comparison.right.severity_counts.Medium}</td>
                  <td className="py-2">{formatDelta(comparison.delta_medium)}</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-sans text-slate-300">Health Score</td>
                  <td className="py-2 pr-4">{comparison.left.health_score}</td>
                  <td className="py-2 pr-4">{comparison.right.health_score}</td>
                  <td className="py-2">{formatDelta(comparison.delta_health_score, true)}</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-sans text-slate-300">Duration</td>
                  <td className="py-2 pr-4">{formatDuration(comparison.left.duration_ms)}</td>
                  <td className="py-2 pr-4">{formatDuration(comparison.right.duration_ms)}</td>
                  <td className="py-2 text-slate-400">
                    {comparison.delta_duration_ms > 0 ? "+" : ""}
                    {comparison.delta_duration_ms} ms
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border bg-canvas/50 text-xs uppercase tracking-wider text-slate-500">
              <tr>
                <th className="w-10 px-4 py-3" />
                <th className="px-4 py-3 font-medium">Project</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Engine</th>
                <th className="px-4 py-3 font-medium">C / H / M / L</th>
                <th className="px-4 py-3 font-medium">Health</th>
                <th className="px-4 py-3 font-medium">Duration</th>
                <th className="px-4 py-3 font-medium">Timestamp</th>
                <th className="w-12 px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((row) => {
                const checked = selectedIds.includes(row.review_id);
                return (
                  <tr
                    key={row.review_id}
                    onClick={() => onOpenReview(row.review_id)}
                    className={`cursor-pointer transition-colors hover:bg-elevated/80 ${
                      checked ? "bg-accent-muted/40" : ""
                    }`}
                  >
                    <td
                      className="px-4 py-3"
                      onClick={(e) => {
                        e.stopPropagation();
                        toggleSelect(row.review_id);
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {}}
                        className="h-4 w-4 rounded border-border bg-canvas accent-accent"
                        aria-label={`Select ${row.project_name} for comparison`}
                      />
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-100">{row.project_name}</div>
                      <div className="font-mono text-[11px] text-slate-500">
                        {row.review_id} · {row.source_code_hash.slice(0, 8)}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[11px] text-slate-300">
                        {row.submission_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">
                      {row.llm_used ? row.llm_provider : "ast-only"}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">
                      <span className="text-red-400">{row.severity_counts.Critical}</span>
                      <span className="mx-1 text-slate-600">/</span>
                      <span className="text-orange-400">{row.severity_counts.High}</span>
                      <span className="mx-1 text-slate-600">/</span>
                      <span className="text-amber-300">{row.severity_counts.Medium}</span>
                      <span className="mx-1 text-slate-600">/</span>
                      <span className="text-sky-300">{row.severity_counts.Low}</span>
                    </td>
                    <td className={`px-4 py-3 font-mono font-medium ${healthColorClass(row.health_score)}`}>
                      {row.health_score}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">
                      {formatDuration(row.duration_ms)}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {formatRelativeDate(row.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={(e) => void handleDelete(e, row.review_id)}
                        className="rounded p-1.5 text-slate-500 transition-colors hover:bg-red-500/10 hover:text-red-400"
                        aria-label={`Delete ${row.review_id}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
