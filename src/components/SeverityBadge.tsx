import type { Severity, VerificationStatus } from "../types/review";

const SEVERITY_STYLES: Record<Severity, string> = {
  Critical: "border-red-500/40 bg-red-500/15 text-red-300",
  High: "border-orange-500/40 bg-orange-500/15 text-orange-300",
  Medium: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  Low: "border-sky-500/40 bg-sky-500/15 text-sky-300",
};

const SEVERITY_DOT: Record<Severity, string> = {
  Critical: "bg-red-400",
  High: "bg-orange-400",
  Medium: "bg-amber-400",
  Low: "bg-sky-400",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium ${SEVERITY_STYLES[severity]}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${SEVERITY_DOT[severity]}`} />
      {severity}
    </span>
  );
}

export function VerificationBadge({ status }: { status: VerificationStatus }) {
  if (status === "verified") {
    return (
      <span className="inline-flex items-center rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
        Verified defect
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded border border-slate-600/60 bg-slate-800/70 px-2 py-0.5 text-[11px] font-medium text-slate-300">
      Potential risk
    </span>
  );
}

export function SourceTag({ source }: { source: string }) {
  const label = source.toUpperCase();
  const cls =
    source === "llm"
      ? "border-violet-500/35 bg-violet-500/10 text-violet-300"
      : source === "semgrep"
        ? "border-cyan-500/35 bg-cyan-500/10 text-cyan-300"
        : "border-blue-500/35 bg-blue-500/10 text-blue-300";
  return (
    <span className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium ${cls}`}>
      {label}
    </span>
  );
}
