import { Menu, Plus, Sparkles } from "lucide-react";
import type { HealthResponse, NavPage } from "../types/review";

interface TopBarProps {
  activePage: NavPage;
  health: HealthResponse | null;
  onOpenMobileMenu: () => void;
  onNewReview: () => void;
}

const PAGE_TITLES: Record<NavPage, { title: string; subtitle: string }> = {
  showcase: {
    title: "Portfolio Showcase",
    subtitle: "Platform overview, live deterministic demo, verified BugsInPy results, and architecture",
  },
  dashboard: {
    title: "Engineering Dashboard",
    subtitle: "Live review metrics, severity trends, and recent analyses",
  },
  "new-review": {
    title: "New Code Review",
    subtitle: "Paste Python code, upload a file, or submit a repository ZIP",
  },
  results: {
    title: "Review Results",
    subtitle: "Unified AST, cross-file, static, and AI code review report",
  },
  repositories: {
    title: "Repository Intelligence",
    subtitle: "Symbol extraction, dependency & call graphs, semantic search, and cross-file context",
  },
  "multi-agent": {
    title: "Multi-Agent Review",
    subtitle: "Specialized Logic, Security, Performance, Test Generation, and Verification agents",
  },
  benchmark: {
    title: "Benchmarking & Research",
    subtitle: "Reproducible experiments, ground-truth evaluation, scorecards, and exportable reports",
  },
  history: {
    title: "Review History",
    subtitle: "Persisted audit trail and side-by-side summary comparisons",
  },
  settings: {
    title: "Platform Settings",
    subtitle: "LLM provider readiness, analyzer status, and upload limits",
  },
};

export function TopBar({ activePage, health, onOpenMobileMenu, onNewReview }: TopBarProps) {
  const meta = PAGE_TITLES[activePage];

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-surface/90 px-4 backdrop-blur lg:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-md p-1.5 text-slate-400 hover:bg-elevated hover:text-slate-200 lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="min-w-0">
          <h1 className="truncate text-sm font-semibold text-slate-100">{meta.title}</h1>
          <p className="hidden truncate text-xs text-slate-500 sm:block">{meta.subtitle}</p>
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        {health && (
          <div className="hidden items-center gap-2 rounded-md border border-border bg-canvas px-2.5 py-1 text-xs md:flex">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                health.status === "ok" ? "bg-emerald-400" : "bg-red-400"
              }`}
            />
            <span className="text-slate-400">API</span>
            <span className="text-slate-600">|</span>
            <Sparkles className="h-3 w-3 text-slate-400" />
            <span className={health.llm_configured ? "text-emerald-300" : "text-amber-300"}>
              {health.llm_provider}: {health.llm_configured ? "ready" : "static-only"}
            </span>
          </div>
        )}

        <button type="button" onClick={onNewReview} className="btn-primary py-1.5 text-xs">
          <Plus className="h-3.5 w-3.5" />
          New Review
        </button>
      </div>
    </header>
  );
}
