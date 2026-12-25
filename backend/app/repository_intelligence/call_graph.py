"""Repository-level Python call graph builder distinguishing resolved, inferred, and unresolved calls."""

import ast
from typing import Dict, List, Set

from app.repository_intelligence.import_resolver import ImportBindings
from app.repository_intelligence.repository_parser import ParsedRepository
from app.schemas.repository import CallEdgeInfo, SymbolInfo


def _call_display(node: ast.Call) -> str:
    try:
        return ast.unparse(node.func)
    except Exception:
        return ""


def _arg_stats(node: ast.Call) -> tuple[int, bool]:
    has_star = any(isinstance(a, ast.Starred) for a in node.args) or any(
        kw.arg is None for kw in node.keywords
    )
    return len(node.args), has_star


def build_call_graph(
    repo: ParsedRepository,
    symbols: List[SymbolInfo],
    bindings_by_file: Dict[str, ImportBindings],
) -> List[CallEdgeInfo]:
    """Build directed caller -> callee relationships without fabricating unsupported edges."""
    symbols_by_id: Dict[str, SymbolInfo] = {s.symbol_id: s for s in symbols}
    local_funcs_by_file: Dict[str, Dict[str, SymbolInfo]] = {}
    methods_by_name: Dict[str, List[SymbolInfo]] = {}
    classes_by_file: Dict[str, Dict[str, SymbolInfo]] = {}

    for sym in symbols:
        if sym.symbol_type in ("function", "async_function"):
            local_funcs_by_file.setdefault(sym.file_path, {})[sym.name] = sym
        elif sym.symbol_type == "class":
            classes_by_file.setdefault(sym.file_path, {})[sym.name] = sym
        elif sym.symbol_type == "method":
            methods_by_name.setdefault(sym.name, []).append(sym)

    edges: List[CallEdgeInfo] = []

    def _visit_calls(
        body: List[ast.stmt],
        caller_id: str,
        file_path: str,
        current_class_id: str | None,
        bindings: ImportBindings,
        local_funcs: Dict[str, SymbolInfo],
        local_classes: Dict[str, SymbolInfo],
        seen_self_vars: Dict[str, str],
    ) -> None:
        # Walk AST inside body without crossing into nested def/class bodies
        def _walk(node: ast.AST) -> None:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return
            if isinstance(node, ast.Call):
                display = _call_display(node)
                arg_count, has_star = _arg_stats(node)
                callee_symbol = display or "<dynamic>"
                target_file: str | None = None
                status = "unresolved"

                if isinstance(node.func, ast.Name):
                    name = node.func.id
                    if name in local_funcs:
                        sym = local_funcs[name]
                        callee_symbol = sym.symbol_id
                        target_file = sym.file_path
                        status = "resolved"
                    elif name in local_classes:
                        sym = local_classes[name]
                        callee_symbol = sym.symbol_id
                        target_file = sym.file_path
                        status = "resolved"
                    elif name in bindings.symbol_imports:
                        tfile, fq = bindings.symbol_imports[name]
                        callee_symbol = fq
                        target_file = tfile
                        status = "resolved" if fq in symbols_by_id else "inferred"

                elif isinstance(node.func, ast.Attribute):
                    attr = node.func.attr
                    if isinstance(node.func.value, ast.Name):
                        obj = node.func.value.id
                        if obj in ("self", "cls") and current_class_id:
                            candidate = f"{current_class_id}.{attr}"
                            if candidate in symbols_by_id:
                                callee_symbol = candidate
                                target_file = symbols_by_id[candidate].file_path
                                status = "resolved"
                        elif obj in bindings.module_aliases:
                            tfile, tmod = bindings.module_aliases[obj]
                            candidate = f"{tmod}.{attr}"
                            callee_symbol = candidate
                            target_file = tfile
                            if candidate in symbols_by_id:
                                status = "resolved"
                            elif tfile is not None:
                                status = "inferred"
                        elif obj in seen_self_vars:
                            cls_id = seen_self_vars[obj]
                            candidate = f"{cls_id}.{attr}"
                            if candidate in symbols_by_id:
                                callee_symbol = candidate
                                target_file = symbols_by_id[candidate].file_path
                                status = "inferred"
                        else:
                            # Unique method-name inference only when unambiguous
                            matches = methods_by_name.get(attr, [])
                            if len(matches) == 1:
                                callee_symbol = matches[0].symbol_id
                                target_file = matches[0].file_path
                                status = "inferred"

                # Track simple constructor assignments like `svc = PaymentService()`
                is_recursive = callee_symbol == caller_id
                edges.append(
                    CallEdgeInfo(
                        caller_symbol=caller_id,
                        callee_symbol=callee_symbol,
                        callee_display=display or callee_symbol,
                        source_file=file_path,
                        target_file=target_file,
                        line_number=getattr(node, "lineno", 1),
                        resolution_status=status,
                        is_recursive=is_recursive,
                        arg_count=arg_count,
                        has_star_args=has_star,
                    )
                )
            for child in ast.iter_child_nodes(node):
                _walk(child)

        for stmt in body:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                if isinstance(stmt.value, ast.Call) and isinstance(stmt.value.func, ast.Name):
                    ctor = stmt.value.func.id
                    if ctor in local_classes:
                        seen_self_vars[stmt.targets[0].id] = local_classes[ctor].symbol_id
                    elif ctor in bindings.symbol_imports:
                        _, fq = bindings.symbol_imports[ctor]
                        if fq in symbols_by_id and symbols_by_id[fq].symbol_type == "class":
                            seen_self_vars[stmt.targets[0].id] = fq
            _walk(stmt)

    seen_edge_keys: Set[tuple[str, str, int]] = set()
    for path, parsed in sorted(repo.modules.items()):
        if parsed.tree is None:
            continue
        mod = parsed.meta.module_name or path.replace("/", ".").removesuffix(".py")
        bindings = bindings_by_file.get(path, ImportBindings())
        local_funcs = local_funcs_by_file.get(path, {})
        local_classes = classes_by_file.get(path, {})

        for node in parsed.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                caller_id = f"{mod}.{node.name}"
                _visit_calls(node.body, caller_id, path, None, bindings, local_funcs, local_classes, {})
            elif isinstance(node, ast.ClassDef):
                cls_id = f"{mod}.{node.name}"
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        caller_id = f"{cls_id}.{item.name}"
                        _visit_calls(item.body, caller_id, path, cls_id, bindings, local_funcs, local_classes, {})

    deduped: List[CallEdgeInfo] = []
    for edge in edges:
        key = (edge.caller_symbol, edge.callee_symbol, edge.line_number)
        if key not in seen_edge_keys:
            seen_edge_keys.add(key)
            deduped.append(edge)
    return deduped
