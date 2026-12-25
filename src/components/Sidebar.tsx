import {
  BarChart3,
  Bot,
  FileSearch2,
  FolderGit2,
  History,
  LayoutDashboard,
  PlaySquare,
  Settings,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import type { NavPage } from "../types/review";

interface SidebarProps {
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  hasActiveReport: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: { id: NavPage; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "showcase", label: "Showcase", icon: Sparkles },
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "new-review", label: "New Code Review", icon: PlaySquare },
  { id: "repositories", label: "Repository Intelligence", icon: FolderGit2 },
  { id: "multi-agent", label: "Multi-Agent Review", icon: Bot },
  { id: "benchmark", label: "Benchmarking & Research", icon: BarChart3 },
  { id: "results", label: "Review Results", icon: FileSearch2 },
  { id: "history", label: "Review History", icon: History },
  { id: "settings", label: "Settings", icon: Settings },
];

export function Sidebar({
  activePage,
  onNavigate,
  hasActiveReport,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const navContent = (
    <div className="flex h-full flex-col border-r border-border bg-surface">
      <div className="flex h-14 items-center justify-between border-b border-border px-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-accent/15 text-accent ring-1 ring-accent/40">
            <ShieldCheck className="h-4.5 w-4.5" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-slate-100">ReviewX AI</p>
            <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500">
              Gemini · Release v1.0
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded p-1 text-slate-400 hover:text-slate-200 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 p-3">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activePage === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                onNavigate(id);
                onCloseMobile();
              }}
              className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                active
                  ? "bg-accent-muted text-blue-300 ring-1 ring-accent/30"
                  : "text-slate-400 hover:bg-elevated hover:text-slate-200"
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4" />
                {label}
              </span>
              {id === "results" && hasActiveReport && (
                <span className="h-1.5 w-1.5 rounded-full bg-accent" />
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-border p-4">
        <p className="text-[11px] font-medium text-slate-400">AST + Gemini Engine</p>
        <p className="mt-0.5 text-[11px] text-slate-500">
          Repository intelligence, multi-agent verification &amp; BugsInPy benchmarking.
        </p>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-60 shrink-0 lg:block">{navContent}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={onCloseMobile} />
          <aside className="relative z-10 h-full w-64">{navContent}</aside>
        </div>
      )}
    </>
  );
}
