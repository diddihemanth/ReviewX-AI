import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Clock,
  FileSearch2,
  FlaskConical,
  PlaySquare,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { api, formatDuration, formatRelativeDate, healthColorClass } from "../api/client";
import type { DashboardStatsResponse, NavPage } from "../types/review";
import { DistributionChart } from "../components/DistributionChart";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";

interface DashboardPageProps {
  onNavigate: (page: NavPage) => void;
  onOpenReview: (reviewId: string) => void;
  onRunSample: () => void;
  runningSample: boolean;
}

export function DashboardPage({
  onNavigate,
  onOpenReview,
  onRunSample,
  runningSample,
}: DashboardPageProps) {
  const [stats, setStats] = useState<DashboardStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.dashboardStats();
      setStats(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard metrics.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="panel h-28 animate-pulse bg-surface/60" />
          ))}
        </div>
        <div className="panel h-64 animate-pulse bg-surface/60" />
      </div>
    );
  }

  if (error || !stats) {
    return (
      <EmptyState
        icon={AlertTriangle}
        title="Unable to load dashboard statistics"
        description={error ?? "Could not reach the backend API."}
        action={
          <button type="button" onClick={() => void load()} className="btn-secondary">
            <RefreshCw className="h-4 w-4" />
            Retry
          </button>
        }
      />
    );
  }

  const criticalAndHigh = stats.critical_issues + stats.high_issues;
  const severityBars = [
    { label: "Critical", value: stats.critical_issues, colorClass: "bg-red-500" },
    { label: "High", value: stats.high_issues, colorClass: "bg-orange-500" },
    { label: "Medium", value: stats.medium_issues, colorClass: "bg-amber-400" },
    { label: "Low", value: stats.low_issues, colorClass: "bg-sky-400" },
  ];

  const categoryBars = Object.entries(stats.category_breakdown)
    .slice(0, 6)
    .map(([label, value]) => ({
      label,
      value,
      colorClass: "bg-accent",
    }));

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="panel flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-base font-semibold text-slate-100">
            Automated Python Code Review Workspace
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Combine deterministic AST static analysis with structured AI semantic review to detect
            bugs, vulnerabilities, and quality hazards before merge.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onRunSample}
            disabled={runningSample}
            className="btn-secondary"
          >
            <FlaskConical className="h-4 w-4" />
            {runningSample ? "Running sample..." : "Review Sample Project"}
          </button>
          <button type="button" onClick={() => onNavigate("new-review")} className="btn-primary">
            <PlaySquare className="h-4 w-4" />
            Start New Review
          </button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Reviews"
          value={stats.total_reviews}
          hint={stats.total_reviews > 0 ? `Avg health ${stats.average_health_score}/100` : "No reviews yet"}
          icon={FileSearch2}
          tone="accent"
        />
        <StatCard
          label="Issues Detected"
          value={stats.total_issues_detected}
          hint={`${stats.medium_issues} medium · ${stats.low_issues} low`}
          icon={Activity}
        />
        <StatCard
          label="Critical & High"
          value={criticalAndHigh}
          hint={`${stats.critical_issues} critical · ${stats.high_issues} high`}
          icon={ShieldAlert}
          tone={criticalAndHigh > 0 ? "danger" : "success"}
        />
        <StatCard
          label="Avg Review Duration"
          value={formatDuration(stats.average_duration_ms)}
          hint="End-to-end static + AI pipeline"
          icon={Clock}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <DistributionChart
          title="Severity Distribution"
          items={severityBars}
          emptyMessage="Run a code review to populate severity distribution."
        />
        <DistributionChart
          title="Top Finding Categories"
          items={categoryBars}
          emptyMessage="Run a code review to analyze finding categories."
        />
      </div>

      <div className="panel overflow-hidden">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h3 className="text-sm font-semibold text-slate-200">Recent Review History</h3>
          <button
            type="button"
            onClick={() => onNavigate("history")}
            className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:text-accent-hover"
          >
            View all
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>

        {stats.recent_reviews.length === 0 ? (
          <div className="px-5 py-12 text-center">
            <p className="text-sm text-slate-400">
              No reviews have been persisted yet. Start a review or analyze the built-in sample
              project to see real metrics here.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-canvas/50 text-xs uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Project</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">Findings</th>
                  <th className="px-4 py-3 font-medium">Crit / High</th>
                  <th className="px-4 py-3 font-medium">Health</th>
                  <th className="px-4 py-3 font-medium">Duration</th>
                  <th className="px-5 py-3 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {stats.recent_reviews.map((row) => (
                  <tr
                    key={row.review_id}
                    onClick={() => onOpenReview(row.review_id)}
                    className="cursor-pointer transition-colors hover:bg-elevated/80"
                  >
                    <td className="px-5 py-3 font-medium text-slate-100">
                      <div>{row.project_name}</div>
                      <div className="font-mono text-[11px] text-slate-500">{row.review_id}</div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[11px] text-slate-300">
                        {row.submission_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-200">{row.total_findings}</td>
                    <td className="px-4 py-3 font-mono text-xs">
                      <span className="text-red-400">{row.severity_counts.Critical}</span>
                      <span className="mx-1 text-slate-600">/</span>
                      <span className="text-orange-400">{row.severity_counts.High}</span>
                    </td>
                    <td className={`px-4 py-3 font-mono font-medium ${healthColorClass(row.health_score)}`}>
                      {row.health_score}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">
                      {formatDuration(row.duration_ms)}
                    </td>
                    <td className="px-5 py-3 text-xs text-slate-400">
                      {formatRelativeDate(row.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
