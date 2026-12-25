"""Deterministic cross-file defect analyzer powered by symbol contracts and call graphs.

Identifies real, evidence-backed cross-file issues such as:
- Unchecked None returns across module boundaries
- Function signature / argument-count mismatches across files
- Suppressed exceptions converted into false-success returns around cross-file calls
"""

import ast
from typing import Dict, List, Set

from app.repository_intelligence.import_resolver import ImportBindings
from app.repository_intelligence.repository_parser import ParsedRepository
from app.schemas.finding import (
    Finding,
    FindingCategory,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.schemas.repository import CallEdgeInfo, SymbolInfo
from app.utils.file_handler import extract_snippet


def _is_guarded_before_use(func_node: ast.AST, var_name: str, use_line: int) -> bool:
    """Return True if var_name appears in a None/truthiness guard prior to use_line."""
    for child in ast.walk(func_node):
        if isinstance(child, ast.If) and child.lineno < use_line:
            test_src = ast.dump(child.test)
            if f"id='{var_name}'" in test_src:
                # e.g., `if user is None:`, `if not user:`, `if user is not None:`, `if user:`
                if isinstance(child.test, ast.Name) and child.test.id == var_name:
                    return True
                if any(tok in test_src for tok in ("Is()", "IsNot()", "Not()", "Eq()", "NotEq()")):
                    return True
    return False


def _find_call_node_at_line(func_node: ast.AST, line: int) -> ast.Call | None:
    for child in ast.walk(func_node):
        if isinstance(child, ast.Call) and getattr(child, "lineno", -1) == line:
            return child
    return None


def _is_dereferenced_without_guard(
    func_node: ast.AST, var_name: str, assign_line: int
) -> tuple[bool, int | None, str]:
    """Detect `var[key]` or `var.attr` after assign_line when var is not None-checked."""
    for child in ast.walk(func_node):
        ln = getattr(child, "lineno", 0)
        if ln <= assign_line:
            continue
        if isinstance(child, ast.Subscript) and isinstance(child.value, ast.Name) and child.value.id == var_name:
            if not _is_guarded_before_use(func_node, var_name, ln):
                return True, ln, f"{var_name}[...]"
        if isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name) and child.value.id == var_name:
            if not _is_guarded_before_use(func_node, var_name, ln):
                return True, ln, f"{var_name}.{child.attr}"
    return False, None, ""


def _returns_success_literal(handler: ast.ExceptHandler) -> bool:
    for stmt in handler.body:
        if isinstance(stmt, ast.Return) and stmt.value is not None:
            if isinstance(stmt.value, ast.Constant) and stmt.value.value is True:
                return True
            if isinstance(stmt.value, ast.Dict):
                for k, v in zip(stmt.value.keys, stmt.value.values):
                    if isinstance(k, ast.Constant) and str(k.value).lower() in ("status", "ok", "success"):
                        if isinstance(v, ast.Constant) and str(v.value).lower() in ("ok", "success", "true", "refunded", "completed"):
                            return True
    return False


def analyze_cross_file_defects(
    repo: ParsedRepository,
    symbols: List[SymbolInfo],
    call_edges: List[CallEdgeInfo],
    bindings_by_file: Dict[str, ImportBindings],
) -> List[Finding]:
    """Run deterministic cross-file checks using extracted contracts and call edges."""
    findings: List[Finding] = []
    symbols_by_id: Dict[str, SymbolInfo] = {s.symbol_id: s for s in symbols}
    counter = 0

    def _add_finding(
        *,
        rule_id: str,
        title: str,
        explanation: str,
        severity: Severity,
        category: FindingCategory,
        source_file: str,
        line_start: int,
        line_end: int,
        why_problematic: str,
        suggested_fix: str,
        confidence: float,
        verification_status: VerificationStatus,
        related_files: List[str],
        related_symbols: List[str],
        evidence: List[str],
    ) -> None:
        nonlocal counter
        counter += 1
        src = repo.modules[source_file].meta.content if source_file in repo.modules else ""
        findings.append(
            Finding(
                id=f"CF-{counter:04d}",
                title=title,
                explanation=explanation,
                severity=severity,
                category=category,
                file_path=source_file,
                line_start=max(1, line_start),
                line_end=max(line_start, line_end),
                code_snippet=extract_snippet(src, line_start, line_end, context=1),
                why_problematic=why_problematic,
                suggested_fix=suggested_fix,
                confidence=round(confidence, 2),
                verification_status=verification_status,
                source=FindingSource.AST,
                sources=["cross_file_ast"],
                rule_id=rule_id,
                is_cross_file=True,
                related_files=sorted(set(related_files)),
                related_symbols=sorted(set(related_symbols)),
                evidence=evidence,
            )
        )

    # 1. Cross-file signature / argument-count mismatch checks
    for edge in call_edges:
        if edge.resolution_status != "resolved" or edge.target_file is None:
            continue
        if edge.target_file == edge.source_file:
            continue
        callee = symbols_by_id.get(edge.callee_symbol)
        if not callee or callee.symbol_type not in ("function", "async_function", "method"):
            continue
        if edge.has_star_args:
            continue

        min_args = int(callee.metadata.get("min_args", 0))
        max_args = callee.metadata.get("max_args")
        has_varargs = bool(callee.metadata.get("has_varargs", False))
        # Also inspect keyword args in AST node to avoid false positives
        caller_mod = repo.modules.get(edge.source_file)
        kw_count = 0
        if caller_mod and caller_mod.tree:
            cnode = _find_call_node_at_line(caller_mod.tree, edge.line_number)
            if cnode is not None:
                kw_count = len([kw for kw in cnode.keywords if kw.arg is not None])
                if any(kw.arg is None for kw in cnode.keywords):
                    continue

        supplied_total = edge.arg_count + kw_count
        if (max_args is not None and not has_varargs and edge.arg_count > int(max_args)):
            _add_finding(
                rule_id="CF-SIGNATURE-MISMATCH",
                title=f"Cross-file signature mismatch calling '{callee.name}'",
                explanation=(
                    f"`{edge.caller_symbol}` calls `{callee.symbol_id}` with {edge.arg_count} positional argument(s), "
                    f"but `{callee.signature}` accepts at most {max_args}."
                ),
                severity=Severity.CRITICAL,
                category=FindingCategory.RUNTIME_EXCEPTION,
                source_file=edge.source_file,
                line_start=edge.line_number,
                line_end=edge.line_number,
                why_problematic="Calling a function across modules with too many positional arguments raises `TypeError` at runtime.",
                suggested_fix=f"Update the call site to match `{callee.signature}` in `{callee.file_path}`.",
                confidence=0.96,
                verification_status=VerificationStatus.VERIFIED,
                related_files=[edge.source_file, callee.file_path],
                related_symbols=[edge.caller_symbol, callee.symbol_id],
                evidence=[
                    f"Caller {edge.source_file}:{edge.line_number} passes {edge.arg_count} positional arg(s).",
                    f"Callee {callee.file_path}:{callee.start_line} defines `{callee.signature}`.",
                ],
            )
        elif supplied_total < min_args:
            _add_finding(
                rule_id="CF-MISSING-ARG",
                title=f"Cross-file call missing required argument(s) for '{callee.name}'",
                explanation=(
                    f"`{edge.caller_symbol}` supplies {supplied_total} argument(s) to `{callee.symbol_id}`, "
                    f"which requires at least {min_args} (`{callee.signature}`)."
                ),
                severity=Severity.CRITICAL,
                category=FindingCategory.RUNTIME_EXCEPTION,
                source_file=edge.source_file,
                line_start=edge.line_number,
                line_end=edge.line_number,
                why_problematic="Missing required arguments raise `TypeError` when this cross-file workflow runs.",
                suggested_fix=f"Pass all required arguments matching `{callee.signature}` in `{callee.file_path}`.",
                confidence=0.94,
                verification_status=VerificationStatus.VERIFIED,
                related_files=[edge.source_file, callee.file_path],
                related_symbols=[edge.caller_symbol, callee.symbol_id],
                evidence=[
                    f"Caller {edge.source_file}:{edge.line_number} supplies {supplied_total} arg(s).",
                    f"Callee {callee.file_path}:{callee.start_line} requires >= {min_args} arg(s).",
                ],
            )

    # 2. Cross-file unchecked None return dereference
    reported_none_pairs: Set[tuple[str, int, str]] = set()
    for path, parsed in sorted(repo.modules.items()):
        if parsed.tree is None:
            continue
        bindings = bindings_by_file.get(path)
        if not bindings:
            continue
        mod = parsed.meta.module_name

        for func in ast.walk(parsed.tree):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            caller_id = f"{mod}.{func.name}"

            for stmt in ast.walk(func):
                if (
                    isinstance(stmt, ast.Assign)
                    and len(stmt.targets) == 1
                    and isinstance(stmt.targets[0], ast.Name)
                    and isinstance(stmt.value, ast.Call)
                ):
                    var_name = stmt.targets[0].id
                    call = stmt.value
                    callee_id = None
                    if isinstance(call.func, ast.Name) and call.func.id in bindings.symbol_imports:
                        callee_id = bindings.symbol_imports[call.func.id][1]
                    elif isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
                        alias = call.func.value.id
                        if alias in bindings.module_aliases:
                            _, tmod = bindings.module_aliases[alias]
                            callee_id = f"{tmod}.{call.func.attr}"

                    if not callee_id or callee_id not in symbols_by_id:
                        continue
                    callee = symbols_by_id[callee_id]
                    if callee.file_path == path or not callee.metadata.get("can_return_none"):
                        continue

                    bad, use_line, expr = _is_dereferenced_without_guard(func, var_name, stmt.lineno)
                    if bad and use_line is not None:
                        key = (path, use_line, callee_id)
                        if key in reported_none_pairs:
                            continue
                        reported_none_pairs.add(key)
                        _add_finding(
                            rule_id="CF-UNCHECKED-NONE-RETURN",
                            title=f"Unchecked None return from '{callee.name}' across modules",
                            explanation=(
                                f"`{callee.symbol_id}` in `{callee.file_path}` can return `None`, but `{caller_id}` "
                                f"assigns the result to `{var_name}` on line {stmt.lineno} and dereferences `{expr}` "
                                f"on line {use_line} without checking for `None`."
                            ),
                            severity=Severity.HIGH,
                            category=FindingCategory.RUNTIME_EXCEPTION,
                            source_file=path,
                            line_start=stmt.lineno,
                            line_end=use_line,
                            why_problematic="When the callee returns `None` (e.g., failed auth or missing record), dereferencing it raises `TypeError` or `AttributeError` and can bypass failure handling.",
                            suggested_fix=f"Guard against `None` immediately after calling `{callee.name}()` (e.g., `if {var_name} is None: raise ValueError(...)` or return an error response).",
                            confidence=0.91,
                            verification_status=VerificationStatus.VERIFIED,
                            related_files=[path, callee.file_path],
                            related_symbols=[caller_id, callee.symbol_id],
                            evidence=[
                                f"Callee `{callee.symbol_id}` ({callee.file_path}:{callee.start_line}-{callee.end_line}) can return `None`.",
                                f"Caller `{caller_id}` ({path}:{use_line}) accesses `{expr}` without a `None` guard.",
                            ],
                        )

    # 3. Cross-file error suppression returning false success
    cross_call_lines_by_file: Dict[str, Dict[int, CallEdgeInfo]] = {}
    for edge in call_edges:
        if edge.target_file and edge.target_file != edge.source_file and edge.resolution_status == "resolved":
            cross_call_lines_by_file.setdefault(edge.source_file, {})[edge.line_number] = edge

    for path, parsed in sorted(repo.modules.items()):
        if parsed.tree is None or path not in cross_call_lines_by_file:
            continue
        file_cross_calls = cross_call_lines_by_file[path]
        for node in ast.walk(parsed.tree):
            if not isinstance(node, ast.Try):
                continue
            involved_edges = [
                file_cross_calls[getattr(sub, "lineno", -1)]
                for sub in ast.walk(ast.Module(body=node.body, type_ignores=[]))
                if getattr(sub, "lineno", -1) in file_cross_calls
            ]
            if not involved_edges:
                continue
            for handler in node.handlers:
                if handler.type is None or ast.unparse(handler.type) in ("Exception", "BaseException"):
                    if _returns_success_literal(handler):
                        edge = involved_edges[0]
                        _add_finding(
                            rule_id="CF-FALSE-SUCCESS-ON-ERROR",
                            title=f"Cross-file failure from '{edge.callee_display}' masked as success",
                            explanation=(
                                f"An exception raised by cross-file call `{edge.callee_symbol}` is caught by a broad "
                                f"except handler on line {handler.lineno} that returns a success value instead of propagating or reporting failure."
                            ),
                            severity=Severity.HIGH,
                            category=FindingCategory.POOR_ERROR_HANDLING,
                            source_file=path,
                            line_start=handler.lineno,
                            line_end=handler.end_lineno or handler.lineno,
                            why_problematic="Upstream callers treat failed cross-service operations (like refunds or persistence) as completed, causing silent state corruption.",
                            suggested_fix="Catch the specific expected exception, log diagnostic context, and either re-raise or return an explicit failure status.",
                            confidence=0.89,
                            verification_status=VerificationStatus.VERIFIED,
                            related_files=[path, edge.target_file or path],
                            related_symbols=[edge.caller_symbol, edge.callee_symbol],
                            evidence=[
                                f"Cross-file call `{edge.callee_symbol}` ({edge.source_file}:{edge.line_number}) executes inside try block.",
                                f"Broad except handler ({path}:{handler.lineno}) returns a success indicator.",
                            ],
                        )

    return findings
