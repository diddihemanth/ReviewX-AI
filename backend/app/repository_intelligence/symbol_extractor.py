"""Python AST symbol extractor with stable identifiers and contract metadata."""

import ast
from typing import Any, Dict, List, Optional

from app.repository_intelligence.repository_parser import ParsedModule
from app.schemas.repository import SymbolInfo


def _safe_unparse(node: Optional[ast.AST]) -> str:
    if node is None:
        return ""
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _build_signature(func: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, Dict[str, Any]]:
    args = func.args
    parts: List[str] = []
    pos_args = list(args.posonlyargs) + list(args.args)
    num_pos = len(pos_args)
    num_defaults = len(args.defaults)
    first_default_idx = num_pos - num_defaults

    for idx, arg in enumerate(pos_args):
        piece = arg.arg
        if arg.annotation:
            piece += f": {_safe_unparse(arg.annotation)}"
        if idx >= first_default_idx:
            default_node = args.defaults[idx - first_default_idx]
            piece += f" = {_safe_unparse(default_node)}"
        parts.append(piece)

    if args.vararg:
        v = f"*{args.vararg.arg}"
        if args.vararg.annotation:
            v += f": {_safe_unparse(args.vararg.annotation)}"
        parts.append(v)
    elif args.kwonlyargs:
        parts.append("*")

    required_kwonly: List[str] = []
    for kw_arg, kw_default in zip(args.kwonlyargs, args.kw_defaults):
        piece = kw_arg.arg
        if kw_arg.annotation:
            piece += f": {_safe_unparse(kw_arg.annotation)}"
        if kw_default is not None:
            piece += f" = {_safe_unparse(kw_default)}"
        else:
            required_kwonly.append(kw_arg.arg)
        parts.append(piece)

    if args.kwarg:
        k = f"**{args.kwarg.arg}"
        if args.kwarg.annotation:
            k += f": {_safe_unparse(args.kwarg.annotation)}"
        parts.append(k)

    ret = f" -> {_safe_unparse(func.returns)}" if func.returns else ""
    prefix = "async def " if isinstance(func, ast.AsyncFunctionDef) else ""
    signature = f"{prefix}{func.name}({', '.join(parts)}){ret}"

    # Count non-self/cls positional parameters for cross-file contract checks
    effective_pos = pos_args
    if effective_pos and effective_pos[0].arg in ("self", "cls"):
        effective_pos = effective_pos[1:]
    min_pos = max(0, len(effective_pos) - num_defaults)
    max_pos = None if args.vararg is not None else len(effective_pos)

    contract = {
        "min_args": min_pos,
        "max_args": max_pos,
        "has_varargs": args.vararg is not None,
        "has_kwargs": args.kwarg is not None,
        "required_kwonly": required_kwonly,
        "param_names": [a.arg for a in effective_pos],
    }
    return signature, contract


def _analyze_return_contract(func: ast.FunctionDef | ast.AsyncFunctionDef) -> Dict[str, Any]:
    """Detect whether a function can explicitly or implicitly return None."""
    returns_none_explicit = False
    has_non_none_return = False
    raises_types: List[str] = []

    for child in ast.walk(func):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child is not func:
            continue
        if isinstance(child, ast.Return):
            if child.value is None:
                returns_none_explicit = True
            elif isinstance(child.value, ast.Constant) and child.value.value is None:
                returns_none_explicit = True
            else:
                has_non_none_return = True
        elif isinstance(child, ast.Raise) and child.exc is not None:
            if isinstance(child.exc, ast.Call):
                raises_types.append(_safe_unparse(child.exc.func))
            else:
                raises_types.append(_safe_unparse(child.exc))

    # Check if top-level body falls through without guaranteed return
    implicit_none = has_non_none_return and not _body_always_returns(func.body)
    return_annotation = _safe_unparse(func.returns)
    optional_annotated = "Optional[" in return_annotation or "| None" in return_annotation or "None |" in return_annotation

    return {
        "can_return_none": returns_none_explicit or implicit_none or optional_annotated,
        "returns_none_explicit": returns_none_explicit,
        "implicit_none_fallthrough": implicit_none,
        "optional_annotated": optional_annotated,
        "raises": sorted(set(r for r in raises_types if r)),
        "return_annotation": return_annotation or None,
    }


def _body_always_returns(stmts: List[ast.stmt]) -> bool:
    for stmt in stmts:
        if isinstance(stmt, (ast.Return, ast.Raise)):
            return True
        if isinstance(stmt, ast.If) and stmt.orelse:
            if _body_always_returns(stmt.body) and _body_always_returns(stmt.orelse):
                return True
        if isinstance(stmt, ast.Try):
            if _body_always_returns(stmt.body) and all(_body_always_returns(h.body) for h in stmt.handlers):
                return True
    return False


def _collect_direct_refs(node: ast.AST) -> List[str]:
    refs = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            if isinstance(child.func, ast.Name):
                refs.add(child.func.id)
            elif isinstance(child.func, ast.Attribute):
                refs.add(_safe_unparse(child.func))
    return sorted(refs)


def extract_symbols_for_module(parsed: ParsedModule) -> List[SymbolInfo]:
    """Extract functions, classes, methods, imports, and globals with stable IDs."""
    if parsed.tree is None:
        return []

    mod = parsed.meta.module_name or parsed.meta.path.replace("/", ".").removesuffix(".py")
    path = parsed.meta.path
    symbols: List[SymbolInfo] = []

    for node in parsed.tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sig, contract = _build_signature(node)
            ret_info = _analyze_return_contract(node)
            decorators = [f"@{_safe_unparse(d)}" for d in node.decorator_list]
            symbols.append(
                SymbolInfo(
                    symbol_id=f"{mod}.{node.name}",
                    symbol_type="async_function" if isinstance(node, ast.AsyncFunctionDef) else "function",
                    file_path=path,
                    name=node.name,
                    parent_symbol=mod,
                    signature=sig,
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    decorators=decorators,
                    docstring=ast.get_docstring(node),
                    dependencies=_collect_direct_refs(node),
                    metadata={**contract, **ret_info},
                )
            )

        elif isinstance(node, ast.ClassDef):
            bases = [_safe_unparse(b) for b in node.bases]
            decorators = [f"@{_safe_unparse(d)}" for d in node.decorator_list]
            cls_id = f"{mod}.{node.name}"
            symbols.append(
                SymbolInfo(
                    symbol_id=cls_id,
                    symbol_type="class",
                    file_path=path,
                    name=node.name,
                    parent_symbol=mod,
                    signature=f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}",
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    decorators=decorators,
                    docstring=ast.get_docstring(node),
                    dependencies=[b for b in bases if b],
                    metadata={"bases": bases},
                )
            )

            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    sig, contract = _build_signature(item)
                    ret_info = _analyze_return_contract(item)
                    m_decs = [f"@{_safe_unparse(d)}" for d in item.decorator_list]
                    symbols.append(
                        SymbolInfo(
                            symbol_id=f"{cls_id}.{item.name}",
                            symbol_type="method",
                            file_path=path,
                            name=item.name,
                            parent_symbol=cls_id,
                            signature=sig,
                            start_line=item.lineno,
                            end_line=item.end_lineno or item.lineno,
                            decorators=m_decs,
                            docstring=ast.get_docstring(item),
                            dependencies=_collect_direct_refs(item),
                            metadata={**contract, **ret_info, "is_method": True},
                        )
                    )

        elif isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name
                symbols.append(
                    SymbolInfo(
                        symbol_id=f"{mod}.import:{local}@{node.lineno}",
                        symbol_type="import",
                        file_path=path,
                        name=local,
                        parent_symbol=mod,
                        signature=f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else ""),
                        start_line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        dependencies=[alias.name],
                        metadata={"module": alias.name, "alias": alias.asname},
                    )
                )

        elif isinstance(node, ast.ImportFrom):
            target = ("." * (node.level or 0)) + (node.module or "")
            names = [a.name for a in node.names]
            symbols.append(
                SymbolInfo(
                    symbol_id=f"{mod}.from:{target}:{','.join(names)}@{node.lineno}",
                    symbol_type="import",
                    file_path=path,
                    name=target or ".",
                    parent_symbol=mod,
                    signature=f"from {target} import {', '.join(names)}",
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    dependencies=[target] if target else [],
                    metadata={"level": node.level or 0, "module": node.module or "", "names": names},
                )
            )

        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    symbols.append(
                        SymbolInfo(
                            symbol_id=f"{mod}.{tgt.id}",
                            symbol_type="global",
                            file_path=path,
                            name=tgt.id,
                            parent_symbol=mod,
                            signature=f"{tgt.id} = {_safe_unparse(node.value)[:80]}",
                            start_line=node.lineno,
                            end_line=node.end_lineno or node.lineno,
                            metadata={"is_constant": tgt.id.isupper()},
                        )
                    )

        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            ann = _safe_unparse(node.annotation)
            symbols.append(
                SymbolInfo(
                    symbol_id=f"{mod}.{node.target.id}",
                    symbol_type="global",
                    file_path=path,
                    name=node.target.id,
                    parent_symbol=mod,
                    signature=f"{node.target.id}: {ann}",
                    start_line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    metadata={"is_constant": node.target.id.isupper(), "annotation": ann},
                )
            )

    return symbols
