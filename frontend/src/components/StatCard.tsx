import type { LucideIcon } from "lucide-react";

interface StatCardProps {
  label: string;
  value: string | number;
  hint?: string;
  icon: LucideIcon;
  tone?: "default" | "danger" | "accent" | "success";
}

const TONE_ICON: Record<NonNullable<StatCardProps["tone"]>, string> = {
  default: "text-slate-300 bg-slate-800/80 border-border",
  danger: "text-red-300 bg-red-500/10 border-red-500/25",
  accent: "text-blue-300 bg-blue-500/10 border-blue-500/25",
  success: "text-emerald-300 bg-emerald-500/10 border-emerald-500/25",
};

export function StatCard({ label, value, hint, icon: Icon, tone = "default" }: StatCardProps) {
  return (
    <div className="panel p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-100">{value}</p>
          {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
        </div>
        <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md border ${TONE_ICON[tone]}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
    </div>
  );
}
