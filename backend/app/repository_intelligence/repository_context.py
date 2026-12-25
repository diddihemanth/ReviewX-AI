"""Repository Context Builder ranking high-value cross-file code under strict budgets."""

import ast
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.repository import CallGraphEdge, CodeSymbol, DependencyEdge, RepositoryFile
from app.repository_intelligence.semantic_retriever import search_repository_chunks
from app.schemas.finding import Finding
from app.schemas.repository import ContextSelectionItem, RepositoryContextReport


@dataclass
class BuiltRepositoryContext:
    report: RepositoryContextReport
    prompt_context_text: str = ""
    included_files: List[str] = field(default_factory=list)


def _slice_lines(content: str, start_line: int, end_line: int) -> str:
    lines = content.splitlines()
    if not lines:
        return ""
    s = max(1, start_line)
    e = min(len(lines), max(s, end_line))
    return "\n".join(f"{ln:4d} | {lines[ln - 1]}" for ln in range(s, e + 1))


def _extract_file_imports(content: str) -> List[str]:
    """Extract top-level import lines from Python source without executing code."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return []
    lines = content.splitlines()
    imports: List[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) and 1 <= node.lineno <= len(lines):
            end = min(len(lines), getattr(node, "end_lineno", node.lineno) or node.lineno)
            snippet = "\n".join(f"{ln:4d} | {lines[ln - 1]}" for ln in range(node.lineno, end + 1))
            imports.append(snippet)
    return imports


def build_repository_context(
    *,
    db: Session,
    repository_id: str,
    settings: Settings,
    query: str = "",
    target_files: Optional[List[str]] = None,
    target_function: Optional[str] = None,
    static_findings: Optional[List[Finding]] = None,
    max_context_chars: Optional[int] = None,
) -> BuiltRepositoryContext:
    """Rank and assemble repository context within a strict character/token budget.

    Prioritizes target function/symbol (never silently dropped by budget), required imports,
    direct callers/callees, static finding regions, and relevant cross-file dependencies.
    """
    budget = max_context_chars or settings.max_context_chars
    files = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository_id).all()
    file_map: Dict[str, RepositoryFile] = {f.path: f for f in files}
    symbols = db.query(CodeSymbol).filter(CodeSymbol.repository_id == repository_id).all()
    deps = db.query(DependencyEdge).filter(DependencyEdge.repository_id == repository_id).all()
    calls = db.query(CallGraphEdge).filter(CallGraphEdge.repository_id == repository_id).all()

    target_set: Set[str] = {p for p in (target_files or []) if p in file_map}
    if not target_set:
        # Default to all entry points + files with static findings (or top files if small repo)
        target_set = {f.path for f in files if f.is_entry_point}
        for sf in static_findings or []:
            if sf.file_path in file_map:
                target_set.add(sf.file_path)
        if not target_set:
            target_set = set(file_map.keys())

    # Candidate map keyed by (file_path, start_line, end_line, symbol_name)
    candidates: Dict[tuple[str, int, int, str], tuple[float, str, str]] = {}  # -> (score, reason, symbol_type)

    def _offer(file_path: str, sym_name: str, sym_type: str, start: int, end: int, score: float, reason: str) -> None:
        if file_path not in file_map:
            return
        key = (file_path, start, end, sym_name)
        existing = candidates.get(key)
        if existing is None or score > existing[0]:
            candidates[key] = (score, reason, sym_type)

    # 1. Target / changed files (explicit target_function gets highest priority so it is never dropped)
    clean_target_fn = (target_function or "").strip()
    resolved_target_file: Optional[str] = None
    finding_lines_by_file: Dict[str, List[int]] = {}
    for sf in static_findings or []:
        if sf.file_path in file_map:
            finding_lines_by_file.setdefault(sf.file_path, []).append(sf.line_start)

    for path in sorted(target_set):
        file_syms = [
            s for s in symbols
            if s.file_path == path and s.symbol_type in ("function", "async_function", "method", "class")
        ]
        if file_syms:
            for s in file_syms:
                if clean_target_fn and (s.name == clean_target_fn or s.symbol_id.endswith(f".{clean_target_fn}")):
                    resolved_target_file = path
                    _offer(path, s.name, s.symbol_type, s.start_line, s.end_line, 1.50, f"Target function '{clean_target_fn}'")
                elif any(s.start_line <= ln <= s.end_line for ln in finding_lines_by_file.get(path, [])):
                    _offer(path, s.name, s.symbol_type, s.start_line, s.end_line, 1.15, "Enclosing symbol for static finding")
                else:
                    _offer(path, s.name, s.symbol_type, s.start_line, s.end_line, 1.0, "Target/changed file symbol")
        else:
            f = file_map[path]
            _offer(path, f.module_name or path, "module", 1, max(1, f.line_count), 0.95, "Target/changed file")

    # 2. Direct dependencies (imports from target files)
    direct_dep_files: Set[str] = set()
    for d in deps:
        if d.resolution_status == "resolved" and d.source_file in target_set and d.target_file in file_map:
            direct_dep_files.add(d.target_file)
            for s in symbols:
                if s.file_path == d.target_file and s.name in (d.imported_names_json or []):
                    _offer(
                        d.target_file,
                        s.name,
                        s.symbol_type,
                        s.start_line,
                        s.end_line,
                        0.88,
                        f"Imported by {d.source_file}:{d.line_number}",
                    )

    # 3. Callers and callees connected to target files
    target_symbol_ids = {s.symbol_id for s in symbols if s.file_path in target_set}
    symbol_by_id = {s.symbol_id: s for s in symbols}
    for edge in calls:
        if edge.caller_symbol in target_symbol_ids and edge.callee_symbol in symbol_by_id:
            callee = symbol_by_id[edge.callee_symbol]
            if callee.file_path != edge.source_file:
                _offer(
                    callee.file_path,
                    callee.name,
                    callee.symbol_type,
                    callee.start_line,
                    callee.end_line,
                    0.92,
                    f"Callee invoked by {edge.caller_symbol} ({edge.source_file}:{edge.line_number})",
                )
        elif edge.callee_symbol in target_symbol_ids and edge.caller_symbol in symbol_by_id:
            caller = symbol_by_id[edge.caller_symbol]
            if caller.file_path != edge.target_file:
                _offer(
                    caller.file_path,
                    caller.name,
                    caller.symbol_type,
                    caller.start_line,
                    caller.end_line,
                    0.85,
                    f"Caller of {edge.callee_symbol} ({edge.source_file}:{edge.line_number})",
                )

    # 4. Static findings locations (cross-file and single-file)
    for sf in static_findings or []:
        if sf.file_path in file_map:
            f = file_map[sf.file_path]
            lo = max(1, sf.line_start - 3)
            hi = min(max(1, f.line_count), sf.line_end + 3)
            _offer(sf.file_path, sf.id, "finding", lo, hi, 0.90, f"Static finding: {sf.title}")

    # 5. Semantic retrieval chunks only when a relevant query is supplied (avoid hardcoded sample terms)
    effective_query = (query or "").strip()
    if not effective_query and clean_target_fn:
        effective_query = clean_target_fn
    if effective_query:
        retrieved = search_repository_chunks(
            db=db,
            repository_id=repository_id,
            query=effective_query,
            settings=settings,
            mode="hybrid",
            top_k=10,
        )
        for hit in retrieved:
            _offer(
                hit.file_path,
                hit.symbol_name,
                hit.symbol_type,
                hit.start_line,
                hit.end_line,
                min(0.84, max(0.35, hit.score)),
                f"Retrieved ({hit.match_reason})",
            )

    # Rank candidates: score desc, then direct dependency/target stability
    ranked = sorted(candidates.items(), key=lambda kv: (-kv[1][0], kv[0][0], kv[0][1]))

    included_items: List[ContextSelectionItem] = []
    excluded_items: List[ContextSelectionItem] = []
    prompt_blocks: List[str] = []
    used_chars = 0
    truncated = False
    selected_files: Set[str] = set()
    selected_symbols: List[str] = []
    seen_symbol_keys: Set[tuple[str, int, int]] = set()

    for (file_path, start, end, sym_name), (score, reason, sym_type) in ranked:
        if (file_path, start, end) in seen_symbol_keys:
            continue
        seen_symbol_keys.add((file_path, start, end))

        numbered = _slice_lines(file_map[file_path].content, start, end)
        if not numbered.strip():
            continue

        block = (
            f'<<<CONTEXT file="{file_path}" symbol="{sym_name}" lines="{start}-{end}" reason="{reason}">>>\n'
            f"{numbered}\n"
            f'<<<END_CONTEXT>>>'
        )
        block_len = len(block)

        if used_chars + block_len > budget:
            truncated = True
            excluded_items.append(
                ContextSelectionItem(
                    file_path=file_path,
                    symbol_name=sym_name,
                    symbol_type=sym_type,
                    start_line=start,
                    end_line=end,
                    score=round(score, 3),
                    reason=f"Budget exceeded ({reason})",
                    char_count=block_len,
                    included=False,
                )
            )
            continue

        used_chars += block_len
        prompt_blocks.append(block)
        selected_files.add(file_path)
        if sym_name not in selected_symbols:
            selected_symbols.append(sym_name)
        included_items.append(
            ContextSelectionItem(
                file_path=file_path,
                symbol_name=sym_name,
                symbol_type=sym_type,
                start_line=start,
                end_line=end,
                score=round(score, 3),
                reason=reason,
                char_count=block_len,
                included=True,
            )
        )

    # Prepend compact import headers for included files (deduplicated, within budget)
    included_imports: List[str] = []
    import_blocks: List[str] = []
    for fpath in sorted(selected_files):
        imps = _extract_file_imports(file_map[fpath].content)
        if imps:
            included_imports.append(f"{fpath} ({len(imps)} import stmt)")
            imp_block = f'<<<IMPORTS file="{fpath}">>>\n' + "\n".join(imps[:25]) + "\n<<<END_IMPORTS>>>"
            import_blocks.append(imp_block)

    # Also summarize resolved cross-file call edges for explicit LLM contract reasoning
    cross_edges = [
        f"- {e.caller_symbol} ({e.source_file}:{e.line_number}) -> {e.callee_symbol} ({e.target_file or 'external'}) [{e.resolution_status}]"
        for e in calls
        if e.target_file and e.target_file != e.source_file and e.resolution_status in ("resolved", "inferred")
    ][:40]

    header_parts: List[str] = []
    if cross_edges:
        header_parts.append("CROSS-FILE CALL RELATIONSHIPS:\n" + "\n".join(cross_edges))
    if import_blocks:
        header_parts.append("\n\n".join(import_blocks))
    header = ("\n\n".join(header_parts) + "\n\n") if header_parts else ""

    callers_inc = sum(1 for it in included_items if it.reason.startswith("Caller of "))
    callees_inc = sum(1 for it in included_items if it.reason.startswith("Callee invoked by "))
    target_dropped = bool(
        clean_target_fn
        and any(it.symbol_name == clean_target_fn for it in excluded_items)
    )
    completeness = "partial" if truncated else "complete"
    trunc_warning: Optional[str] = None
    if target_dropped:
        trunc_warning = f"Target function '{clean_target_fn}' exceeded context budget ({budget} chars) and was excluded."
    elif truncated:
        trunc_warning = (
            f"Context budget ({budget} chars) reached: {len(excluded_items)} lower-priority symbol(s) excluded."
        )

    report = RepositoryContextReport(
        repository_id=repository_id,
        query=effective_query,
        total_context_chars=used_chars,
        max_context_chars=budget,
        estimated_tokens=max(0, used_chars // 4),
        selected_files=sorted(selected_files),
        selected_symbols=selected_symbols,
        items=included_items,
        excluded_items=excluded_items,
        truncated=truncated,
        target_function=clean_target_fn or None,
        target_file=resolved_target_file or (sorted(selected_files)[0] if selected_files else None),
        included_imports=included_imports,
        callers_included=callers_inc,
        callees_included=callees_inc,
        completeness_status=completeness,
        truncation_warning=trunc_warning,
    )

    return BuiltRepositoryContext(
        report=report,
        prompt_context_text=header + "\n\n".join(prompt_blocks),
        included_files=sorted(selected_files),
    )
