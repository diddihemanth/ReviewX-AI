import { useState } from "react";
import { ChevronDown, ChevronRight, FileCode2, Lightbulb, ShieldAlert } from "lucide-react";
import type { Finding } from "../types/review";
import { SeverityBadge, SourceTag, VerificationBadge } from "./SeverityBadge";

interface FindingCardProps {
  finding: Finding;
  defaultExpanded?: boolean;
  onJumpToFile?: (filePath: string, lineStart: number, lineEnd: number) => void;
}

export function FindingCard({
  finding,
  defaultExpanded = false,
  onJumpToFile,
}: FindingCardProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const lineRange =
    finding.line_start === finding.line_end
      ? `L${finding.line_start}`
      : `L${finding.line_start}–${finding.line_end}`;

  const snippetLines = (finding.code_snippet || "").split("\n");
  const snippetBaseLine = Math.max(1, finding.line_start - 1);

  return (
    <div className="panel overflow-hidden transition-colors hover:border-slate-600">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-start gap-3 px-4 py-3.5 text-left"
      >
        <div className="mt-1 text-slate-500">
          {expanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs text-slate-500">{finding.id}</span>
            <SeverityBadge severity={finding.severity} />
            <span className="rounded border border-border bg-canvas px-2 py-0.5 text-[11px] text-slate-300">
              {finding.category}
            </span>
            <VerificationBadge status={finding.verification_status} />
            {finding.is_cross_file && (
              <span className="inline-flex items-center rounded border border-violet-500/40 bg-violet-500/15 px-2 py-0.5 text-[11px] font-medium text-violet-300">
                Cross-file
              </span>
            )}
            <div className="flex items-center gap-1">
              {(finding.sources?.length ? finding.sources : [finding.source]).map((src) => (
                <SourceTag key={src} source={src} />
              ))}
            </div>
          </div>

          <h4 className="mt-2 text-sm font-semibold text-slate-100">{finding.title}</h4>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
            <span className="inline-flex items-center gap-1.5 font-mono">
              <FileCode2 className="h-3.5 w-3.5 text-slate-500" />
              {finding.file_path}:{lineRange}
            </span>
            <span>Confidence: {Math.round(finding.confidence * 100)}%</span>
            {finding.rule_id && (
              <span className="font-mono text-[11px] text-slate-500">{finding.rule_id}</span>
            )}
          </div>
        </div>
      </button>

      {expanded && (
        <div className="border-t border-border bg-canvas/40 px-4 py-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Explanation
                </p>
                <p className="mt-1 text-sm leading-relaxed text-slate-300">{finding.explanation}</p>
              </div>

              <div className="rounded-md border border-amber-500/20 bg-amber-500/5 p-3">
                <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-amber-300">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  Why this is problematic
                </p>
                <p className="mt-1 text-xs leading-relaxed text-slate-300">
                  {finding.why_problematic}
                </p>
              </div>

              <div className="rounded-md border border-emerald-500/20 bg-emerald-500/5 p-3">
                <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-emerald-300">
                  <Lightbulb className="h-3.5 w-3.5" />
                  Suggested fix
                </p>
                <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-slate-200">
                  {finding.suggested_fix}
                </p>
              </div>

              {(finding.related_files?.length || finding.evidence?.length) ? (
                <div className="rounded-md border border-violet-500/25 bg-violet-500/5 p-3 text-xs">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-violet-300">
                    Cross-file context & evidence
                  </p>
                  {finding.related_files && finding.related_files.length > 0 && (
                    <p className="mt-1.5 font-mono text-[11px] text-slate-300">
                      Related files: {finding.related_files.join(", ")}
                    </p>
                  )}
                  {finding.related_symbols && finding.related_symbols.length > 0 && (
                    <p className="mt-1 font-mono text-[11px] text-slate-400">
                      Symbols: {finding.related_symbols.join(" ↔ ")}
                    </p>
                  )}
                  {finding.evidence && finding.evidence.length > 0 && (
                    <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[11px] text-slate-300">
                      {finding.evidence.map((ev, i) => (
                        <li key={i}>{ev}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ) : null}
            </div>

            <div className="flex flex-col">
              <div className="mb-1.5 flex items-center justify-between">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  Code snippet
                </p>
                {onJumpToFile && (
                  <button
                    type="button"
                    onClick={() => onJumpToFile(finding.file_path, finding.line_start, finding.line_end)}
                    className="text-xs font-medium text-accent hover:text-accent-hover"
                  >
                    Open in source viewer
                  </button>
                )}
              </div>

              <div className="flex-1 overflow-auto rounded-md border border-border bg-canvas font-mono text-xs">
                <table className="w-full border-collapse">
                  <tbody>
                    {snippetLines.map((ln, idx) => {
                      const approxLine = snippetBaseLine + idx;
                      const isFlagged =
                        approxLine >= finding.line_start && approxLine <= finding.line_end;
                      return (
                        <tr key={idx} className={isFlagged ? "bg-red-500/15" : ""}>
                          <td
                            className={`w-10 select-none border-l-2 py-0.5 pl-2 pr-2.5 text-right text-slate-600 ${
                              isFlagged ? "border-red-400" : "border-transparent"
                            }`}
                          >
                            {approxLine}
                          </td>
                          <td className="whitespace-pre py-0.5 pr-3 text-slate-200">{ln || " "}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
