# Phase 8 — Rule-Level False-Positive Analysis (BugsInPy, `n = 26`)

**Dataset:** Unchanged 26 authentic BugsInPy open-source bugs (`57` production hunks; `34` ambiguous hunks excluded from strict `line_window ±2` scoring).  
**Source of Truth:** Persisted Phase 7 (immutable) and Phase 8 experiments in `backend/reviewx.db` computed via [rule_analysis.py](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/backend/app/benchmarking/rule_analysis.py).

---

## 1. Phase 7 vs. Phase 8 Rule-by-Rule Table (`line_window ±2`, apples-to-apples)

| Rule ID | Classification | P7 Total | P7 TP | P7 FP | P7 Precision | P8 Total | P8 TP | P8 FP | P8 Precision | Δ FP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `AST-UNDEFINED-NAME` | `potential_risk` | **97** | 2 | **95** | `0.0206` | **1** | **1** | **0** | **`1.0000`** | **`−95` (−100%)** |
| `AST-COMPLEXITY` | `code_quality_observation` | 74 | 2 | 72 | `0.0270` | 74 | 2 | 72 | `0.0270` | `0` *(reclassified)* |
| `AST-DIV-BY-ZERO-PARAM` | `potential_risk` | 10 | 0 | 10 | `0.0000` | 10 | 0 | 10 | `0.0000` | `0` |
| `AST-UNINITIALIZED-VAR` | `potential_risk` | 8 | 0 | 8 | `0.0000` | 8 | 0 | 8 | `0.0000` | `0` |
| `AST-BARE-EXCEPT` | `potential_risk` | 6 | 0 | 6 | `0.0000` | 6 | 0 | 6 | `0.0000` | `0` |
| `AST-DANGEROUS-EVAL` | `confirmed_defect` | 2 | 0 | 2 | `0.0000` | 2 | 0 | 2 | `0.0000` | `0` |
| `AST-SILENT-EXCEPT` | `potential_risk` | 2 | 0 | 2 | `0.0000` | 2 | 0 | 2 | `0.0000` | `0` |
| **Total (all rules)** | — | **199** | **4** | **195** | **`0.0201`** | **103** | **3** | **100** | **`0.0291`** | **`−95` (−48.7%)** |

## 2. Phase 8 Separated Classification Buckets (`line_window ±2`, Defect/Risk Only)

| Classification Bucket | Total | TP | FP | Precision | Interpretation |
| --- | ---: | ---: | ---: | ---: | --- |
| `confirmed_defect` | 2 | 0 | 2 | `0.0000` | Both `AST-DANGEROUS-EVAL` hits are real `eval()` calls unrelated to the bug-fix patch |
| `potential_risk` | 27 | 1 | 26 | `0.0370` | Includes the single true `AST-UNDEFINED-NAME` match (`PySnooper#3`, `P = 1.0000`) |
| `code_quality_observation` | 0 *(excluded)* | 0 | 0 | — | 74 `AST-COMPLEXITY` observations preserved in UI, excluded from defect metrics |

## 3. Confidence & Severity Calibration Notes
- **`AST-UNDEFINED-NAME`:** Lowered from `0.82` / `High` (Phase 7) to `0.72` / `Medium` (standard) and `0.55` / `Low` (inside `eval`/`exec`/`locals`/`globals`/`vars` dynamic scope).
- **`AST-COMPLEXITY`:** Lowered from `verified` / `High` (`≥15`)–`Medium` (Phase 7) to `potential_risk` / `code_quality_observation` / `Medium` (`≥15`)–`Low`.
- **Sample-size caution:** `n = 26` bugs is too small to fit a calibrated reliability curve; confidence values represent heuristic evidence tiers.
- **Minor serialization finding:** `4` Phase 8 findings persisted `'Severity.LOW'` via Python 3.14 `str(Enum)` in the `severity` field (`ExperimentRun` records); metrics are unaffected and worth normalizing in a future cleanup.
