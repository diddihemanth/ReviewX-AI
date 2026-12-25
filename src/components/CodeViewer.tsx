import { useMemo, useState } from "react";
import { Check, Copy } from "lucide-react";
import type { Finding } from "../types/review";

interface CodeViewerProps {
  code: string;
  highlightStart?: number;
  highlightEnd?: number;
  findings?: Finding[];
  maxHeightClass?: string;
}

export function CodeViewer({
  code,
  highlightStart,
  highlightEnd,
  findings = [],
  maxHeightClass = "max-h-[420px]",
}: CodeViewerProps) {
  const [copied, setCopied] = useState(false);
  const lines = useMemo(
    () => (code ? code.replace(/\r\n/g, "\n").split("\n") : []),
    [code]
  );

  const severityByLine = useMemo(() => {
    const map = new Map<number, string>();
    const rank: Record<string, number> = { Critical: 4, High: 3, Medium: 2, Low: 1 };
    for (const f of findings) {
      for (let ln = f.line_start; ln <= f.line_end; ln++) {
        const cur = map.get(ln);
        if (!cur || rank[f.severity] > rank[cur]) {
          map.set(ln, f.severity);
        }
      }
    }
    return map;
  }, [findings]);

  const handleCopy = async () => {
    if (!code) return;
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable in restricted browser contexts
    }
  };

  if (!code.trim()) {
    return (
      <div className="rounded-md border border-border bg-canvas px-4 py-6 text-center text-xs text-slate-500">
        Source content is unavailable for this file.
      </div>
    );
  }

  return (
    <div className="relative overflow-hidden rounded-md border border-border bg-canvas">
      <button
        type="button"
        onClick={() => void handleCopy()}
        aria-label="Copy source code"
        className="absolute right-2.5 top-2 z-10 inline-flex items-center gap-1 rounded border border-border bg-surface/90 px-2 py-1 text-[10px] font-medium text-slate-300 transition-colors hover:bg-elevated hover:text-slate-100"
      >
        {copied ? (
          <>
            <Check className="h-3 w-3 text-emerald-400" />
            Copied
          </>
        ) : (
          <>
            <Copy className="h-3 w-3" />
            Copy
          </>
        )}
      </button>

      <div className={`overflow-auto font-mono text-xs ${maxHeightClass}`}>
        <table className="w-full border-collapse">
          <tbody>
            {lines.map((line, index) => {
              const lineNum = index + 1;
              const inHighlight =
                highlightStart !== undefined &&
                highlightEnd !== undefined &&
                lineNum >= highlightStart &&
                lineNum <= highlightEnd;
              const lineSev = severityByLine.get(lineNum);

              let rowClass = "hover:bg-slate-900/60";
              let markerClass = "border-transparent";
              if (inHighlight) {
                rowClass = "bg-red-500/15";
                markerClass = "border-red-400";
              } else if (lineSev === "Critical") {
                rowClass = "bg-red-500/10";
                markerClass = "border-red-500";
              } else if (lineSev === "High") {
                rowClass = "bg-orange-500/10";
                markerClass = "border-orange-500";
              } else if (lineSev === "Medium") {
                rowClass = "bg-amber-500/10";
                markerClass = "border-amber-500";
              } else if (lineSev === "Low") {
                rowClass = "bg-sky-500/10";
                markerClass = "border-sky-500";
              }

              const trimmed = line.trimStart();
              const isComment = trimmed.startsWith("#");

              return (
                <tr key={lineNum} className={rowClass}>
                  <td
                    className={`w-12 select-none border-l-2 py-0.5 pl-2.5 pr-3 text-right text-slate-600 ${markerClass}`}
                  >
                    {lineNum}
                  </td>
                  <td
                    className={`whitespace-pre py-0.5 pr-16 ${
                      isComment ? "italic text-slate-500" : "text-slate-200"
                    }`}
                  >
                    {line || " "}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
