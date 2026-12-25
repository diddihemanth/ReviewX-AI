# Phase 8 — Baseline Audit (Immutable Phase 7 Reference)

**Date:** `2026-12-22`  
**Reference Dataset:** 26 authentic BugsInPy bugs across 5 Python repositories (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, `tqdm`; 57 production patch hunks; 34 ambiguous hunks excluded from strict `line_window ±2` scoring).  
**Immutability:** All 52 Phase 7 BugsInPy experiments in `backend/reviewx.db` remain untouched and are never overwritten.

---

## 1. Phase 7 Static Baseline (`line_window ±2`, `n = 26`)

| Metric | BugsInPy (Phase 7) | Synthetic `ds-sample-v1` (21 defects) |
| --- | ---: | ---: |
| TP | 4 | 15 |
| FP | 195 | 0 |
| FN | 48 | 6 |
| Precision | `0.0201` (2.01%) | `1.0000` (100%) |
| Recall | `0.0769` (7.69%) | `0.7143` (71.43%) |
| F1 | `0.0319` (3.19%) | `0.8333` (83.33%) |
| Latency | `2,733 ms` (avg `105.1 ms`) | — |
| Cost | `$0.00` | `$0.00` |

## 2. Exact Phase 7 False-Positive Breakdown (`195` FPs)

| Rule / Pattern | Category | Phase 7 FPs | Share | Root Cause |
| --- | --- | ---: | ---: | --- |
| `AST-UNDEFINED-NAME` | `Runtime Exception` | **95** | 48.7% | Missing lexical closure/enclosing-function scope tracking (flagged `self`, `function`, `args`, `kwargs` inside nested wrappers); missed module-level `try`/`for`/`with`/`while`/`if-import` bindings; missed lambda `posonlyargs`/`vararg`/`kwarg` |
| `AST-COMPLEXITY` | `Code Quality` | **72** | 36.9% | Cyclomatic complexity ≥ 10 emitted as `verification_status="verified"` and `severity="High"` (when ≥ 15), counted directly as confirmed bug predictions |
| `AST-DIV-BY-ZERO-PARAM/LEN` | `Runtime Exception` | **10** | 5.1% | Heuristic division checks without strong zero-reachability proof |
| `AST-UNINITIALIZED-VAR` | `Runtime Exception` | **8** | 4.1% | Coarse branch-assignment heuristic (did not account for `for`/`with`/`match`/`AugAssign` or nested guards) |
| `AST-BARE-EXCEPT` | `Poor Error Handling` | **6** | 3.1% | Real maintainability/error-handling observation, not the functional bug fixed by the patch |
| `AST-SILENT-EXCEPT` | `Poor Error Handling` | **2** | 1.0% | Broad swallowed exception observation, unrelated to the patch |
| `AST-DANGEROUS-EVAL` | `Unsafe Input Handling` | **2** | 1.0% | Legitimate security observation (`eval()` in real library code), unrelated to the patch |

*(Note: `AST-UNDEFINED-NAME` (95) + `AST-DIV-BY-ZERO-*` (10) + `AST-UNINITIALIZED-VAR` (8) = `113` `Runtime Exception` FPs = `57.9%` of total FPs.)*

## 3. Existing Rules & Proposed Phase 8 Classification

| Classification | Meaning | Rules |
| --- | --- | --- |
| `confirmed_defect` | Provable bug or unsafe operation from AST | `AST-SYNTAX-ERROR`, `AST-SQLI`, `AST-TRUTHY-OR`, `AST-TAUTOLOGY-RANGE`, `AST-DUPLICATE-BRANCH`, `AST-SHADOWED-ELIF`, `AST-DIV-BY-ZERO-CONST`, `AST-DANGEROUS-EVAL`, `AST-SHELL-INJECTION`, `AST-OS-SYSTEM`, `AST-UNSAFE-DESERIALIZE`, `AST-YAML-LOAD`, `AST-UNREACHABLE` |
| `potential_risk` | Heuristic risk without full runtime proof | `AST-UNDEFINED-NAME`, `AST-UNINITIALIZED-VAR`, `AST-DIV-BY-ZERO-LEN`, `AST-DIV-BY-ZERO-PARAM`, `AST-INEFFICIENT-LOOP`, `AST-WEAK-HASH`, `AST-BARE-EXCEPT`, `AST-SILENT-EXCEPT` |
| `code_quality_observation` | Maintainability/refactoring notice (never a confirmed bug) | `AST-COMPLEXITY`, `AST-MUTABLE-DEFAULT` *(note: mutable default kept in `CODE_QUALITY` category for backward compatibility)* |

## 4. Planned Phase 8 Changes
1. **True Python LEGB lexical scope tracking** in `ast_analyzer.py` (no global identifier allowlist, no rule suppression):
   - Recursively collect module bindings across `If`, `Elif`, `Try`, `For`, `AsyncFor`, `While`, `With`, `AsyncWith`, `Match`, `Import`, `ImportFrom`, `AugAssign`, `NamedExpr`, `ExceptHandler.name`.
   - Maintain a lexical enclosing-function scope chain (skipping `ClassDef` bodies for method bodies per Python LEGB!) so nested functions, decorators, lambdas, and comprehensions accurately see closure variables (`self`, `function`, `args`, `kwargs`, etc.).
   - Check comprehension/lambda target bindings strictly inside their own scope.
   - Downgrade `AST-UNDEFINED-NAME` confidence honestly when uncertainty remains (e.g., `0.55` inside dynamic contexts vs. `0.72` standard).
   - Keep `AST-COMPLEXITY` as `verification_status="potential_risk"` / `defect_classification="code_quality_observation"` and cap severity at `Low`/`Medium` so it is never conflated with confirmed defects.
2. **Add `defect_classification` & `rule_id` persistence** on findings/predictions for transparent evaluation.
3. **Add rule-level false-positive analysis** (`backend/app/benchmarking/rule_analysis.py` + `GET /api/benchmark/experiments/{id}/rule-analysis`).
4. **Re-evaluate unchanged BugsInPy (26 bugs)** as **NEW** Phase 8 experiment records under:
   - Apples-to-apples (`line_window ±2`, all findings including code-quality observations)
   - Defect-only (`line_window ±2`, excluding `code_quality_observation`)
   - Secondary (`function_level`)
