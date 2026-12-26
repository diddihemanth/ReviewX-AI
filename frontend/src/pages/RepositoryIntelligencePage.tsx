import { useEffect, useState } from "react";
import {
  ArrowRight,
  Boxes,
  FileCode2,
  FlaskConical,
  FolderGit2,
  GitBranch,
  Loader2,
  Network,
  Play,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";
import { api, formatDuration, formatRelativeDate } from "../api/client";
import type {
  CallGraphResponse,
  DependencyGraphResponse,
  RepositoryDetailResponse,
  RepositorySummary,
  ReviewReport,
  SearchResponse,
  SymbolInfo,
} from "../types/review";
import { CodeViewer } from "../components/CodeViewer";
import { DependencyGraphView } from "../components/DependencyGraphView";
import { EmptyState } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { UploadDropzone } from "../components/UploadDropzone";

type RepoTab = "overview" | "explorer" | "dependencies" | "call-graph" | "search";

interface RepositoryIntelligencePageProps {
  onReviewComplete: (report: ReviewReport) => void;
  onNotify: (type: "success" | "error" | "info", title: string, description?: string) => void;
}

export function RepositoryIntelligencePage({
  onReviewComplete,
  onNotify,
}: RepositoryIntelligencePageProps) {
  const [repos, setRepos] = useState<RepositorySummary[]>([]);
  const [activeRepo, setActiveRepo] = useState<RepositoryDetailResponse | null>(null);
  const [tab, setTab] = useState<RepoTab>("overview");
  const [loadingList, setLoadingList] = useState(true);
  const [indexing, setIndexing] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [repoNameInput, setRepoNameInput] = useState("");
  const [reviewQuery, setReviewQuery] = useState(
    "authentication authorization return None validation signature billing payment"
  );

  // Explorer state
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>("");
  const [symbols, setSymbols] = useState<SymbolInfo[]>([]);
  const [symbolTypeFilter, setSymbolTypeFilter] = useState<string>("");

  // Dependency & Call Graph state
  const [depGraph, setDepGraph] = useState<DependencyGraphResponse | null>(null);
  const [callGraph, setCallGraph] = useState<CallGraphResponse | null>(null);
  const [callQuery, setCallQuery] = useState("");

  // Search state
  const [searchQuery, setSearchQuery] = useState("validate user permissions before payment or billing");
  const [searchMode, setSearchMode] = useState<"hybrid" | "semantic" | "keyword" | "symbol">("hybrid");
  const [searchPathPrefix, setSearchPathPrefix] = useState("");
  const [searchResult, setSearchResult] = useState<SearchResponse | null>(null);
  const [searching, setSearching] = useState(false);

  const loadRepositories = async (selectId?: string) => {
    setLoadingList(true);
    try {
      const res = await api.listRepositories();
      setRepos(res.items);
      const targetId = selectId ?? activeRepo?.repository_id ?? res.items[0]?.repository_id;
      if (targetId) {
        await openRepository(targetId);
      }
    } catch (err) {
      onNotify("error", "Failed to load repositories", err instanceof Error ? err.message : undefined);
    } finally {
      setLoadingList(false);
    }
  };

  const openRepository = async (repoId: string) => {
    try {
      const [detail, deps, cg, syms] = await Promise.all([
        api.getRepository(repoId),
        api.getRepositoryDependencies(repoId),
        api.getRepositoryCallGraph(repoId),
        api.getRepositorySymbols(repoId),
      ]);
      setActiveRepo(detail);
      setDepGraph(deps);
      setCallGraph(cg);
      setSymbols(syms.items);
      const firstFile = detail.files[0]?.path ?? null;
      setSelectedFile(firstFile);
      if (firstFile) {
        const fc = await api.getRepositoryFileContent(repoId, firstFile);
        setFileContent(fc.content);
      } else {
        setFileContent("");
      }
    } catch (err) {
      onNotify("error", "Unable to open repository", err instanceof Error ? err.message : undefined);
    }
  };

  useEffect(() => {
    void loadRepositories();
  }, []);

  const handleSelectFile = async (path: string) => {
    if (!activeRepo) return;
    setSelectedFile(path);
    try {
      const fc = await api.getRepositoryFileContent(activeRepo.repository_id, path);
      setFileContent(fc.content);
    } catch (err) {
      onNotify("error", "Failed to read file", err instanceof Error ? err.message : undefined);
    }
  };

  const handleIndexZip = async () => {
    if (!zipFile) {
      onNotify("error", "Select a ZIP file", "Please upload a Python repository .zip archive.");
      return;
    }
    setIndexing(true);
    try {
      const detail = await api.analyzeRepositoryZip(zipFile, repoNameInput.trim());
      setZipFile(null);
      setRepoNameInput("");
      await loadRepositories(detail.repository_id);
      setTab("overview");
      onNotify(
        "success",
        "Repository indexed",
        `${detail.name}: ${detail.python_files} files, ${detail.total_symbols} symbols`
      );
    } catch (err) {
      onNotify("error", "Indexing failed", err instanceof Error ? err.message : undefined);
    } finally {
      setIndexing(false);
    }
  };

  const handleIndexSample = async (reindexExisting = false) => {
    setIndexing(true);
    try {
      const existingId =
        reindexExisting && activeRepo?.source_type === "sample" ? activeRepo.repository_id : "";
      const detail = await api.analyzeSampleRepository(existingId);
      await loadRepositories(detail.repository_id);
      onNotify(
        "success",
        reindexExisting ? "Sample repository re-indexed" : "Sample repository indexed",
        `${detail.python_files} Python files · ${detail.total_symbols} symbols · ${detail.total_call_edges} call edges`
      );
    } catch (err) {
      onNotify("error", "Sample indexing failed", err instanceof Error ? err.message : undefined);
    } finally {
      setIndexing(false);
    }
  };

  const handleDeleteRepo = async (repoId: string) => {
    try {
      await api.deleteRepository(repoId);
      if (activeRepo?.repository_id === repoId) {
        setActiveRepo(null);
        setDepGraph(null);
        setCallGraph(null);
        setSymbols([]);
      }
      await loadRepositories();
      onNotify("success", "Repository removed", repoId);
    } catch (err) {
      onNotify("error", "Delete failed", err instanceof Error ? err.message : undefined);
    }
  };

  const handleSearchCalls = async () => {
    if (!activeRepo) return;
    try {
      const res = await api.getRepositoryCallGraph(activeRepo.repository_id, callQuery.trim() || undefined);
      setCallGraph(res);
    } catch (err) {
      onNotify("error", "Call graph query failed", err instanceof Error ? err.message : undefined);
    }
  };

  const handleSemanticSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRepo || !searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await api.searchRepository(activeRepo.repository_id, {
        query: searchQuery.trim(),
        mode: searchMode,
        path_prefix: searchPathPrefix.trim() || undefined,
        top_k: 10,
      });
      setSearchResult(res);
    } catch (err) {
      onNotify("error", "Search failed", err instanceof Error ? err.message : undefined);
    } finally {
      setSearching(false);
    }
  };

  const handleCrossFileReview = async () => {
    if (!activeRepo) return;
    setReviewing(true);
    try {
      const report = await api.reviewRepositoryIntelligent(activeRepo.repository_id, {
        query: reviewQuery.trim() || undefined,
        use_llm: true,
      });
      onReviewComplete(report);
    } catch (err) {
      onNotify("error", "Cross-file review failed", err instanceof Error ? err.message : undefined);
    } finally {
      setReviewing(false);
    }
  };

  const filteredSymbols = symbols.filter((s) => {
    if (selectedFile && s.file_path !== selectedFile) return false;
    if (symbolTypeFilter && s.symbol_type !== symbolTypeFilter) return false;
    return true;
  });

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Top Repository Selector & Quick Index Controls */}
      <div className="panel flex flex-col justify-between gap-4 p-5 lg:flex-row lg:items-center">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-100">
            <FolderGit2 className="h-4.5 w-4.5 text-accent" />
            Repository Intelligence
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Index full Python repositories to extract symbols, import dependencies, call graphs,
            semantic chunks, and evidence-backed cross-file review context.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {repos.length > 0 && (
            <select
              value={activeRepo?.repository_id ?? ""}
              onChange={(e) => void openRepository(e.target.value)}
              className="rounded-md border border-border bg-canvas px-3 py-2 text-xs text-slate-200 focus:border-accent focus:outline-none"
              aria-label="Select indexed repository"
            >
              {repos.map((r) => (
                <option key={r.repository_id} value={r.repository_id}>
                  {r.name} ({r.python_files} files)
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => void handleIndexSample(false)}
            disabled={indexing}
            className="btn-secondary py-2 text-xs"
          >
            {indexing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FlaskConical className="h-3.5 w-3.5" />}
            Index Sample Repo
          </button>
          {activeRepo && (
            <button
              type="button"
              onClick={() => void handleCrossFileReview()}
              disabled={reviewing}
              className="btn-primary py-2 text-xs"
            >
              {reviewing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              Run Cross-File Review
            </button>
          )}
        </div>
      </div>

      {/* Sub-navigation Tabs */}
      {activeRepo && (
        <div className="flex flex-wrap gap-2 border-b border-border pb-3">
          {[
            { id: "overview" as const, label: "Overview" },
            { id: "explorer" as const, label: "Repository Explorer" },
            { id: "dependencies" as const, label: "Dependency Graph" },
            { id: "call-graph" as const, label: "Call Graph" },
            { id: "search" as const, label: "Semantic Search" },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors ${
                tab === item.id
                  ? "bg-accent-muted text-blue-300 ring-1 ring-accent/35"
                  : "text-slate-400 hover:bg-elevated hover:text-slate-200"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}

      {/* Upload Panel when no repo indexed yet or on Overview */}
      {(!activeRepo || tab === "overview") && (
        <div className="space-y-6">
          {activeRepo && (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
                <StatCard label="Python Files" value={activeRepo.python_files} icon={FileCode2} tone="accent" />
                <StatCard label="Functions & Methods" value={activeRepo.total_functions} icon={Boxes} />
                <StatCard label="Classes" value={activeRepo.total_classes} icon={Boxes} />
                <StatCard label="Dependencies" value={activeRepo.total_dependencies} icon={Network} />
                <StatCard
                  label="Indexing Time"
                  value={formatDuration(activeRepo.indexing_duration_ms)}
                  hint={`${activeRepo.total_chunks} semantic chunks`}
                  icon={RefreshCw}
                  tone="success"
                />
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className="panel p-5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100">{activeRepo.name}</h3>
                    <span className="rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-300">
                      {activeRepo.status}
                    </span>
                  </div>
                  <dl className="mt-4 space-y-2 text-xs">
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Repository ID</dt>
                      <dd className="font-mono text-slate-200">{activeRepo.repository_id}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Embedding Provider</dt>
                      <dd className="font-mono text-slate-200">
                        {activeRepo.embedding_provider} ({activeRepo.embedding_model})
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Call Graph Edges</dt>
                      <dd className="font-mono text-slate-200">{activeRepo.total_call_edges}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Circular Import Cycles</dt>
                      <dd className="font-mono text-amber-300">{activeRepo.circular_dependencies.length}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Parsing Failures</dt>
                      <dd className="font-mono text-slate-200">{activeRepo.parsing_failures_count}</dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-slate-400">Last Updated</dt>
                      <dd className="text-slate-300">{formatRelativeDate(activeRepo.updated_at)}</dd>
                    </div>
                  </dl>

                  <div className="mt-4 flex flex-wrap gap-2">
                    {activeRepo.source_type === "sample" && (
                      <button
                        type="button"
                        onClick={() => void handleIndexSample(true)}
                        disabled={indexing}
                        className="btn-secondary py-1.5 text-xs"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Incremental Re-index
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => void handleDeleteRepo(activeRepo.repository_id)}
                      className="btn-secondary py-1.5 text-xs text-red-300 hover:border-red-500/40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete Index
                    </button>
                  </div>
                </div>

                <div className="panel p-5">
                  <h3 className="text-sm font-semibold text-slate-100">Cross-File Review Focus</h3>
                  <p className="mt-1 text-xs text-slate-400">
                    Guide context retrieval before launching a repository-aware review.
                  </p>
                  <input
                    type="text"
                    value={reviewQuery}
                    onChange={(e) => setReviewQuery(e.target.value)}
                    className="input-dark mt-3 text-xs"
                    placeholder="e.g., authentication, billing permissions, error propagation"
                  />
                  <button
                    type="button"
                    onClick={() => void handleCrossFileReview()}
                    disabled={reviewing}
                    className="btn-primary mt-3 w-full text-xs"
                  >
                    {reviewing ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Running cross-file review...
                      </>
                    ) : (
                      <>
                        <Play className="h-4 w-4" />
                        Run Repository-Aware Review
                      </>
                    )}
                  </button>
                </div>
              </div>
            </>
          )}

          {/* Upload New Repository ZIP */}
          <div className="panel p-5">
            <h3 className="text-sm font-semibold text-slate-100">Index a Repository ZIP Archive</h3>
            <p className="mt-1 text-xs text-slate-400">
              Extracts Python files safely (no code execution, traversal/symlink/ZIP-bomb protected).
            </p>
            <div className="mt-4 grid gap-4 md:grid-cols-3">
              <div className="md:col-span-2">
                <UploadDropzone
                  accept=".zip"
                  kind="zip"
                  label="Drop a Python repository .zip here or click to browse"
                  description="Ignored dirs: __pycache__, .git, .venv, venv, node_modules, dist, build."
                  file={zipFile}
                  onSelect={setZipFile}
                />
              </div>
              <div className="flex flex-col justify-between gap-3">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-400">
                    Repository Name (optional)
                  </label>
                  <input
                    type="text"
                    value={repoNameInput}
                    onChange={(e) => setRepoNameInput(e.target.value)}
                    placeholder="Defaults to ZIP filename"
                    className="input-dark text-xs"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void handleIndexZip()}
                  disabled={indexing || !zipFile}
                  className="btn-primary w-full text-xs"
                >
                  {indexing ? <Loader2 className="h-4 w-4 animate-spin" /> : <FolderGit2 className="h-4 w-4" />}
                  Analyze & Index Repository
                </button>
              </div>
            </div>
          </div>

          {!loadingList && !activeRepo && (
            <EmptyState
              icon={FolderGit2}
              title="No indexed repositories yet"
              description="Click 'Index Sample Repo' above or upload a Python repository ZIP to explore symbols, dependencies, call graphs, and semantic search."
            />
          )}
        </div>
      )}

      {/* Explorer Tab */}
      {activeRepo && tab === "explorer" && (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="panel overflow-hidden lg:col-span-3">
            <div className="border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Files ({activeRepo.files.length})
            </div>
            <div className="max-h-[580px] divide-y divide-border overflow-y-auto">
              {activeRepo.files.map((f) => (
                <button
                  key={f.path}
                  type="button"
                  onClick={() => void handleSelectFile(f.path)}
                  className={`flex w-full items-center justify-between gap-2 px-3.5 py-2.5 text-left text-xs ${
                    selectedFile === f.path
                      ? "bg-accent-muted text-blue-300"
                      : "text-slate-300 hover:bg-elevated"
                  }`}
                >
                  <span className="truncate font-mono">{f.path}</span>
                  <span className="shrink-0 font-mono text-[10px] text-slate-500">{f.symbol_count}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-4 lg:col-span-5">
            <div className="panel p-4">
              <div className="mb-2 flex items-center justify-between">
                <p className="font-mono text-xs font-medium text-slate-200">{selectedFile ?? "Source"}</p>
                <span className="text-[11px] text-slate-500">
                  {fileContent.split("\n").length} lines
                </span>
              </div>
              <CodeViewer code={fileContent} maxHeightClass="max-h-[530px]" />
            </div>
          </div>

          <div className="panel flex flex-col overflow-hidden lg:col-span-4">
            <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Symbols ({filteredSymbols.length})
              </span>
              <select
                value={symbolTypeFilter}
                onChange={(e) => setSymbolTypeFilter(e.target.value)}
                className="rounded border border-border bg-canvas px-2 py-1 text-[11px] text-slate-300 focus:outline-none"
              >
                <option value="">All types</option>
                <option value="function">function</option>
                <option value="class">class</option>
                <option value="method">method</option>
                <option value="import">import</option>
                <option value="global">global</option>
              </select>
            </div>
            <div className="max-h-[540px] divide-y divide-border overflow-y-auto">
              {filteredSymbols.map((sym) => (
                <div key={sym.symbol_id} className="px-4 py-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium text-slate-100">{sym.name}</span>
                    <span className="rounded border border-border bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-blue-300">
                      {sym.symbol_type}
                    </span>
                  </div>
                  <p className="mt-1 break-all font-mono text-[11px] text-slate-400">{sym.signature}</p>
                  <p className="mt-1 text-[10px] text-slate-500">
                    L{sym.start_line}–L{sym.end_line}
                    {sym.decorators.length > 0 ? ` · ${sym.decorators.join(" ")}` : ""}
                  </p>
                  {sym.docstring && (
                    <p className="mt-1 line-clamp-2 text-[11px] text-slate-400">{sym.docstring}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Dependency Graph Tab */}
      {activeRepo && tab === "dependencies" && depGraph && (
        <DependencyGraphView
          graph={depGraph}
          onSelectFile={(path) => {
            void handleSelectFile(path);
            setTab("explorer");
          }}
        />
      )}

      {/* Call Graph Tab */}
      {activeRepo && tab === "call-graph" && callGraph && (
        <div className="space-y-4">
          <div className="panel flex flex-wrap items-center gap-3 p-4">
            <div className="relative min-w-[240px] flex-1">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={callQuery}
                onChange={(e) => setCallQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void handleSearchCalls();
                }}
                placeholder="Search function or method name (e.g., authenticate_user, apply_discount)"
                className="input-dark pl-9 text-xs"
              />
            </div>
            <button type="button" onClick={() => void handleSearchCalls()} className="btn-primary py-2 text-xs">
              Trace Callers & Callees
            </button>
            <div className="flex gap-3 font-mono text-[11px] text-slate-400">
              <span className="text-emerald-300">resolved: {callGraph.resolved_count}</span>
              <span className="text-amber-300">inferred: {callGraph.inferred_count}</span>
              <span>unresolved: {callGraph.unresolved_count}</span>
            </div>
          </div>

          {callQuery.trim() && (
            <div className="grid gap-4 md:grid-cols-2">
              <div className="panel p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Callers ({callGraph.callers.length})
                </h4>
                <div className="mt-3 space-y-2">
                  {callGraph.callers.length === 0 ? (
                    <p className="text-xs text-slate-500">No callers matched.</p>
                  ) : (
                    callGraph.callers.map((e, i) => (
                      <div key={i} className="rounded border border-border bg-canvas px-3 py-2 font-mono text-[11px]">
                        <div className="flex items-center justify-between">
                          <span className="text-slate-100">{e.caller_symbol}</span>
                          <span className="text-emerald-400">{e.resolution_status}</span>
                        </div>
                        <p className="mt-0.5 text-slate-500">
                          {e.source_file}:L{e.line_number} → {e.callee_symbol}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="panel p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Callees ({callGraph.callees.length})
                </h4>
                <div className="mt-3 space-y-2">
                  {callGraph.callees.length === 0 ? (
                    <p className="text-xs text-slate-500">No callees matched.</p>
                  ) : (
                    callGraph.callees.map((e, i) => (
                      <div key={i} className="rounded border border-border bg-canvas px-3 py-2 font-mono text-[11px]">
                        <div className="flex items-center justify-between">
                          <span className="text-blue-300">{e.callee_symbol}</span>
                          <span
                            className={
                              e.resolution_status === "resolved"
                                ? "text-emerald-400"
                                : e.resolution_status === "inferred"
                                  ? "text-amber-300"
                                  : "text-slate-500"
                            }
                          >
                            {e.resolution_status}
                          </span>
                        </div>
                        <p className="mt-0.5 text-slate-500">
                          called at {e.source_file}:L{e.line_number} ({e.arg_count} args)
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          <div className="panel overflow-hidden">
            <div className="flex items-center gap-2 border-b border-border px-4 py-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <GitBranch className="h-3.5 w-3.5" />
              All Call Edges ({callGraph.edges.length} of {callGraph.total})
            </div>
            <div className="max-h-[440px] overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-canvas/50 text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Caller</th>
                    <th className="px-2 py-2.5" />
                    <th className="px-4 py-2.5 font-medium">Callee</th>
                    <th className="px-4 py-2.5 font-medium">Location</th>
                    <th className="px-4 py-2.5 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono">
                  {callGraph.edges.map((e, idx) => (
                    <tr key={idx} className="hover:bg-elevated/60">
                      <td className="px-4 py-2 text-slate-200">{e.caller_symbol}</td>
                      <td className="px-2 py-2 text-slate-600">
                        <ArrowRight className="h-3 w-3" />
                      </td>
                      <td className="px-4 py-2 text-blue-300">{e.callee_symbol}</td>
                      <td className="px-4 py-2">
                        <button
                          type="button"
                          onClick={() => {
                            void handleSelectFile(e.source_file);
                            setTab("explorer");
                          }}
                          className="text-slate-400 hover:text-accent"
                        >
                          {e.source_file}:L{e.line_number}
                        </button>
                      </td>
                      <td className="px-4 py-2">
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] ${
                            e.resolution_status === "resolved"
                              ? "bg-emerald-500/10 text-emerald-300"
                              : e.resolution_status === "inferred"
                                ? "bg-amber-500/10 text-amber-300"
                                : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {e.resolution_status}
                          {e.is_recursive ? " · recursive" : ""}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Semantic Search Tab */}
      {activeRepo && tab === "search" && (
        <div className="space-y-4">
          <form onSubmit={(e) => void handleSemanticSearch(e)} className="panel space-y-3 p-4">
            <div className="flex flex-wrap gap-3">
              <div className="relative min-w-[260px] flex-1">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Ask in natural language, e.g., functions validating user permissions before billing"
                  className="input-dark pl-9 text-sm"
                />
              </div>
              <select
                value={searchMode}
                onChange={(e) => setSearchMode(e.target.value as typeof searchMode)}
                className="rounded-md border border-border bg-canvas px-3 py-2 text-xs text-slate-200 focus:border-accent focus:outline-none"
              >
                <option value="hybrid">Hybrid retrieval</option>
                <option value="semantic">Semantic only</option>
                <option value="keyword">Keyword only</option>
                <option value="symbol">Symbol only</option>
              </select>
              <input
                type="text"
                value={searchPathPrefix}
                onChange={(e) => setSearchPathPrefix(e.target.value)}
                placeholder="Path filter (e.g. app/payment)"
                className="w-48 rounded-md border border-border bg-canvas px-3 py-2 font-mono text-xs text-slate-200 placeholder-slate-500 focus:border-accent focus:outline-none"
              />
              <button type="submit" disabled={searching} className="btn-primary text-xs">
                {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                Search
              </button>
            </div>
          </form>

          {searchResult && (
            <div className="space-y-3">
              <p className="text-xs text-slate-400">
                Found {searchResult.total} source-grounded chunk(s) using{" "}
                <span className="font-mono text-slate-200">{searchResult.mode}</span> retrieval.
              </p>
              {searchResult.results.length === 0 ? (
                <EmptyState
                  icon={Search}
                  title="No matching chunks"
                  description="Try a broader query, remove the path filter, or switch to hybrid retrieval."
                />
              ) : (
                searchResult.results.map((item) => (
                  <div key={item.chunk_id} className="panel p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
                        <span className="font-semibold text-slate-100">{item.symbol_name}</span>
                        <span className="rounded border border-border bg-canvas px-1.5 py-0.5 text-[10px] text-blue-300">
                          {item.symbol_type}
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            void handleSelectFile(item.file_path);
                            setTab("explorer");
                          }}
                          className="text-slate-400 hover:text-accent"
                        >
                          {item.file_path}:L{item.start_line}–L{item.end_line}
                        </button>
                      </div>
                      <span className="rounded bg-accent-muted px-2 py-0.5 font-mono text-xs text-blue-300">
                        score {item.score.toFixed(3)}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">{item.match_reason}</p>
                    <pre className="mt-2.5 overflow-x-auto rounded border border-border bg-canvas p-3 font-mono text-[11px] leading-5 text-slate-200">
                      {item.snippet}
                    </pre>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
