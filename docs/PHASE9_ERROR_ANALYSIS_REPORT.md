# Phase 9 — Error Analysis Report

**Status:** **Live LLM Configs (B–F) Not Executed — Blocked on Missing API Credentials.**

---

## 1. Current Verified Deterministic Baseline Errors (Phase 8, BugsInPy `n = 26`)
- **`AST-UNDEFINED-NAME`:** `1` TP, `0` FP (`P = 1.0000`, down from `95` FPs in Phase 7 via pure Python LEGB scope analysis).
- **`AST-COMPLEXITY`:** `74` observations (`2` incidental TPs, `72` FPs) separated cleanly as `code_quality_observation`.
- **Remaining `28` non-quality FPs (`line_window ±2`):** `AST-DIV-BY-ZERO-PARAM` (`10`), `AST-UNINITIALIZED-VAR` (`8`), `AST-BARE-EXCEPT` (`6`), `AST-SILENT-EXCEPT` (`2`), `AST-DANGEROUS-EVAL` (`2`).
- **False Negatives:** `51/52` strict-eligible hunks missed by deterministic AST alone — semantic/logic defects requiring live LLM reasoning.

## 2. Live LLM Error Analysis (B–F)
- **False positives per agent / model:** *Pending live credentials.*
- **False negatives & cross-file misses:** *Pending live credentials.*
- **Verification rejections & accidental valid-defect rejections:** *Pending live credentials.*
- **Agent unique TP contributions:** *Pending live credentials.*

*(Zero mock or synthetic findings are included as real-world LLM error evidence.)*
