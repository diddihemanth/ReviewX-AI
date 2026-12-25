# Phase 8 — Error Analysis Report (Phase 7 vs. Phase 8, BugsInPy `n = 26`)

## 1. False-Positive Elimination Analysis
- **`AST-UNDEFINED-NAME` (`95` → `0` FPs, `−100%`):**
  - Every single one of the 95 Phase 7 undefined-identifier false positives stemmed from **real lexical scope defects** in `ast_analyzer.py` (missing enclosing-function closures such as `self`/`function`/`args`/`kwargs` inside decorator wrappers, missing module-level `try`/`for`/`with`/`if-import` bindings, missing lambda `posonlyargs`/`*args`/`**kwargs`).
  - Zero global identifier allowlists were used, and the rule was NOT suppressed: the single genuinely undefined real-world variable (`PySnooper#3`, `'output_path'`) remained detected (`TP = 1, FP = 0, P = 1.0000`).
- **`AST-COMPLEXITY` (`72` FPs, reclassified):**
  - Retained in code reviews for maintainability visibility, reclassified as `code_quality_observation` with `Medium`/`Low` severity, and excluded cleanly from defect-only evaluation metrics (`exclude_code_quality_observations=True`).
- **Remaining `28` non-quality FPs (`line_window ±2`):**
  - `AST-DIV-BY-ZERO-PARAM` (`10`): unguarded division heuristic; real callers may guarantee non-zero arguments.
  - `AST-UNINITIALIZED-VAR` (`8`): coarse branch-assignment tracking.
  - `AST-BARE-EXCEPT` (`6`) & `AST-SILENT-EXCEPT` (`2`): real error-handling observations not tied to the target bug-fix patch.
  - `AST-DANGEROUS-EVAL` (`2`): real `eval()` security observations unrelated to the target functional bug-fix patch.

## 2. False-Negative & Recall Honesty Analysis
- Phase 7 apples-to-apples TP was `4` (`R = 0.0769`); Phase 8 apples-to-apples TP is `3` (`R = 0.0577`).
- **Why did TP drop by 1?** On `PySnooper#2` (an ambiguous 11-hunk sprawling patch), Phase 7 flagged `'function'` as undefined inside a closure wrapper — a **spurious false positive** that happened to overlap the patch. Fixing Python closure scope resolution correctly eliminated that false hit.
- **Why do 51/52 strict-eligible hunks remain FN (under defect-only `line_window ±2`)?** Authentic BugsInPy defects are primarily semantic/logic bugs (incorrect branching logic, protocol edge cases, encoding/formatting bugs, API contract mismatches across modules) that syntactic AST rules cannot detect.
- **Live LLM Configs (B–F):** Blocked on missing API credentials (`missing_credentials`); live multi-agent FP/FN, disagreements, and verification rejections remain pending.
