import { useMemo, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  MarkerType,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import { AlertTriangle, FileCode2, Info } from "lucide-react";
import type { DependencyGraphResponse, FileNodeSummary } from "../types/review";

interface DependencyGraphViewProps {
  graph: DependencyGraphResponse;
  onSelectFile?: (path: string) => void;
}

export function DependencyGraphView({ graph, onSelectFile }: DependencyGraphViewProps) {
  const [selectedPath, setSelectedPath] = useState<string | null>(graph.nodes[0]?.path ?? null);

  const cycleEdgeSet = useMemo(() => {
    const set = new Set<string>();
    for (const cycle of graph.circular_dependencies) {
      for (let i = 0; i < cycle.length - 1; i++) {
        set.add(`${cycle[i]}->${cycle[i + 1]}`);
      }
    }
    return set;
  }, [graph.circular_dependencies]);

  const { nodes, edges } = useMemo(() => {
    const count = Math.max(1, graph.nodes.length);
    const radiusX = Math.max(220, Math.min(360, count * 42));
    const radiusY = Math.max(140, Math.min(250, count * 30));

    const flowNodes: Node[] = graph.nodes.map((file, idx) => {
      const angle = (2 * Math.PI * idx) / count - Math.PI / 2;
      const x = Math.round(380 + radiusX * Math.cos(angle));
      const y = Math.round(250 + radiusY * Math.sin(angle));
      const isSelected = selectedPath === file.path;
      const isCycleNode = graph.circular_dependencies.some((c) => c.includes(file.path));

      return {
        id: file.path,
        position: { x, y },
        data: {
          label: (
            <div className="px-1 text-left">
              <div className="truncate font-mono text-[11px] font-semibold text-slate-100">
                {file.path.split("/").pop()}
              </div>
              <div className="mt-0.5 flex items-center gap-2 text-[10px] text-slate-400">
                <span>in:{file.fan_in}</span>
                <span>out:{file.fan_out}</span>
                <span>{file.symbol_count} sym</span>
              </div>
            </div>
          ),
        },
        style: {
          background: isSelected ? "#1d2a4a" : "#11161f",
          border: `1.5px solid ${
            isSelected ? "#4f7cff" : isCycleNode ? "#eab308" : file.is_entry_point ? "#22c55e" : "#232c3d"
          }`,
          borderRadius: 8,
          width: 175,
          padding: 6,
          color: "#e2e8f0",
        },
      };
    });

    const seenPairs = new Set<string>();
    const flowEdges: Edge[] = [];
    for (const edge of graph.edges) {
      if (edge.resolution_status !== "resolved" || !edge.target_file) continue;
      if (edge.source_file === edge.target_file) continue;
      const key = `${edge.source_file}->${edge.target_file}`;
      if (seenPairs.has(key)) continue;
      seenPairs.add(key);

      const inCycle = cycleEdgeSet.has(key);
      flowEdges.push({
        id: key,
        source: edge.source_file,
        target: edge.target_file,
        animated: inCycle,
        style: {
          stroke: inCycle ? "#eab308" : "#4f7cff",
          strokeWidth: inCycle ? 2 : 1.5,
          strokeDasharray: inCycle ? "5 3" : undefined,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: inCycle ? "#eab308" : "#4f7cff",
        },
      });
    }

    return { nodes: flowNodes, edges: flowEdges };
  }, [graph, selectedPath, cycleEdgeSet]);

  const selectedNode: FileNodeSummary | undefined = graph.nodes.find((n) => n.path === selectedPath);
  const outgoing = selectedPath
    ? graph.edges.filter((e) => e.source_file === selectedPath)
    : [];
  const incoming = selectedPath
    ? graph.edges.filter((e) => e.target_file === selectedPath && e.resolution_status === "resolved")
    : [];

  return (
    <div className="space-y-4">
      {graph.circular_dependencies.length > 0 && (
        <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3.5 text-xs text-amber-200">
          <p className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            Architectural Observation: {graph.circular_dependencies.length} circular import cycle(s) detected
          </p>
          <p className="mt-1 text-slate-400">
            Circular imports are reported as architectural observations rather than automatic defects.
          </p>
          <div className="mt-2 space-y-1 font-mono text-[11px]">
            {graph.circular_dependencies.map((cycle, idx) => (
              <div key={idx} className="text-amber-300">
                {cycle.join(" → ")}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="panel h-[500px] overflow-hidden lg:col-span-2">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            fitView
            onNodeClick={(_evt, node) => setSelectedPath(node.id)}
            proOptions={{ hideAttribution: true }}
          >
            <Background color="#1e293b" gap={20} />
            <Controls className="!border-border !bg-surface !text-slate-200" />
          </ReactFlow>
        </div>

        <div className="panel flex flex-col p-4">
          <h4 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
            <FileCode2 className="h-4 w-4 text-accent" />
            {selectedNode ? selectedNode.path : "Select a module node"}
          </h4>

          {selectedNode ? (
            <div className="mt-3 flex-1 space-y-4 overflow-y-auto text-xs">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded border border-border bg-canvas p-2">
                  <div className="text-[10px] text-slate-500">Fan-in</div>
                  <div className="font-mono text-sm font-semibold text-slate-100">{selectedNode.fan_in}</div>
                </div>
                <div className="rounded border border-border bg-canvas p-2">
                  <div className="text-[10px] text-slate-500">Fan-out</div>
                  <div className="font-mono text-sm font-semibold text-slate-100">{selectedNode.fan_out}</div>
                </div>
                <div className="rounded border border-border bg-canvas p-2">
                  <div className="text-[10px] text-slate-500">Symbols</div>
                  <div className="font-mono text-sm font-semibold text-slate-100">{selectedNode.symbol_count}</div>
                </div>
              </div>

              <div>
                <p className="font-semibold uppercase tracking-wider text-slate-500">
                  Outgoing Imports ({outgoing.length})
                </p>
                {outgoing.length === 0 ? (
                  <p className="mt-1 text-slate-500">None</p>
                ) : (
                  <ul className="mt-1.5 space-y-1.5">
                    {outgoing.map((e, i) => (
                      <li key={i} className="rounded border border-border bg-canvas px-2.5 py-1.5 font-mono">
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-slate-200">
                            {e.target_file ?? e.target_module}
                          </span>
                          <span
                            className={`text-[10px] ${
                              e.resolution_status === "resolved"
                                ? "text-emerald-400"
                                : e.resolution_status === "unresolved"
                                  ? "text-red-400"
                                  : "text-slate-400"
                            }`}
                          >
                            {e.resolution_status}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[10px] text-slate-500">
                          L{e.line_number}: {e.imported_names.join(", ")}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <p className="font-semibold uppercase tracking-wider text-slate-500">
                  Imported By ({incoming.length})
                </p>
                {incoming.length === 0 ? (
                  <p className="mt-1 text-slate-500">No internal dependents</p>
                ) : (
                  <ul className="mt-1.5 space-y-1 font-mono text-slate-300">
                    {incoming.map((e, i) => (
                      <li key={i} className="rounded border border-border bg-canvas px-2.5 py-1">
                        {e.source_file}:{e.line_number}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {onSelectFile && (
                <button
                  type="button"
                  onClick={() => onSelectFile(selectedNode.path)}
                  className="btn-secondary w-full py-1.5 text-xs"
                >
                  Inspect in Repository Explorer
                </button>
              )}
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">Click any node in the graph to inspect imports.</p>
          )}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <div className="panel p-4 text-xs">
          <p className="font-semibold text-slate-200">Highly Connected Modules</p>
          {graph.highly_connected_modules.length === 0 ? (
            <p className="mt-2 text-slate-500">None above threshold (≥ 3 connections).</p>
          ) : (
            <ul className="mt-2 space-y-1 font-mono text-slate-300">
              {graph.highly_connected_modules.map((m) => (
                <li key={m.file_path} className="flex justify-between">
                  <span className="truncate pr-2">{m.file_path}</span>
                  <span className="text-accent">{m.total_connections} edges</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="panel p-4 text-xs">
          <p className="font-semibold text-slate-200">Isolated Modules</p>
          {graph.isolated_modules.length === 0 ? (
            <p className="mt-2 text-slate-500">All modules participate in the dependency graph.</p>
          ) : (
            <ul className="mt-2 space-y-1 font-mono text-slate-400">
              {graph.isolated_modules.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="panel p-4 text-xs">
          <p className="flex items-center gap-1.5 font-semibold text-slate-200">
            <Info className="h-3.5 w-3.5 text-slate-400" />
            Import Classification
          </p>
          <dl className="mt-2 space-y-1 text-slate-400">
            <div className="flex justify-between">
              <dt>Resolved internal</dt>
              <dd className="font-mono text-emerald-300">
                {graph.edges.filter((e) => e.resolution_status === "resolved").length}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt>External libraries</dt>
              <dd className="font-mono text-slate-200">{graph.external_imports.length}</dd>
            </div>
            <div className="flex justify-between">
              <dt>Unresolved internal</dt>
              <dd className={`font-mono ${graph.unresolved_imports.length > 0 ? "text-amber-300" : "text-slate-300"}`}>
                {graph.unresolved_imports.length}
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
