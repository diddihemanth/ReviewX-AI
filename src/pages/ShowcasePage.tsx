import {
  BarChart3,
  Bot,
  ExternalLink,
  FolderGit2,
  Lock,
  Play,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type { HealthResponse, NavPage } from "../types/review";

interface ShowcasePageProps {
  health: HealthResponse | null;
  onNavigate: (page: NavPage) => void;
  onRunDemo: (useLlm: boolean) => void;
  runningSample: boolean;
}

const FEATURES = [
  {
    icon: ShieldCheck,
    title: "LEGB Scope-Aware Static Analysis",
    desc: "Python AST engine separating confirmed defects, potential risks, and code-quality observations—with `%` string-formatting and closure precision fixes.",
  },
  {
    icon: Sparkles,
    title: "Gemini Structured Review",
    desc: "Google Gemini (gemini-3.5-flash-lite) with strict JSON responseSchema, bounded retries, zero silent mock fallback, and honest token tracking.",
  },
  {
    icon: FolderGit2,
    title: "Repository Intelligence",
    desc: "AST symbol extraction, import resolution, dependency & call graphs, semantic retrieval, and target-function-scoped cross-file context.",
  },
  {
    icon: Bot,
    title: "Multi-Agent Verification",
    desc: "Logic, Security, Performance, Test Generation, and reason-first Verification Agent with hard_reject, soft_downgrade, and calibrated modes.",
  },
  {
    icon: BarChart3,
    title: "Reproducible Benchmarking",
    desc: "Evaluated on 26 authentic BugsInPy bugs across 5 Python repos with strict ground-truth isolation, 1-to-1 matching, and SQLite CSV/JSON exports.",
  },
  {
    icon: Lock,
    title: "Security by Design",
    desc: "Never executes uploaded code; ZIP traversal/symlink/bomb guards, regex secret redaction, prompt-injection delimiters, and HTTP security headers.",
  },
];

const BUGSINPY_ROWS = [
  { label: "Static AST Baseline (p14-A)", policy: "line_window ±2", p: "0.0345", r: "0.0192", f1: "0.0247", nature: "deterministic" },
  { label: "Gemini Only (p15-B)", policy: "line_window ±2", p: "0.1143", r: "0.0769", f1: "0.0919", nature: "live" },
  { label: "Multi-Agent + Hard Reject (p16-A)", policy: "line_window ±2", p: "0.1892", r: "0.1346", f1: "0.1573", nature: "live" },
  { label: "Multi-Agent + Calibrated (p16-C)", policy: "line_window ±2", p: "0.1143", r: "0.1538", f1: "0.1311", nature: "live" },
  { label: "Multi-Agent + Calibrated (p16-C)", policy: "function_level", p: "0.2500", r: "0.2982", f1: "0.2720", nature: "live" },
];

export function ShowcasePage({
  health,
  onNavigate,
  onRunDemo,
  runningSample,
}: ShowcasePageProps) {
  const githubUrl = (import.meta.env.VITE_GITHUB_REPO_URL as string | undefined)?.trim();

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="panel p-6 sm:p-8">
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium">
          <span className="rounded border border-accent/40 bg-accent-muted px-2 py-0.5 text-blue-300">
            Portfolio Showcase
          </span>
          <span
            className={`rounded border px-2 py-0.5 font-mono ${
              health?.llm_configured
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/35 bg-amber-500/10 text-amber-300"
            }`}
          >
            {health?.llm_configured ? "Gemini Configured" : "Static Demo Ready (No API Key)"}
          </span>
        </div>

        <h2 className="mt-4 text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl">
          ReviewX AI
        </h2>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-300">
          ReviewX AI is a full-stack intelligent code review platform that combines static
          analysis, Gemini-powered reasoning, repository context, multi-agent verification, and
          reproducible benchmarking to identify and explain potential software defects.
        </p>

        <div className="mt-5 flex flex-wrap gap-2.5">
          <button
            type="button"
            disabled={runningSample}
            onClick={() => onRunDemo(false)}
            className="btn-primary text-xs"
          >
            <Play className="h-3.5 w-3.5" />
            {runningSample ? "Running Demo..." : "Run Deterministic Demo (No API Key)"}
          </button>
          <button
            type="button"
            disabled={runningSample || !health?.llm_configured || !health?.public_live_llm_enabled}
            onClick={() => onRunDemo(true)}
            className="btn-secondary text-xs disabled:opacity-50"
            title={
              !health?.llm_configured
                ? "Configure GEMINI_API_KEY in backend environment to run live Gemini review"
                : !health?.public_live_llm_enabled
                  ? "Live Gemini is restricted on this public deployment to protect API quota"
                  : "Runs sample project through static AST + live Gemini"
            }
          >
            <Sparkles className="h-3.5 w-3.5" />
            Run Live Gemini Sample
          </button>
          <button
            type="button"
            onClick={() => onNavigate("benchmark")}
            className="btn-secondary text-xs"
          >
            <BarChart3 className="h-3.5 w-3.5" />
            Explore Benchmarks
          </button>
          {githubUrl && (
            <a
              href={githubUrl}
              target="_blank"
              rel="noreferrer"
              className="btn-secondary text-xs"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              GitHub
            </a>
          )}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, desc }) => (
          <div key={title} className="panel p-4">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-accent/15 text-accent ring-1 ring-accent/30">
              <Icon className="h-4 w-4" />
            </div>
            <h3 className="mt-3 text-sm font-semibold text-slate-100">{title}</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{desc}</p>
          </div>
        ))}
      </div>

      <div className="panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              Published Reference Benchmark (26 Authentic BugsInPy Bugs)
            </h3>
            <p className="text-[11px] text-slate-500">
              Snapshot from saved SQLite reports (docs/evaluation/), not live counters.
              Strict line-window (±2) and function-level policies are kept separate.
            </p>
          </div>
          <span className="rounded border border-border bg-canvas px-2 py-0.5 font-mono text-[10px] text-slate-400">
            gemini-3.5-flash-lite · p16_r1 (78/78 completed)
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-canvas/50 text-slate-500">
              <tr>
                <th className="px-5 py-2.5 font-medium">Configuration</th>
                <th className="px-3 py-2.5 font-medium">Policy</th>
                <th className="px-3 py-2.5 font-medium">Nature</th>
                <th className="px-3 py-2.5 font-medium">Precision</th>
                <th className="px-3 py-2.5 font-medium">Recall</th>
                <th className="px-5 py-2.5 font-medium">F1</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border font-mono">
              {BUGSINPY_ROWS.map((row, idx) => (
                <tr key={idx} className="hover:bg-elevated/60">
                  <td className="px-5 py-2.5 font-sans font-medium text-slate-100">{row.label}</td>
                  <td className="px-3 py-2.5 text-slate-400">{row.policy}</td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] uppercase ${
                        row.nature === "live"
                          ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                          : "border-blue-500/35 bg-blue-500/10 text-blue-300"
                      }`}
                    >
                      {row.nature}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-slate-200">{row.p}</td>
                  <td className="px-3 py-2.5 text-slate-200">{row.r}</td>
                  <td className="px-5 py-2.5 font-semibold text-emerald-300">{row.f1}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="panel p-4 text-xs">
          <h4 className="font-semibold text-slate-100">Tech Stack</h4>
          <p className="mt-2 leading-relaxed text-slate-400">
            React 18 · TypeScript · Vite · Tailwind CSS · React Flow · Lucide Icons · FastAPI ·
            Pydantic v2 · SQLAlchemy 2.x · SQLite / PostgreSQL (psycopg3) · Google Gemini API ·
            Python AST · Optional Semgrep · Docker · GitHub Actions CI
          </p>
        </div>
        <div className="panel p-4 text-xs">
          <h4 className="font-semibold text-slate-100">Honest Limitations &amp; AI Disclaimer</h4>
          <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-400">
            <li>AI and static findings may contain false positives or miss real defects; verification improves confidence but does not guarantee correctness.</li>
            <li>Suggested fixes are recommendations only—human review and testing are required before applying changes.</li>
            <li>Deep AST &amp; repository intelligence currently support Python only; single-workspace tool without multi-tenant auth.</li>
            <li>Gemini daily free-tier API quota limits repeated multi-agent benchmark runs (`p16_r2` partial 6/26; `p16_r3` pending).</li>
          </ul>
        </div>
      </div>
    </div>
  );
}
