import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Database, KeyRound, Loader2, Lock, PlugZap, RefreshCw, Shield, XCircle } from "lucide-react";
import { api } from "../api/client";
import type { SettingsStatusResponse } from "../types/review";

interface ProviderDiag {
  provider: string;
  model: string;
  credentials_present: boolean;
  configured: boolean;
  connectivity_checked: boolean;
  reachable: boolean | null;
  ready_for_live: boolean;
  static_only_mode: boolean;
  env_files_detected: string[];
  last_error_category: string | null;
  status: string;
  message: string;
}

export function SettingsPage() {
  const [settings, setSettings] = useState<SettingsStatusResponse | null>(null);
  const [diag, setDiag] = useState<ProviderDiag | null>(null);
  const [probing, setProbing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [data, diagData] = await Promise.all([
        api.settingsStatus(),
        api.providerDiagnostics(undefined, undefined, false),
      ]);
      setSettings(data);
      setDiag(diagData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load settings status.");
    } finally {
      setLoading(false);
    }
  };

  const handleTestConnection = async () => {
    setProbing(true);
    try {
      const res = await api.providerDiagnostics(settings?.llm_provider, settings?.llm_model, true);
      setDiag(res);
    } catch (err) {
      setDiag((prev) =>
        prev
          ? {
              ...prev,
              connectivity_checked: true,
              reachable: false,
              last_error_category: "network_error",
              status: "network_error",
              message: err instanceof Error ? err.message : "Connection test failed.",
            }
          : null
      );
    } finally {
      setProbing(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  if (loading) {
    return <div className="panel h-72 animate-pulse bg-surface/60" />;
  }

  if (error || !settings) {
    return (
      <div className="panel p-6">
        <p className="text-sm text-red-300">{error ?? "Settings unavailable."}</p>
        <button type="button" onClick={() => void load()} className="btn-secondary mt-4">
          <RefreshCw className="h-4 w-4" />
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="panel p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
              <KeyRound className="h-4 w-4 text-accent" />
              LLM Provider Abstraction
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              API keys are strictly managed through backend environment variables (`.env`) and are
              never exposed to the browser.
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => void handleTestConnection()}
              disabled={probing}
              className="btn-primary py-1.5 text-xs"
            >
              {probing ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Testing...
                </>
              ) : (
                <>
                  <PlugZap className="h-3.5 w-3.5" />
                  Test Connection
                </>
              )}
            </button>
            <button type="button" onClick={() => void load()} className="btn-secondary py-1.5 text-xs">
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>

        {diag && (
          <div
            className={`mt-4 flex flex-col gap-1.5 rounded-md border p-3.5 text-xs ${
              diag.reachable === true
                ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-200"
                : diag.configured
                  ? "border-blue-500/35 bg-blue-500/10 text-blue-200"
                  : "border-amber-500/35 bg-amber-500/10 text-amber-200"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 font-semibold">
                {diag.static_only_mode ? (
                  <AlertTriangle className="h-3.5 w-3.5" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                Mode: {diag.static_only_mode ? "Static-Only (AI Unavailable)" : "AI-Enabled"}
                <span className="font-mono text-[11px] font-normal opacity-80">
                  ({diag.provider} / {diag.model})
                </span>
              </span>
              <span className="rounded border border-current/30 px-2 py-0.5 font-mono text-[10px] uppercase">
                {diag.status}
              </span>
            </div>
            <p className="text-[11px] opacity-90">{diag.message}</p>
            <p className="font-mono text-[10px] opacity-75">
              env files detected: {diag.env_files_detected.length > 0 ? diag.env_files_detected.join(", ") : "none"}
              {diag.last_error_category ? ` · last error: ${diag.last_error_category}` : ""}
              {diag.connectivity_checked ? ` · connection test: ${diag.reachable ? "passed" : "failed"}` : ""}
            </p>
          </div>
        )}

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {settings.providers.map((provider) => (
            <div
              key={provider.id}
              className={`rounded-md border p-4 ${
                provider.active
                  ? "border-accent/50 bg-accent-muted/40"
                  : "border-border bg-canvas/60"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium text-slate-100">{provider.name}</span>
                {provider.active && (
                  <span className="rounded bg-accent/20 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-blue-300">
                    Active
                  </span>
                )}
              </div>
              <div className="mt-2 flex items-center gap-2 text-xs">
                {provider.configured ? (
                  <>
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    <span className="text-emerald-300">Configured on backend</span>
                  </>
                ) : (
                  <>
                    <XCircle className="h-3.5 w-3.5 text-slate-500" />
                    <span className="text-slate-400">Not configured</span>
                  </>
                )}
              </div>
              <p className="mt-2 font-mono text-[11px] text-slate-500">Env: {provider.env_var}</p>
            </div>
          ))}
        </div>

        <div className="mt-4 grid gap-3 border-t border-border pt-4 text-xs sm:grid-cols-3">
          <div>
            <p className="text-slate-500">Active Model</p>
            <p className="mt-0.5 font-mono text-slate-200">{settings.llm_model}</p>
          </div>
          <div>
            <p className="text-slate-500">Temperature</p>
            <p className="mt-0.5 font-mono text-slate-200">{settings.llm_temperature}</p>
          </div>
          <div>
            <p className="text-slate-500">Timeout</p>
            <p className="mt-0.5 font-mono text-slate-200">{settings.llm_timeout_seconds}s</p>
          </div>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="panel p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Shield className="h-4 w-4 text-emerald-400" />
            Static Analysis & Security Guards
          </h3>
          <dl className="mt-4 space-y-2.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-400">Python AST Analyzer</dt>
              <dd className="font-mono text-emerald-300">enabled</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Semgrep Integration</dt>
              <dd className="font-mono text-slate-200">
                {settings.semgrep_available
                  ? settings.enable_semgrep
                    ? "available & active"
                    : "disabled by env"
                  : "CLI not installed (optional)"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Max Upload Size</dt>
              <dd className="font-mono text-slate-200">{settings.max_upload_size_mb} MB</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Max ZIP Files</dt>
              <dd className="font-mono text-slate-200">{settings.max_zip_files}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Max Uncompressed ZIP</dt>
              <dd className="font-mono text-slate-200">{settings.max_zip_uncompressed_mb} MB</dd>
            </div>
          </dl>
        </div>

        <div className="panel p-5">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <Database className="h-4 w-4 text-violet-400" />
            Persistence & Dataset Status
          </h3>
          <dl className="mt-4 space-y-2.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-400">Active Database Dialect</dt>
              <dd className="font-mono text-slate-200">{settings.database_dialect}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">PostgreSQL Migration</dt>
              <dd className="font-mono text-emerald-300">DATABASE_URL ready</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Sample Project</dt>
              <dd className="font-mono text-slate-200">
                {settings.sample_project_available
                  ? `${settings.sample_file_count} Python files`
                  : "missing"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Ground-Truth Isolation</dt>
              <dd className="font-mono text-emerald-300">enforced</dd>
            </div>
          </dl>
        </div>
      </div>

      <div className="panel flex items-start gap-3 p-4 text-xs text-slate-400">
        <Lock className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
        <p>
          To enable Gemini AI semantic reviews locally, copy <code className="text-slate-200">.env.example</code> to{" "}
          <code className="text-slate-200">.env</code> (at the repository root or <code className="text-slate-200">backend/.env</code>),
          set <code className="text-slate-200">GEMINI_API_KEY</code> (or <code className="text-slate-200">GOOGLE_API_KEY</code>), and
          restart the FastAPI backend. API keys are never accepted or stored in browser storage, and apparent hardcoded secrets in submitted code are redacted automatically before transmission to external LLM providers.
        </p>
      </div>
    </div>
  );
}
