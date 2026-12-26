import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Code2,
  FileArchive,
  FileUp,
  FlaskConical,
  Loader2,
  Play,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import type { HealthResponse, ReviewReport } from "../types/review";
import { UploadDropzone } from "../components/UploadDropzone";

type InputMode = "code" | "file" | "repository";

interface NewReviewPageProps {
  health: HealthResponse | null;
  onComplete: (report: ReviewReport) => void;
  onError: (message: string) => void;
}

const STARTER_SNIPPET = `def calculate_average(numbers):
    total = 0
    for n in numbers:
        total += n
    return total / len(numbers)


def find_user(conn, username):
    query = f"SELECT * FROM users WHERE username = '{username}'"
    return conn.execute(query).fetchone()
`;

const PIPELINE_STEPS = [
  "Validating source files and security boundaries",
  "Parsing Python AST and computing complexity metrics",
  "Running static checks and optional Semgrep rules",
  "Executing structured AI review (when configured)",
  "Normalizing, deduplicating, and persisting findings",
];

export function NewReviewPage({ health, onComplete, onError }: NewReviewPageProps) {
  const [mode, setMode] = useState<InputMode>("code");
  const [projectName, setProjectName] = useState("Python Snippet Review");
  const [filename, setFilename] = useState("snippet.py");
  const [code, setCode] = useState(STARTER_SNIPPET);
  const [singleFile, setSingleFile] = useState<File | null>(null);
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [useLlm, setUseLlm] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [activeStep, setActiveStep] = useState(0);
  const [validationError, setValidationError] = useState<string | null>(null);

  const runWithProgress = async (fn: () => Promise<ReviewReport>) => {
    setValidationError(null);
    setSubmitting(true);
    setActiveStep(0);
    const timer = window.setInterval(() => {
      setActiveStep((prev) => (prev < PIPELINE_STEPS.length - 1 ? prev + 1 : prev));
    }, 450);

    try {
      const report = await fn();
      setActiveStep(PIPELINE_STEPS.length - 1);
      onComplete(report);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Code review failed.";
      setValidationError(msg);
      onError(msg);
    } finally {
      window.clearInterval(timer);
      setSubmitting(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (mode === "code") {
      if (!code.trim()) {
        setValidationError("Please paste Python source code before starting a review.");
        return;
      }
      void runWithProgress(() =>
        api.reviewCode({
          code,
          filename: filename.trim() || "snippet.py",
          project_name: projectName.trim() || "Code Snippet",
          use_llm: useLlm,
        })
      );
      return;
    }

    if (mode === "file") {
      if (!singleFile) {
        setValidationError("Please select a Python (.py) file to upload.");
        return;
      }
      void runWithProgress(() =>
        api.reviewUpload(singleFile, projectName.trim() || singleFile.name, useLlm)
      );
      return;
    }

    if (!zipFile) {
      setValidationError("Please select a .zip repository archive to upload.");
      return;
    }
    void runWithProgress(() =>
      api.reviewRepository(zipFile, projectName.trim() || zipFile.name.replace(/\.zip$/i, ""), useLlm)
    );
  };

  const handleRunSample = () => {
    void runWithProgress(() => api.reviewSample(useLlm));
  };

  return (
    <div className="mx-auto grid max-w-6xl gap-6 lg:grid-cols-3">
      <form onSubmit={handleSubmit} className="space-y-5 lg:col-span-2">
        <div className="panel p-5">
          <div className="flex flex-wrap gap-2 border-b border-border pb-4">
            {[
              { id: "code" as const, label: "Paste Code", icon: Code2 },
              { id: "file" as const, label: "Upload .py File", icon: FileUp },
              { id: "repository" as const, label: "Upload Repository .zip", icon: FileArchive },
            ].map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setMode(id);
                  setValidationError(null);
                  if (id === "code") setProjectName("Python Snippet Review");
                  if (id === "file") setProjectName("");
                  if (id === "repository") setProjectName("");
                }}
                className={`inline-flex items-center gap-2 rounded-md border px-3.5 py-2 text-sm font-medium transition-colors ${
                  mode === id
                    ? "border-accent/50 bg-accent-muted text-blue-300"
                    : "border-border bg-canvas text-slate-400 hover:border-slate-600 hover:text-slate-200"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            ))}
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-400">
                Project / Review Name
              </label>
              <input
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder={
                  mode === "file" ? "Defaults to filename" : mode === "repository" ? "Defaults to archive name" : "My Python Service"
                }
                className="input-dark"
              />
            </div>

            {mode === "code" && (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-400">
                  Virtual Filename
                </label>
                <input
                  type="text"
                  value={filename}
                  onChange={(e) => setFilename(e.target.value)}
                  placeholder="module.py"
                  className="input-dark font-mono"
                />
              </div>
            )}
          </div>

          <div className="mt-5">
            {mode === "code" && (
              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label className="text-xs font-medium text-slate-400">Python Source Code</label>
                  <span className="font-mono text-[11px] text-slate-500">
                    {code.split("\n").length} lines · {code.length.toLocaleString()} chars
                  </span>
                </div>
                <textarea
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  rows={16}
                  spellCheck={false}
                  placeholder="Paste Python source code here..."
                  className="input-dark resize-y font-mono text-xs leading-6"
                />
              </div>
            )}

            {mode === "file" && (
              <UploadDropzone
                accept=".py"
                kind="python"
                label="Drop a Python (.py) file here, or click to browse"
                description="Single UTF-8 Python source file. Code is never executed on the server."
                file={singleFile}
                onSelect={setSingleFile}
              />
            )}

            {mode === "repository" && (
              <UploadDropzone
                accept=".zip"
                kind="zip"
                label="Drop a repository ZIP archive here, or click to browse"
                description="Protected against path traversal, symlinks, and ZIP bombs. Non-.py files are ignored."
                file={zipFile}
                onSelect={setZipFile}
              />
            )}
          </div>

          <div className="mt-5 flex flex-col justify-between gap-4 border-t border-border pt-4 sm:flex-row sm:items-center">
            <label className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="h-4 w-4 rounded border-border bg-canvas accent-accent"
              />
              <Sparkles className="h-4 w-4 text-violet-400" />
              <span className="inline-flex items-center gap-2">
                Enable Gemini AI semantic analysis
                <span
                  className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                    health?.llm_configured
                      ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-300"
                      : "border-amber-500/35 bg-amber-500/10 text-amber-300"
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      health?.llm_configured ? "bg-emerald-400" : "bg-amber-400"
                    }`}
                  />
                  {health?.llm_configured ? "Gemini Ready" : "Static Only"}
                </span>
              </span>
            </label>

            <button type="submit" disabled={submitting} className="btn-primary">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  Run Code Review
                </>
              )}
            </button>
          </div>

          {validationError && (
            <div className="mt-4 flex items-start gap-2 rounded-md border border-red-500/35 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{validationError}</span>
            </div>
          )}
        </div>
      </form>

      <div className="space-y-5">
        <div className="panel p-5">
          <div className="flex items-center gap-2 text-slate-100">
            <FlaskConical className="h-4 w-4 text-accent" />
            <h3 className="text-sm font-semibold">One-Click Sample Project</h3>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-400">
            Run ReviewX AI against the built-in 6-module Python sample project (7 files including
            `__init__.py`) containing realistic single-file and cross-file security, logic,
            conditional, runtime, and quality defects. Ground-truth labels are kept strictly
            excluded from the analyzer.
          </p>
          <button
            type="button"
            onClick={handleRunSample}
            disabled={submitting}
            className="btn-secondary mt-4 w-full"
          >
            {submitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Reviewing...
              </>
            ) : (
              <>
                <FlaskConical className="h-4 w-4" />
                Review Sample Project
              </>
            )}
          </button>
        </div>

        <div className="panel p-5">
          <h3 className="text-sm font-semibold text-slate-200">Analysis Pipeline</h3>
          <ol className="mt-3 space-y-2.5">
            {PIPELINE_STEPS.map((step, index) => {
              const done = submitting && index < activeStep;
              const current = submitting && index === activeStep;
              return (
                <li key={step} className="flex items-start gap-2.5 text-xs">
                  <span className="mt-0.5 shrink-0">
                    {done ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    ) : current ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" />
                    ) : (
                      <span className="block h-3.5 w-3.5 rounded-full border border-slate-600" />
                    )}
                  </span>
                  <span
                    className={
                      done
                        ? "text-emerald-300"
                        : current
                          ? "font-medium text-slate-100"
                          : "text-slate-500"
                    }
                  >
                    {step}
                  </span>
                </li>
              );
            })}
          </ol>

          {health && !health.llm_configured && (
            <div className="mt-4 rounded-md border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-amber-200">
              No LLM API key detected in `.env`. Reviews will complete using AST and static
              analysis until `GEMINI_API_KEY` is configured on the backend.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
