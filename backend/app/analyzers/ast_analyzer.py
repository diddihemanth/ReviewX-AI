"""Deterministic Python AST analyzer detecting defects, risks, and complexity."""

import ast
import builtins
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from app.schemas.finding import (
    Finding,
    FindingCategory,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.schemas.review import ComplexityMetric
from app.utils.file_handler import ExtractedFile, extract_snippet


_BUILTIN_NAMES: Set[str] = set(dir(builtins)) | {
    "__name__",
    "__file__",
    "__doc__",
    "__package__",
    "__all__",
    "__debug__",
    "__annotations__",
    "__spec__",
    "__loader__",
    "__cached__",
}

# Explicit Phase 8 rule registry separating confirmed defects, potential risks, and code-quality observations.
RULE_CLASSIFICATION: Dict[str, str] = {
    "AST-SYNTAX-ERROR": "confirmed_defect",
    "AST-SQLI": "confirmed_defect",
    "AST-TRUTHY-OR": "confirmed_defect",
    "AST-TAUTOLOGY-RANGE": "confirmed_defect",
    "AST-DUPLICATE-BRANCH": "confirmed_defect",
    "AST-SHADOWED-ELIF": "confirmed_defect",
    "AST-DIV-BY-ZERO-CONST": "confirmed_defect",
    "AST-DANGEROUS-EVAL": "confirmed_defect",
    "AST-SHELL-INJECTION": "confirmed_defect",
    "AST-OS-SYSTEM": "confirmed_defect",
    "AST-UNSAFE-DESERIALIZE": "confirmed_defect",
    "AST-YAML-LOAD": "confirmed_defect",
    "AST-UNREACHABLE": "confirmed_defect",
    "AST-UNDEFINED-NAME": "potential_risk",
    "AST-UNINITIALIZED-VAR": "potential_risk",
    "AST-DIV-BY-ZERO-LEN": "potential_risk",
    "AST-DIV-BY-ZERO-PARAM": "potential_risk",
    "AST-INEFFICIENT-LOOP": "potential_risk",
    "AST-WEAK-HASH": "potential_risk",
    "AST-BARE-EXCEPT": "potential_risk",
    "AST-SILENT-EXCEPT": "potential_risk",
    "AST-COMPLEXITY": "code_quality_observation",
    "AST-MUTABLE-DEFAULT": "code_quality_observation",
}


@dataclass
class ASTAnalysisResult:
    findings: List[Finding]
    complexity: ComplexityMetric
    parse_ok: bool


def _call_name(node: ast.Call) -> str:
    """Resolve dotted name for a call expression (e.g. 'subprocess.run')."""
    parts: List[str] = []
    cur = node.func
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def _is_dynamic_string(node: ast.AST) -> bool:
    """Return True if an expression builds a string dynamically from variables."""
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(v, ast.FormattedValue) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == "format":
            return True
    return False


def _is_sql_variable_dynamic(node: ast.AST, tainted_vars: Set[str]) -> bool:
    if _is_dynamic_string(node):
        return True
    if isinstance(node, ast.Name) and node.id in tainted_vars:
        return True
    return False


def _expr_text(source: str, node: ast.AST) -> str:
    segment = ast.get_source_segment(source, node)
    return segment.strip() if segment else ""


def _cyclomatic_complexity(node: ast.AST) -> int:
    """Compute a lightweight McCabe-style cyclomatic complexity for a function."""
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.With, ast.AsyncWith)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
    return score


def _max_nesting_depth(node: ast.AST, current: int = 0) -> int:
    max_depth = current
    nesting_nodes = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith)
    for child in ast.iter_child_nodes(node):
        next_depth = current + 1 if isinstance(child, nesting_nodes) else current
        max_depth = max(max_depth, _max_nesting_depth(child, next_depth))
    return max_depth


def _block_always_exits(stmts: List[ast.stmt]) -> bool:
    """Return True if executing stmts definitely exits the enclosing block."""
    for stmt in stmts:
        if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            return True
        if isinstance(stmt, ast.If) and stmt.orelse:
            if _block_always_exits(stmt.body) and _block_always_exits(stmt.orelse):
                return True
    return False


def _collect_assigned_names(stmts: List[ast.stmt]) -> Set[str]:
    names: Set[str] = set()
    for stmt in stmts:
        for child in ast.walk(stmt):
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                names.add(child.id)
    return names


def _collect_loaded_names_top_level(node: ast.AST) -> List[ast.Name]:
    """Collect Name Load nodes in a statement excluding nested scopes."""
    loads: List[ast.Name] = []

    def _walk(cur: ast.AST) -> None:
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(cur, ast.Name) and isinstance(cur.ctx, ast.Load):
            loads.append(cur)
        for child in ast.iter_child_nodes(cur):
            _walk(child)

    _walk(node)
    return loads


def _collect_target_names(target: ast.AST, out: Set[str]) -> None:
    """Extract all variable names bound by an assignment, for, with, or walrus target."""
    if isinstance(target, ast.Name):
        out.add(target.id)
    elif isinstance(target, (ast.Tuple, ast.List, ast.Starred)):
        for sub in ast.iter_child_nodes(target):
            _collect_target_names(sub, out)
    elif isinstance(target, ast.NamedExpr):
        out.add(target.target.id)


def _collect_arg_names(args: ast.arguments, out: Set[str]) -> None:
    for arg in list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs):
        out.add(arg.arg)
    if args.vararg:
        out.add(args.vararg.arg)
    if args.kwarg:
        out.add(args.kwarg.arg)


def _collect_bindings_in_stmts(stmts: List[ast.stmt], out: Set[str]) -> None:
    """Collect all bindings introduced inside a single lexical scope (never descending into nested def/class/lambda)."""
    def _walk(node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(node.name)
            return
        if isinstance(node, ast.Lambda):
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.add(alias.asname or alias.name.split(".")[0])
            return
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    out.add(alias.asname or alias.name)
            return
        if isinstance(node, ast.Assign):
            for t in node.targets:
                _collect_target_names(t, out)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out.add(node.target.id)
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            out.add(node.target.id)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            _collect_target_names(node.target, out)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    _collect_target_names(item.optional_vars, out)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            out.add(node.name)
        elif isinstance(node, ast.NamedExpr):
            out.add(node.target.id)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            out.update(node.names)
        elif hasattr(ast, "MatchAs") and isinstance(node, ast.MatchAs) and node.name:
            out.add(node.name)
        elif hasattr(ast, "MatchStar") and isinstance(node, ast.MatchStar) and node.name:
            out.add(node.name)
        elif hasattr(ast, "MatchMapping") and isinstance(node, ast.MatchMapping) and node.rest:
            out.add(node.rest)
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            # Comprehension target variables are strictly local to the comprehension; do not leak outward
            return
        for child in ast.iter_child_nodes(node):
            _walk(child)

    for stmt in stmts:
        _walk(stmt)


def _collect_module_definitions(tree: ast.Module) -> Set[str]:
    defined: Set[str] = set(_BUILTIN_NAMES)
    _collect_bindings_in_stmts(tree.body, defined)
    return defined


def _collect_func_own_defs(func: ast.FunctionDef | ast.AsyncFunctionDef) -> Set[str]:
    local_defs: Set[str] = set()
    _collect_arg_names(func.args, local_defs)
    _collect_bindings_in_stmts(func.body, local_defs)
    return local_defs


def _scope_uses_dynamic_namespace(func: ast.AST) -> bool:
    """Detect exec/eval/globals/locals calls that can inject or inspect bindings dynamically."""
    for child in ast.walk(func):
        if isinstance(child, ast.Call):
            cn = _call_name(child)
            if cn in ("eval", "exec", "locals", "globals", "vars"):
                return True
    return False


def _has_star_import(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.ImportFrom) and any(a.name == "*" for a in node.names)
        for node in ast.walk(tree)
    )


def _extract_simple_numeric_bound(test: ast.expr) -> Optional[Tuple[str, str, float]]:
    """Parse expressions like `score >= 50` into (var_name, op_str, numeric_value)."""
    if (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and len(test.comparators) == 1
        and isinstance(test.left, ast.Name)
        and isinstance(test.comparators[0], ast.Constant)
        and isinstance(test.comparators[0].value, (int, float))
        and not isinstance(test.comparators[0].value, bool)
    ):
        op = test.ops[0]
        if isinstance(op, ast.GtE):
            return (test.left.id, ">=", float(test.comparators[0].value))
        if isinstance(op, ast.Gt):
            return (test.left.id, ">", float(test.comparators[0].value))
        if isinstance(op, ast.LtE):
            return (test.left.id, "<=", float(test.comparators[0].value))
        if isinstance(op, ast.Lt):
            return (test.left.id, "<", float(test.comparators[0].value))
    return None


def _is_shadowed_bound(
    prev: Tuple[str, str, float], curr: Tuple[str, str, float]
) -> bool:
    var1, op1, val1 = prev
    var2, op2, val2 = curr
    if var1 != var2:
        return False
    if op1 in (">=", ">") and op2 in (">=", ">"):
        if op1 == ">=" and val2 >= val1:
            return True
        if op1 == ">" and val2 > val1:
            return True
        if op1 == ">" and op2 == ">" and val2 == val1:
            return True
    if op1 in ("<=", "<") and op2 in ("<=", "<"):
        if op1 == "<=" and val2 <= val1:
            return True
        if op1 == "<" and val2 < val1:
            return True
        if op1 == "<" and op2 == "<" and val2 == val1:
            return True
    return False


def _is_tautological_range_or(node: ast.BoolOp) -> bool:
    """Detect expressions like `x > 0 or x <= 100` where both cover all reals."""
    if not isinstance(node.op, ast.Or) or len(node.values) < 2:
        return False
    bounds = [_extract_simple_numeric_bound(v) for v in node.values]
    valid = [b for b in bounds if b is not None]
    for i in range(len(valid)):
        for j in range(i + 1, len(valid)):
            v1, op1, val1 = valid[i]
            v2, op2, val2 = valid[j]
            if v1 != v2:
                continue
            if (op1 in (">", ">=") and op2 in ("<", "<=") and val1 < val2) or (
                op2 in (">", ">=") and op1 in ("<", "<=") and val2 < val1
            ):
                return True
            if (op1 == ">=" and op2 == "<=" and val1 == val2) or (
                op2 == ">=" and op1 == "<=" and val1 == val2
            ):
                return True
    return False


def _function_guards_denominator(func_node: ast.AST, denom_expr: str) -> bool:
    """Check whether a function contains a plausible zero/empty guard on denom_expr."""
    for child in ast.walk(func_node):
        if isinstance(child, ast.If):
            seg = ast.dump(child.test)
            # Check for `if x == 0`, `if not x`, `if x <= 0`, `if x > 0`, `if x != 0`
            target_id = denom_expr
            if denom_expr.startswith("len(") and denom_expr.endswith(")"):
                target_id = denom_expr[4:-1].strip()
            if f"id='{target_id}'" in seg:
                if any(tok in seg for tok in ("Eq()", "NotEq()", "Gt()", "LtE()", "Not()")):
                    return True
                if isinstance(child.test, ast.Name) and child.test.id == target_id:
                    return True
        if isinstance(child, ast.IfExp):
            seg = ast.dump(child.test)
            if f"id='{denom_expr}'" in seg:
                return True
    return False


class _FileASTInspector:
    def __init__(self, file: ExtractedFile, tree: ast.Module):
        self.file = file
        self.tree = tree
        self.source = file.content
        self.findings: List[Finding] = []
        self._counter = 0
        self._tautology_lines: Set[int] = set()
        self.module_defs = _collect_module_definitions(tree)
        self.has_star_import = _has_star_import(tree)
        self.module_uses_dynamic = _scope_uses_dynamic_namespace(tree)
        self._func_enclosing_defs: Dict[int, Set[str]] = {}
        self._compute_enclosing_scopes(tree.body, enclosing_defs=set(self.module_defs))

    def _compute_enclosing_scopes(self, stmts: List[ast.stmt], enclosing_defs: Set[str]) -> None:
        """Build Python LEGB enclosing scope maps for every nested function (skipping ClassDef bodies for methods)."""
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._func_enclosing_defs[id(stmt)] = set(enclosing_defs)
                child_env = set(enclosing_defs) | _collect_func_own_defs(stmt)
                self._compute_enclosing_scopes(stmt.body, child_env)
            elif isinstance(stmt, ast.ClassDef):
                # Per Python LEGB, class-level names are NOT directly visible inside methods
                self._compute_enclosing_scopes(stmt.body, enclosing_defs)
            else:
                for child_list_attr in ("body", "orelse", "finalbody"):
                    sub = getattr(stmt, child_list_attr, None)
                    if isinstance(sub, list) and sub and isinstance(sub[0], ast.stmt):
                        self._compute_enclosing_scopes(sub, enclosing_defs)
                if isinstance(stmt, ast.Try):
                    for handler in stmt.handlers:
                        self._compute_enclosing_scopes(handler.body, enclosing_defs)

    def _add(
        self,
        *,
        rule_id: str,
        title: str,
        explanation: str,
        severity: Severity,
        category: FindingCategory,
        line_start: int,
        line_end: Optional[int] = None,
        why_problematic: str,
        suggested_fix: str,
        confidence: float,
        verification_status: VerificationStatus = VerificationStatus.VERIFIED,
    ) -> None:
        self._counter += 1
        end = max(line_start, line_end or line_start)
        snippet = extract_snippet(self.source, line_start, end, context=1)
        self.findings.append(
            Finding(
                id=f"AST-{self._counter:04d}",
                title=title,
                explanation=explanation,
                severity=severity,
                category=category,
                file_path=self.file.path,
                line_start=line_start,
                line_end=end,
                code_snippet=snippet,
                why_problematic=why_problematic,
                suggested_fix=suggested_fix,
                confidence=round(min(max(confidence, 0.0), 1.0), 2),
                verification_status=verification_status,
                source=FindingSource.AST,
                sources=["ast"],
                rule_id=rule_id,
                defect_classification=RULE_CLASSIFICATION.get(rule_id, "potential_risk"),
            )
        )

    def run(self) -> List[Finding]:
        self._check_statements(self.tree.body, scope_func=None)
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._inspect_function(node)
        self._inspect_global_patterns(self.tree)
        return self.findings

    def _inspect_function(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        # Complexity indicator (Phase 8: code-quality observation, NEVER a confirmed bug)
        complexity = _cyclomatic_complexity(func)
        if complexity >= 10:
            self._add(
                rule_id="AST-COMPLEXITY",
                title=f"High cyclomatic complexity in '{func.name}' ({complexity})",
                explanation=(
                    f"Function '{func.name}' has an estimated cyclomatic complexity of {complexity}, "
                    "which increases testing surface and maintainability cost."
                ),
                severity=Severity.LOW if complexity < 15 else Severity.MEDIUM,
                category=FindingCategory.CODE_QUALITY,
                line_start=func.lineno,
                line_end=func.lineno,
                why_problematic="Deeply branching functions are harder to reason about, review, and maintain safely (observation, not a confirmed defect).",
                suggested_fix="Extract cohesive sub-steps into smaller helper functions with clear single responsibilities.",
                confidence=0.90,
                verification_status=VerificationStatus.POTENTIAL_RISK,
            )

        # Mutable default arguments
        all_defaults = list(func.args.defaults) + [d for d in func.args.kw_defaults if d is not None]
        for default in all_defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)) or (
                isinstance(default, ast.Call) and _call_name(default) in ("list", "dict", "set")
            ):
                self._add(
                    rule_id="AST-MUTABLE-DEFAULT",
                    title=f"Mutable default argument in '{func.name}'",
                    explanation=(
                        f"Function '{func.name}' uses a mutable literal as a default argument "
                        f"(`{_expr_text(self.source, default)}`)."
                    ),
                    severity=Severity.MEDIUM,
                    category=FindingCategory.CODE_QUALITY,
                    line_start=func.lineno,
                    line_end=default.end_lineno or func.lineno,
                    why_problematic="Default argument objects are evaluated once at function definition and shared across all calls, causing state leakage.",
                    suggested_fix="Use `None` as the default value and initialize a fresh list/dict/set inside the function body.",
                    confidence=0.97,
                    verification_status=VerificationStatus.VERIFIED,
                )

        # Unreachable statements and conditional/block checks
        self._check_statements(func.body, scope_func=func)

        # Potentially uninitialized local variable check (simple branch-assignment heuristic)
        self._check_maybe_uninitialized(func)

        # Undefined variable heuristic
        self._check_undefined_names(func)

        # Division by zero risk inside function
        self._check_divisions(func)

        # Quadratic / cubic nested loop indicator
        self._check_nested_loops(func)

    def _check_statements(
        self, stmts: List[ast.stmt], scope_func: Optional[ast.FunctionDef | ast.AsyncFunctionDef]
    ) -> None:
        # Track variables tainted by dynamic string construction inside the block
        tainted_sql_vars: Set[str] = set()
        for idx, stmt in enumerate(stmts):
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                if _is_dynamic_string(stmt.value):
                    tainted_sql_vars.add(stmt.targets[0].id)

            # Check SQL execution on tainted variable in same block
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                call = stmt.value
                cname = _call_name(call)
                if cname.endswith(".execute") and call.args:
                    first_arg = call.args[0]
                    if _is_sql_variable_dynamic(first_arg, tainted_sql_vars):
                        self._add(
                            rule_id="AST-SQLI",
                            title="Potential SQL injection via dynamic query string",
                            explanation=(
                                f"Database call `{cname}()` receives a dynamically formatted SQL string "
                                "instead of a parameterized query."
                            ),
                            severity=Severity.CRITICAL,
                            category=FindingCategory.SECURITY_VULNERABILITY,
                            line_start=stmt.lineno,
                            line_end=stmt.end_lineno or stmt.lineno,
                            why_problematic="Interpolating untrusted input directly into SQL allows attackers to alter query logic, exfiltrate data, or modify records.",
                            suggested_fix="Use parameterized placeholders (e.g., `cursor.execute('SELECT ... WHERE username = ?', (username,))`).",
                            confidence=0.91,
                            verification_status=VerificationStatus.VERIFIED,
                        )

            # Unreachable code check
            if idx < len(stmts) - 1:
                exits = isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)) or (
                    isinstance(stmt, ast.If)
                    and bool(stmt.orelse)
                    and _block_always_exits(stmt.body)
                    and _block_always_exits(stmt.orelse)
                )
                if exits:
                    nxt = stmts[idx + 1]
                    self._add(
                        rule_id="AST-UNREACHABLE",
                        title="Unreachable code detected after terminating statement",
                        explanation=(
                            f"Statement on line {nxt.lineno} can never execute because all preceding paths "
                            "already return, raise, break, or continue."
                        ),
                        severity=Severity.LOW,
                        category=FindingCategory.CODE_QUALITY,
                        line_start=nxt.lineno,
                        line_end=nxt.end_lineno or nxt.lineno,
                        why_problematic="Dead code misleads maintainers and often signals an accidental early return or incomplete refactor.",
                        suggested_fix="Remove the unreachable statement or restructure the control flow so it executes on the intended branch.",
                        confidence=0.96,
                        verification_status=VerificationStatus.VERIFIED,
                    )
                    break

            # Recurse into child blocks
            if isinstance(stmt, ast.If):
                self._check_if_chain(stmt)
                self._check_statements(stmt.body, scope_func)
                # Walk orelse carefully so elif chains aren't double-checked at the chain level
                if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                    self._check_statements(stmt.orelse[0].body, scope_func)
                    self._check_statements(stmt.orelse[0].orelse, scope_func)
                else:
                    self._check_statements(stmt.orelse, scope_func)
            elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
                self._check_statements(stmt.body, scope_func)
                self._check_statements(stmt.orelse, scope_func)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                self._check_statements(stmt.body, scope_func)
            elif isinstance(stmt, ast.Try):
                self._check_statements(stmt.body, scope_func)
                for handler in stmt.handlers:
                    self._check_except_handler(handler)
                    self._check_statements(handler.body, scope_func)
                self._check_statements(stmt.orelse, scope_func)
                self._check_statements(stmt.finalbody, scope_func)

    def _check_if_chain(self, node: ast.If) -> None:
        seen_bounds: List[Tuple[str, str, float]] = []
        seen_dumps: Set[str] = set()
        current: Optional[ast.If] = node

        while isinstance(current, ast.If):
            test = current.test
            # Always-truthy `or` with literal string/non-empty constant: e.g. `tier == "gold" or "platinum"`
            if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
                for val in test.values:
                    if isinstance(val, ast.Constant) and bool(val.value) is True:
                        if isinstance(val.value, (str, bytes, int, float, bool)):
                            self._add(
                                rule_id="AST-TRUTHY-OR",
                                title="Always-truthy literal in boolean 'or' condition",
                                explanation=(
                                    f"Condition `{_expr_text(self.source, test)}` contains a truthy literal "
                                    f"({val.value!r}) as a standalone 'or' operand, so the branch always evaluates to True."
                                ),
                                severity=Severity.HIGH,
                                category=FindingCategory.INCORRECT_CONDITIONAL,
                                line_start=current.lineno,
                                line_end=test.end_lineno or current.lineno,
                                why_problematic="Python evaluates `'gold' or 'platinum'` as truthy rather than comparing both literals to the left-hand variable, breaking conditional logic.",
                                suggested_fix="Compare explicitly or use membership testing: e.g., `if tier in ('gold', 'platinum'):`.",
                                confidence=0.98,
                                verification_status=VerificationStatus.VERIFIED,
                            )
                            break

                if _is_tautological_range_or(test):
                    self._tautology_lines.add(test.lineno)
                    self._add(
                        rule_id="AST-TAUTOLOGY-RANGE",
                        title="Tautological numeric range condition using 'or'",
                        explanation=(
                            f"Expression `{_expr_text(self.source, test)}` is always True for any numeric value "
                            "because the two bounds overlap to cover the entire number line."
                        ),
                        severity=Severity.MEDIUM,
                        category=FindingCategory.INCORRECT_CONDITIONAL,
                        line_start=current.lineno,
                        line_end=test.end_lineno or current.lineno,
                        why_problematic="Validation checks using 'or' instead of 'and' silently accept out-of-range values.",
                        suggested_fix="Replace `or` with `and` (or chained comparison like `0 < value <= 100`).",
                        confidence=0.94,
                        verification_status=VerificationStatus.VERIFIED,
                    )

            # Duplicate condition in if/elif chain
            dump = ast.dump(test)
            if dump in seen_dumps:
                self._add(
                    rule_id="AST-DUPLICATE-BRANCH",
                    title="Duplicate condition in if/elif chain",
                    explanation=(
                        f"Condition `{_expr_text(self.source, test)}` duplicates an earlier branch and is unreachable."
                    ),
                    severity=Severity.HIGH,
                    category=FindingCategory.INCORRECT_CONDITIONAL,
                    line_start=current.lineno,
                    line_end=test.end_lineno or current.lineno,
                    why_problematic="The duplicate branch can never execute and typically indicates a copy-paste or logic defect.",
                    suggested_fix="Update the condition to test the intended case or remove the redundant branch.",
                    confidence=0.97,
                    verification_status=VerificationStatus.VERIFIED,
                )
            seen_dumps.add(dump)

            # Shadowed numeric elif condition (e.g., score >= 50 before score >= 85)
            bound = _extract_simple_numeric_bound(test)
            if bound is not None:
                for prev in seen_bounds:
                    if _is_shadowed_bound(prev, bound):
                        self._add(
                            rule_id="AST-SHADOWED-ELIF",
                            title="Shadowed elif condition makes branch unreachable",
                            explanation=(
                                f"Condition `{_expr_text(self.source, test)}` is already subsumed by earlier "
                                f"condition `{prev[0]} {prev[1]} {prev[2]:g}`."
                            ),
                            severity=Severity.HIGH,
                            category=FindingCategory.INCORRECT_CONDITIONAL,
                            line_start=current.lineno,
                            line_end=test.end_lineno or current.lineno,
                            why_problematic="Because the broader threshold is checked first, narrower branches below it can never execute and return wrong classifications.",
                            suggested_fix="Order conditional thresholds from most restrictive to least restrictive (e.g., check `>= 85` before `>= 50`).",
                            confidence=0.95,
                            verification_status=VerificationStatus.VERIFIED,
                        )
                        break
                seen_bounds.append(bound)

            if len(current.orelse) == 1 and isinstance(current.orelse[0], ast.If):
                current = current.orelse[0]
            else:
                break

    def _check_except_handler(self, handler: ast.ExceptHandler) -> None:
        if handler.type is None:
            self._add(
                rule_id="AST-BARE-EXCEPT",
                title="Bare 'except:' clause catches all exceptions",
                explanation="This except handler does not specify an exception type, so it catches BaseException subclasses including SystemExit and KeyboardInterrupt.",
                severity=Severity.MEDIUM,
                category=FindingCategory.POOR_ERROR_HANDLING,
                line_start=handler.lineno,
                line_end=handler.lineno,
                why_problematic="Catching everything masks programming errors and interferes with graceful process termination and debugging.",
                suggested_fix="Catch the narrowest expected exception type (e.g., `except ValueError:` or `except (OSError, KeyError):`) and log or handle it explicitly.",
                confidence=0.98,
                verification_status=VerificationStatus.VERIFIED,
            )
            return

        # Silent pass / continue inside broad exception handler
        if len(handler.body) == 1 and isinstance(handler.body[0], (ast.Pass, ast.Continue)):
            exc_name = _expr_text(self.source, handler.type)
            is_broad = exc_name in ("Exception", "BaseException")
            if is_broad:
                self._add(
                    rule_id="AST-SILENT-EXCEPT",
                    title="Broad exception silently swallowed",
                    explanation=(
                        f"`except {exc_name}:` executes only `{type(handler.body[0]).__name__.lower()}` without logging, re-raising, or handling the failure."
                    ),
                    severity=Severity.MEDIUM,
                    category=FindingCategory.POOR_ERROR_HANDLING,
                    line_start=handler.lineno,
                    line_end=handler.body[0].end_lineno or handler.lineno,
                    why_problematic="Silently suppressing broad exceptions hides runtime bugs, corrupted state, and operational outages.",
                    suggested_fix="Catch specific exceptions and log diagnostic context or re-raise with an appropriate domain error.",
                    confidence=0.94,
                    verification_status=VerificationStatus.VERIFIED,
                )

    def _check_maybe_uninitialized(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        params: Set[str] = {
            a.arg
            for a in (
                list(func.args.posonlyargs)
                + list(func.args.args)
                + list(func.args.kwonlyargs)
            )
        }
        if func.args.vararg:
            params.add(func.args.vararg.arg)
        if func.args.kwarg:
            params.add(func.args.kwarg.arg)

        definitely_assigned: Set[str] = set(params)
        maybe_assigned: Dict[str, int] = {}

        for stmt in func.body:
            # Check reads of variables that were only assigned conditionally earlier
            for load in _collect_loaded_names_top_level(stmt):
                if load.id in maybe_assigned and load.id not in definitely_assigned:
                    self._add(
                        rule_id="AST-UNINITIALIZED-VAR",
                        title=f"Potentially uninitialized variable '{load.id}'",
                        explanation=(
                            f"Local variable '{load.id}' is read on line {load.lineno}, but was only assigned "
                            f"conditionally (around line {maybe_assigned[load.id]}) with no guaranteed default path."
                        ),
                        severity=Severity.HIGH,
                        category=FindingCategory.RUNTIME_EXCEPTION,
                        line_start=load.lineno,
                        line_end=load.end_lineno or load.lineno,
                        why_problematic="If the branch assigning the variable is skipped, Python raises `UnboundLocalError` at runtime.",
                        suggested_fix=f"Initialize `{load.id}` before the conditional block (e.g., `{load.id} = None`) or return directly inside both branches.",
                        confidence=0.90,
                        verification_status=VerificationStatus.VERIFIED,
                    )
                    definitely_assigned.add(load.id)  # Report once per variable

            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    for sub in ast.walk(target):
                        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                            definitely_assigned.add(sub.id)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                definitely_assigned.add(stmt.target.id)
            elif isinstance(stmt, ast.If):
                body_assigned = _collect_assigned_names(stmt.body)
                else_assigned = _collect_assigned_names(stmt.orelse) if stmt.orelse else set()
                body_exits = _block_always_exits(stmt.body)
                else_exits = _block_always_exits(stmt.orelse) if stmt.orelse else False

                if stmt.orelse:
                    both = body_assigned & else_assigned
                    definitely_assigned.update(both)
                    for name in (body_assigned ^ else_assigned):
                        if name not in definitely_assigned:
                            if (body_exits and name in else_assigned) or (else_exits and name in body_assigned):
                                definitely_assigned.add(name)
                            else:
                                maybe_assigned.setdefault(name, stmt.lineno)
                else:
                    if not body_exits:
                        for name in body_assigned:
                            if name not in definitely_assigned:
                                maybe_assigned.setdefault(name, stmt.lineno)
            elif isinstance(stmt, ast.Try):
                definitely_assigned.update(_collect_assigned_names(stmt.body))
            elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                _collect_target_names(stmt.target, definitely_assigned)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    if item.optional_vars is not None:
                        _collect_target_names(item.optional_vars, definitely_assigned)
            elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
                definitely_assigned.add(stmt.target.id)

    def _check_undefined_names(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self.has_star_import:
            return
        enclosing_defs = self._func_enclosing_defs.get(id(func), self.module_defs)
        func_env: Set[str] = set(enclosing_defs) | _collect_func_own_defs(func)
        is_dynamic = _scope_uses_dynamic_namespace(func) or self.module_uses_dynamic

        # Track whether a Load node occurs inside a forward-reference type annotation
        reported: Set[str] = set()

        def _walk_scope(node: ast.AST, visible: Set[str], in_annotation: bool = False) -> None:
            # Do not re-walk nested def bodies here; they are inspected with their own enclosing scope
            if node is not func and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return
            if isinstance(node, ast.ClassDef):
                return
            if isinstance(node, ast.Lambda):
                lam_env = set(visible)
                _collect_arg_names(node.args, lam_env)
                _walk_scope(node.body, lam_env, in_annotation)
                return
            if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                comp_env = set(visible)
                for gen in node.generators:
                    _collect_target_names(gen.target, comp_env)
                for gen in node.generators:
                    _walk_scope(gen.iter, visible if gen is node.generators[0] else comp_env, in_annotation)
                    for if_clause in gen.ifs:
                        _walk_scope(if_clause, comp_env, in_annotation)
                if isinstance(node, ast.DictComp):
                    _walk_scope(node.key, comp_env, in_annotation)
                    _walk_scope(node.value, comp_env, in_annotation)
                else:
                    _walk_scope(node.elt, comp_env, in_annotation)
                return

            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                if node.id not in visible and node.id not in reported:
                    # Ignore forward-reference annotations that may be defined later or under TYPE_CHECKING
                    if in_annotation:
                        return
                    reported.add(node.id)
                    conf = 0.55 if is_dynamic else 0.72
                    reason_note = (
                        " (dynamic namespace call such as eval/exec/locals/globals present; uncertain static result)"
                        if is_dynamic
                        else " (potential risk — verify imports, closures, or dynamic runtime bindings)"
                    )
                    self._add(
                        rule_id="AST-UNDEFINED-NAME",
                        title=f"Potentially undefined identifier '{node.id}'",
                        explanation=(
                            f"Identifier '{node.id}' is referenced in '{func.name}' without a visible local, "
                            f"parameter, enclosing closure, module-level, or builtin definition{reason_note}."
                        ),
                        severity=Severity.LOW if is_dynamic else Severity.MEDIUM,
                        category=FindingCategory.RUNTIME_EXCEPTION,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="Referencing an undefined name raises `NameError` at runtime if not provided dynamically.",
                        suggested_fix=f"Verify imports, enclosing scope bindings, and spelling, or define `{node.id}` before using it.",
                        confidence=conf,
                        verification_status=VerificationStatus.POTENTIAL_RISK,
                    )
                return

            if isinstance(node, ast.AnnAssign):
                if node.value is not None:
                    _walk_scope(node.value, visible, in_annotation=False)
                _walk_scope(node.annotation, visible, in_annotation=True)
                return
            if node is func:
                # Inspect body statements (annotations/defaults/decorators belong to outer scope)
                for stmt in func.body:
                    _walk_scope(stmt, visible, in_annotation=False)
                return
            for child in ast.iter_child_nodes(node):
                _walk_scope(child, visible, in_annotation)

        _walk_scope(func, func_env, in_annotation=False)

    def _check_divisions(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        param_names = {a.arg for a in func.args.args + func.args.kwonlyargs}
        for node in ast.walk(func):
            if not isinstance(node, ast.BinOp) or not isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                continue
            # Exclude Python `%` string/bytes formatting (e.g., "hello %s" % param, b"%d" % n)
            if isinstance(node.op, ast.Mod) and (
                (isinstance(node.left, ast.Constant) and isinstance(node.left.value, (str, bytes)))
                or isinstance(node.left, ast.JoinedStr)
            ):
                continue
            denom = node.right
            denom_text = _expr_text(self.source, denom)

            if isinstance(denom, ast.Constant) and denom.value == 0:
                self._add(
                    rule_id="AST-DIV-BY-ZERO-CONST",
                    title="Division by literal zero",
                    explanation=f"Expression `{_expr_text(self.source, node)}` divides directly by zero.",
                    severity=Severity.CRITICAL,
                    category=FindingCategory.RUNTIME_EXCEPTION,
                    line_start=node.lineno,
                    line_end=node.end_lineno or node.lineno,
                    why_problematic="Dividing by zero always raises `ZeroDivisionError` at runtime.",
                    suggested_fix="Replace the zero divisor with a valid non-zero value or guard the operation.",
                    confidence=0.99,
                    verification_status=VerificationStatus.VERIFIED,
                )
            elif isinstance(denom, ast.Call) and _call_name(denom) == "len":
                if not _function_guards_denominator(func, denom_text):
                    self._add(
                        rule_id="AST-DIV-BY-ZERO-LEN",
                        title=f"Unguarded division by {denom_text}",
                        explanation=(
                            f"Expression `{_expr_text(self.source, node)}` divides by `{denom_text}` without "
                            "an obvious check that the collection is non-empty."
                        ),
                        severity=Severity.HIGH,
                        category=FindingCategory.RUNTIME_EXCEPTION,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="If an empty sequence is passed, `len(...)` returns 0 and triggers `ZeroDivisionError`.",
                        suggested_fix="Guard against empty input before dividing (e.g., `if not samples: raise ValueError(...)` or return `0.0`).",
                        confidence=0.87,
                        verification_status=VerificationStatus.POTENTIAL_RISK,
                    )
            elif isinstance(denom, ast.Name) and denom.id in param_names:
                if not _function_guards_denominator(func, denom.id):
                    self._add(
                        rule_id="AST-DIV-BY-ZERO-PARAM",
                        title=f"Unguarded division by parameter '{denom.id}'",
                        explanation=(
                            f"Expression `{_expr_text(self.source, node)}` divides by parameter `{denom.id}` "
                            "without checking whether it can be zero."
                        ),
                        severity=Severity.HIGH,
                        category=FindingCategory.RUNTIME_EXCEPTION,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="If a caller supplies 0 (or negative values where invalid), the function raises `ZeroDivisionError`.",
                        suggested_fix=f"Validate `{denom.id}` before division (e.g., `if {denom.id} <= 0: raise ValueError('{denom.id} must be positive')`).",
                        confidence=0.76,
                        verification_status=VerificationStatus.POTENTIAL_RISK,
                    )

    def _check_nested_loops(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        reported_lines: Set[int] = set()
        for node in ast.walk(func):
            if isinstance(node, (ast.For, ast.AsyncFor)):
                for child in ast.walk(node):
                    if child is not node and isinstance(child, (ast.For, ast.AsyncFor)):
                        has_list_membership = any(
                            isinstance(sub, ast.Compare)
                            and any(isinstance(op, (ast.In, ast.NotIn)) for op in sub.ops)
                            for sub in ast.walk(child)
                        )
                        if node.lineno in reported_lines:
                            continue
                        outer_iter = _expr_text(self.source, node.iter)
                        inner_iter = _expr_text(self.source, child.iter)
                        if outer_iter and (outer_iter == inner_iter or has_list_membership):
                            reported_lines.add(node.lineno)
                            complexity_label = "O(n³)" if has_list_membership else "O(n²)"
                            self._add(
                                rule_id="AST-INEFFICIENT-LOOP",
                                title=f"Nested loop with {complexity_label} complexity risk",
                                explanation=(
                                    f"Function '{func.name}' nests loops over `{outer_iter}` and `{inner_iter}`"
                                    + (" with membership checks inside the loop." if has_list_membership else ".")
                                ),
                                severity=Severity.MEDIUM,
                                category=FindingCategory.INEFFICIENT_ALGORITHM,
                                line_start=node.lineno,
                                line_end=child.end_lineno or child.lineno,
                                why_problematic="Quadratic or cubic iterations degrade sharply as input size grows and can cause timeouts on production payloads.",
                                suggested_fix="Replace nested scans and list membership checks with a `set` or `dict` lookup to achieve O(n) time complexity.",
                                confidence=0.80,
                                verification_status=VerificationStatus.POTENTIAL_RISK,
                            )
                        break

    def _inspect_global_patterns(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.BoolOp) and _is_tautological_range_or(node):
                if node.lineno not in self._tautology_lines:
                    self._tautology_lines.add(node.lineno)
                    self._add(
                        rule_id="AST-TAUTOLOGY-RANGE",
                        title="Tautological numeric range condition using 'or'",
                        explanation=(
                            f"Expression `{_expr_text(self.source, node)}` is always True for any numeric value "
                            "because the two bounds overlap to cover the entire number line."
                        ),
                        severity=Severity.MEDIUM,
                        category=FindingCategory.INCORRECT_CONDITIONAL,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="Validation checks using 'or' instead of 'and' silently accept out-of-range values.",
                        suggested_fix="Replace `or` with `and` (or chained comparison like `0 < value <= 100`).",
                        confidence=0.94,
                        verification_status=VerificationStatus.VERIFIED,
                    )
            if isinstance(node, ast.Call):
                cname = _call_name(node)

                if cname in ("eval", "exec"):
                    self._add(
                        rule_id="AST-DANGEROUS-EVAL",
                        title=f"Dangerous use of {cname}() enables arbitrary code execution",
                        explanation=f"Calling `{cname}()` executes Python code dynamically at runtime.",
                        severity=Severity.CRITICAL,
                        category=FindingCategory.UNSAFE_INPUT_HANDLING,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="If untrusted input reaches `eval()` or `exec()`, an attacker can execute arbitrary system commands and compromise the host.",
                        suggested_fix="Replace with `json.loads()` for JSON payloads or `ast.literal_eval()` for safe Python literals.",
                        confidence=0.98,
                        verification_status=VerificationStatus.VERIFIED,
                    )

                elif cname in ("subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_output", "subprocess.check_call"):
                    shell_true = any(
                        kw.arg == "shell"
                        and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True
                        for kw in node.keywords
                    )
                    if shell_true:
                        is_dyn = bool(node.args) and _is_dynamic_string(node.args[0])
                        self._add(
                            rule_id="AST-SHELL-INJECTION",
                            title="Subprocess invoked with shell=True",
                            explanation=(
                                f"`{cname}()` is called with `shell=True`"
                                + (" and a dynamically constructed command string." if is_dyn else ".")
                            ),
                            severity=Severity.CRITICAL if is_dyn else Severity.HIGH,
                            category=FindingCategory.SECURITY_VULNERABILITY,
                            line_start=node.lineno,
                            line_end=node.end_lineno or node.lineno,
                            why_problematic="Invoking a shell with interpolated arguments allows OS command injection via metacharacters (`;`, `&&`, `|`, `$()`).",
                            suggested_fix="Pass command arguments as a list with `shell=False` (e.g., `subprocess.run(['ls', '-la', folder_name], shell=False, check=True)`).",
                            confidence=0.96,
                            verification_status=VerificationStatus.VERIFIED,
                        )

                elif cname in ("os.system", "os.popen"):
                    self._add(
                        rule_id="AST-OS-SYSTEM",
                        title=f"Unsafe shell execution via {cname}()",
                        explanation=f"`{cname}()` invokes the system shell directly.",
                        severity=Severity.HIGH,
                        category=FindingCategory.SECURITY_VULNERABILITY,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="Shell-based execution exposes the application to command injection if any part of the command comes from external input.",
                        suggested_fix="Use `subprocess.run([...], shell=False, check=True)` with validated arguments.",
                        confidence=0.93,
                        verification_status=VerificationStatus.VERIFIED,
                    )

                elif cname in ("hashlib.md5", "hashlib.sha1"):
                    algo = cname.split(".")[-1].upper()
                    self._add(
                        rule_id="AST-WEAK-HASH",
                        title=f"Weak cryptographic hash algorithm ({algo})",
                        explanation=f"`{cname}()` uses {algo}, which is vulnerable to collisions and fast brute-force attacks.",
                        severity=Severity.HIGH,
                        category=FindingCategory.SECURITY_VULNERABILITY,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="MD5 and SHA-1 are unsuitable for passwords or security-sensitive integrity checks.",
                        suggested_fix="Use Argon2, bcrypt, or `hashlib.scrypt` for passwords, and SHA-256/SHA-512 for general digests.",
                        confidence=0.91,
                        verification_status=VerificationStatus.POTENTIAL_RISK,
                    )

                elif cname in ("pickle.load", "pickle.loads", "marshal.load", "marshal.loads"):
                    self._add(
                        rule_id="AST-UNSAFE-DESERIALIZE",
                        title=f"Unsafe deserialization via {cname}()",
                        explanation=f"`{cname}()` can execute arbitrary Python code during object deserialization.",
                        severity=Severity.CRITICAL,
                        category=FindingCategory.SECURITY_VULNERABILITY,
                        line_start=node.lineno,
                        line_end=node.end_lineno or node.lineno,
                        why_problematic="Deserializing untrusted pickle/marshal streams leads directly to remote code execution.",
                        suggested_fix="Use JSON or another data-only serialization format with strict schema validation.",
                        confidence=0.95,
                        verification_status=VerificationStatus.VERIFIED,
                    )

                elif cname == "yaml.load":
                    has_safe_loader = any(
                        kw.arg == "Loader" and "Safe" in _expr_text(self.source, kw.value)
                        for kw in node.keywords
                    )
                    if not has_safe_loader:
                        self._add(
                            rule_id="AST-YAML-LOAD",
                            title="Unsafe yaml.load() without SafeLoader",
                            explanation="`yaml.load()` is called without specifying `Loader=yaml.SafeLoader`.",
                            severity=Severity.HIGH,
                            category=FindingCategory.SECURITY_VULNERABILITY,
                            line_start=node.lineno,
                            line_end=node.end_lineno or node.lineno,
                            why_problematic="Arbitrary YAML tags can instantiate unexpected Python objects and execute code.",
                            suggested_fix="Use `yaml.safe_load(...)` instead of `yaml.load(...)`.",
                            confidence=0.94,
                            verification_status=VerificationStatus.VERIFIED,
                        )


def analyze_file_ast(file: ExtractedFile) -> ASTAnalysisResult:
    """Parse and analyze a single Python source file using the standard ast module."""
    lines = file.content.splitlines()
    non_empty_lines = sum(1 for ln in lines if ln.strip() and not ln.strip().startswith("#"))

    try:
        tree = ast.parse(file.content, filename=file.path)
    except SyntaxError as exc:
        lineno = max(1, exc.lineno or 1)
        finding = Finding(
            id="AST-SYNTAX-0001",
            title="Python syntax error prevents parsing",
            explanation=f"SyntaxError: {exc.msg}",
            severity=Severity.CRITICAL,
            category=FindingCategory.RUNTIME_EXCEPTION,
            file_path=file.path,
            line_start=lineno,
            line_end=lineno,
            code_snippet=extract_snippet(file.content, lineno, lineno, context=2),
            why_problematic="Files containing syntax errors cannot be compiled or executed by Python.",
            suggested_fix="Fix the syntax error at the indicated line and re-run the review.",
            confidence=1.0,
            verification_status=VerificationStatus.VERIFIED,
            source=FindingSource.AST,
            sources=["ast"],
            rule_id="AST-SYNTAX-ERROR",
            defect_classification="confirmed_defect",
        )
        return ASTAnalysisResult(
            findings=[finding],
            complexity=ComplexityMetric(
                file_path=file.path,
                lines_of_code=non_empty_lines,
            ),
            parse_ok=False,
        )

    inspector = _FileASTInspector(file, tree)
    findings = inspector.run()

    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    complexities = [_cyclomatic_complexity(fn) for fn in functions]
    max_depth = max((_max_nesting_depth(fn) for fn in functions), default=_max_nesting_depth(tree))

    metric = ComplexityMetric(
        file_path=file.path,
        functions=len(functions),
        classes=len(classes),
        lines_of_code=non_empty_lines,
        max_function_complexity=max(complexities) if complexities else 1,
        avg_function_complexity=round(sum(complexities) / len(complexities), 2) if complexities else 1.0,
        max_nesting_depth=max_depth,
    )

    return ASTAnalysisResult(findings=findings, complexity=metric, parse_ok=True)
