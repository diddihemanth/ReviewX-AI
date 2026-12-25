# Phase 7 — Error Analysis Report (Measured Config A Baseline on BugsInPy)

**Scope:** Persisted **Configuration A (Deterministic AST Static Analysis Only)** runs on all **26 authentic BugsInPy bugs** (`57` total hunks) stored in `backend/reviewx.db`.  
**Live LLM Configs (B–F):** **Not executed** (blocked on missing API credentials in `.env`). Therefore, live multi-agent error analysis, agent disagreements, and verification rejections remain pending.

---

## 1. Synthetic vs. Real-World Reality Gap

| Dataset | Matcher | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Synthetic `ds-sample-v1` (21 planted defects) | `line_window (±2)` | 15 | 0 | 6 | 1.0000 | 0.7143 | 0.8333 |
| **BugsInPy real-world (26 bugs, all hunks)** | `line_window (±2)` | **4** | **195** | **48** | **0.0201** | **0.0769** | **0.0319** |
| **BugsInPy clean-anchor (19 bugs, 23 strict hunks)** | `line_window (±2)` | **1** | **157** | **22** | **0.0063** | **0.0435** | **0.0110** |
| **BugsInPy real-world (26 bugs, all hunks)** | `function_level` | **21** | **170** | **36** | **0.1099** | **0.3684** | **0.1693** |
| **BugsInPy clean-anchor (19 bugs)** | `function_level` | **11** | **143** | **17** | **0.0714** | **0.3929** | **0.1208** |
| **BugsInPy cross-file subset (4 bugs)** | `line_window (±2)` | **0** | **40** | **14** | **0.0000** | **0.0000** | **0.0000** |

> **Key Scientific Finding:** Synthetic planted-defect benchmarks drastically overstate deterministic AST precision (`1.0000` synthetic vs. `0.0201` real-world) and recall (`0.7143` vs. `0.0769`).

---

## 2. False Positive Breakdown (`195` FPs under `line_window ±2`)

| Predicted Category | FP Count | Share |
| --- | ---: | ---: |
| `Runtime Exception` | 113 | 57.9% |
| `Code Quality` | 72 | 36.9% |
| `Poor Error Handling` | 8 | 4.1% |
| `Unsafe Input Handling` | 2 | 1.0% |

### Top Recurring False Positive Patterns (Direct from `backend/reviewx.db`)
1. `"Potentially undefined identifier 's'"` (`16x`)
2. `"Potentially undefined identifier 'args'"` (`11x`)
3. `"Potentially undefined identifier 'kwargs'"` (`6x`)
4. `"Potentially undefined identifier 'func'"` (`6x`)
5. `"Unguarded division by parameter 'elapsed'"` (`6x`)
6. `"Bare 'except:' clause catches all exceptions"` (`6x`)
7. `"Potentially undefined identifier 'fp_flush'"` (`5x`)
8. `"Potentially undefined identifier 'df'"` (`5x`)
9. `"Potentially undefined identifier 'deprecated_t'"` (`5x`)
10. `"High cyclomatic complexity in 'external_write_mode' (10)"` (`5x`)

**Root Cause:** `ast_analyzer.py`'s scope-tracking heuristic for undefined identifiers generates massive false-positive noise on real Python idioms (closures, `*args`/`**kwargs`, nested scopes, dynamic attributes, and class bodies), especially in `tqdm` (`119` FPs) and `sanic` (`43` FPs).

---

## 3. True Positives & False Negatives Analysis

All 4 `line_window (±2)` matches in the entire 26-bug dataset:
1. `PySnooper#2`: `"Potentially undefined identifier 'function'"` (heuristic overlap on ambiguous sprawling patch)
2. `PySnooper#2`: `"High cyclomatic complexity in 'trace' (27)"` (generic complexity warning overlapping a 11-hunk bug fix)
3. `PySnooper#3`: `"Potentially undefined identifier 'output_path'"`
4. `tqdm#9`: `"High cyclomatic complexity in '__iter__' (18)"` (complexity warning overlapping a 6-hunk bug fix)

**Honest Interpretation:** Under strict `line_window (±2)`, **zero** of the 19 clean-anchor bugs were actually explained by an AST rule identifying the true semantic defect (the 1 clean-subset hit was `PySnooper#3` flagging `'output_path'` as potentially undefined). Likewise, the jump in `function_level` recall (`0.0769` → `0.3684`) reflects incidental overlap between generic complexity / undefined-var warnings and large modified functions rather than genuine bug comprehension.

---

## 4. Multi-Agent & Verification Error Analysis
- **Status:** Pending live LLM credentials (`GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`). No fabricated agent contributions, disagreements, or verification rejections are reported.
