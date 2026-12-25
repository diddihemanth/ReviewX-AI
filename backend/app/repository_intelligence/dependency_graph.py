"""File-level dependency graph analysis: cycles, hubs, isolation, and chains."""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Set

from app.schemas.repository import DependencyEdgeInfo, FileNodeSummary


@dataclass
class DependencyGraphAnalysis:
    nodes: List[FileNodeSummary] = field(default_factory=list)
    edges: List[DependencyEdgeInfo] = field(default_factory=list)
    circular_dependencies: List[List[str]] = field(default_factory=list)
    highly_connected_modules: List[Dict[str, object]] = field(default_factory=list)
    isolated_modules: List[str] = field(default_factory=list)
    dependency_chains: List[List[str]] = field(default_factory=list)
    unresolved_imports: List[DependencyEdgeInfo] = field(default_factory=list)
    external_imports: List[DependencyEdgeInfo] = field(default_factory=list)


def _find_cycles(adj: Dict[str, List[str]]) -> List[List[str]]:
    """Find elementary directed cycles using deterministic DFS with canonical dedup."""
    cycles: List[List[str]] = []
    seen_keys: Set[tuple[str, ...]] = set()
    nodes = sorted(adj.keys())

    def _canonical(cycle: List[str]) -> tuple[str, ...]:
        min_idx = min(range(len(cycle)), key=lambda i: cycle[i])
        return tuple(cycle[min_idx:] + cycle[:min_idx])

    for start in nodes:
        stack: List[tuple[str, List[str]]] = [(start, [start])]
        while stack:
            current, path = stack.pop()
            if len(path) > 8:  # Bound depth for large repos
                continue
            for nxt in sorted(set(adj.get(current, []))):
                if nxt == start and len(path) >= 2:
                    key = _canonical(path)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        cycles.append(list(key) + [key[0]])
                elif nxt not in path and nxt > start:
                    stack.append((nxt, path + [nxt]))
    return cycles


def _find_chains(adj: Dict[str, List[str]], max_chains: int = 8) -> List[List[str]]:
    """Extract representative dependency chains of length >= 2 (up to depth 5)."""
    chains: List[List[str]] = []
    in_degree: Dict[str, int] = defaultdict(int)
    for src, targets in adj.items():
        for t in targets:
            in_degree[t] += 1

    roots = sorted(n for n in adj.keys() if in_degree[n] == 0) or sorted(adj.keys())
    for root in roots:
        if len(chains) >= max_chains:
            break
        path = [root]
        visited = {root}
        cur = root
        while len(path) < 5:
            nxts = [n for n in sorted(set(adj.get(cur, []))) if n not in visited]
            if not nxts:
                break
            cur = nxts[0]
            visited.add(cur)
            path.append(cur)
        if len(path) >= 2:
            chains.append(path)
    return chains


def analyze_dependency_graph(
    nodes: List[FileNodeSummary],
    edges: List[DependencyEdgeInfo],
) -> DependencyGraphAnalysis:
    """Compute fan-in/fan-out, circular imports, hubs, isolated files, and chains."""
    node_map = {n.path: n for n in nodes}
    adj: Dict[str, List[str]] = {n.path: [] for n in nodes}
    fan_in: Dict[str, int] = defaultdict(int)
    fan_out: Dict[str, int] = defaultdict(int)

    unresolved: List[DependencyEdgeInfo] = []
    external: List[DependencyEdgeInfo] = []
    seen_file_edge: Set[tuple[str, str]] = set()

    for edge in edges:
        if edge.resolution_status == "unresolved":
            unresolved.append(edge)
        elif edge.resolution_status == "external":
            external.append(edge)
        elif edge.resolution_status == "resolved" and edge.target_file and edge.target_file in node_map:
            if edge.source_file == edge.target_file:
                continue
            pair = (edge.source_file, edge.target_file)
            if pair not in seen_file_edge:
                seen_file_edge.add(pair)
                adj.setdefault(edge.source_file, []).append(edge.target_file)
                fan_out[edge.source_file] += 1
                fan_in[edge.target_file] += 1

    updated_nodes: List[FileNodeSummary] = []
    isolated: List[str] = []
    hubs: List[Dict[str, object]] = []

    for node in nodes:
        fi = fan_in[node.path]
        fo = fan_out[node.path]
        updated = node.model_copy(update={"fan_in": fi, "fan_out": fo})
        updated_nodes.append(updated)
        if fi == 0 and fo == 0 and not node.path.endswith("__init__.py"):
            isolated.append(node.path)
        total_deg = fi + fo
        if total_deg >= 3:
            hubs.append(
                {
                    "file_path": node.path,
                    "fan_in": fi,
                    "fan_out": fo,
                    "total_connections": total_deg,
                }
            )

    hubs.sort(key=lambda item: (-int(item["total_connections"]), str(item["file_path"])))
    cycles = _find_cycles(adj)
    chains = _find_chains(adj)

    return DependencyGraphAnalysis(
        nodes=updated_nodes,
        edges=edges,
        circular_dependencies=cycles,
        highly_connected_modules=hubs,
        isolated_modules=sorted(isolated),
        dependency_chains=chains,
        unresolved_imports=unresolved,
        external_imports=external,
    )
