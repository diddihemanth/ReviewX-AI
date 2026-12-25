# An Empirical Evaluation of Repository-Aware Multi-Agent AI Code Review: Defect Detection, False Positive Reduction, and Cost-Performance Tradeoffs

> **Phase 7 Status Banner:** **PARTIAL / BASELINE ONLY.** Authentic BugsInPy dataset acquired (**26 bugs across 5 Python repositories**). Only deterministic **Configuration A (Static Analysis Only)** has measured live empirical results. **Live LLM Configurations B–F are BLOCKED** due to missing provider API credentials in `.env`. Zero mock results are presented here.

---

## Abstract (Draft)
We evaluate ReviewX AI on **26 authentic open-source Python bugs** from `soarsmu/BugsInPy` (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, `tqdm`; 57 total patch hunks, 34 ambiguous hunks excluded from strict line scoring). Deterministic AST static analysis (**Configuration A**) achieves `Precision = 0.0201`, `Recall = 0.0769`, `F1 = 0.0319` under strict `line_window (±2)` matching (`TP=4, FP=195, FN=48`; total latency `2,733 ms`, avg `105.1 ms/bug`), exposing a stark gap versus the synthetic 21-defect development benchmark (`F1 = 0.8333`). *[TODO: Complete live Configurations B–F once provider credentials are configured before finalizing conclusions on RQ1–RQ7.]*

## 1. Research Questions & Hypotheses
See [docs/PHASE7_EXPERIMENT_PLAN.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE7_EXPERIMENT_PLAN.md) (RQ1–RQ7, falsifiable hypotheses).

## 2. Dataset Description & Provenance
- **Source:** Official `soarsmu/BugsInPy` metadata + upstream GitHub raw files at exact `buggy_commit_id` / `fixed_commit_id` hashes.
- **Note on License:** `soarsmu/BugsInPy` root has no `LICENSE` file; upstream repos verified MIT / BSD-style ([docs/PHASE7_DATASET_VALIDATION_REPORT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE7_DATASET_VALIDATION_REPORT.md)).
- **Population:** 26 bugs (5 repos), 57 hunks (23 clean strict hunks across 19 bugs; 34 ambiguous hunks), 4 cross-file bugs.

## 3. Measured Comparison Table (`line_window ±2`, BugsInPy `n = 26`, 52 strict-eligible / 57 total hunks)

| Configuration | Nature | Precision | Recall | F1 | FP | FN | Latency | Token Usage | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A: Static Analysis Only** | `deterministic` | `0.0201` | `0.0769` | `0.0319` | `195` | `48` | `2,733 ms` (avg `105.1 ms`) | `0` (N/A) | `$0.00` |
| **B: Single LLM Only** | `live` | *BLOCKED* | *BLOCKED* | *BLOCKED* | *—* | *—* | *—* | *—* | *—* |
| **C: Static + Single LLM** | `live` | *BLOCKED* | *BLOCKED* | *BLOCKED* | *—* | *—* | *—* | *—* | *—* |
| **D: Repo Intel + Single LLM** | `live` | *BLOCKED* | *BLOCKED* | *BLOCKED* | *—* | *—* | *—* | *—* | *—* |
| **E: Repo Intel + Multi-Agent** | `live` | *BLOCKED* | *BLOCKED* | *BLOCKED* | *—* | *—* | *—* | *—* | *—* |
| **F: Repo Intel + Multi-Agent + Verification** | `live` | *BLOCKED* | *BLOCKED* | *BLOCKED* | *—* | *—* | *—* | *—* | *—* |

*Reason B–F are blocked:* `GET /api/benchmark/live-readiness?provider=gemini` returned `missing_credentials` (no `.env` / API key, no Ollama server on port `11434`). Mock fallback is strictly disabled.

### Secondary Matcher (`function_level`, Config A, `n = 26`)
- `TP = 21`, `FP = 170`, `FN = 36`, `Precision = 0.1099`, `Recall = 0.3684`, `F1 = 0.1693`
- Note: Gain over `line_window` is largely driven by generic complexity / undefined-identifier warnings inside large modified functions rather than semantic defect identification.

## 4. Statistical, Error & Cost-Latency Analysis
- Error Analysis: [docs/PHASE7_ERROR_ANALYSIS_REPORT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE7_ERROR_ANALYSIS_REPORT.md) (`57.9%` of FPs from `Runtime Exception` undefined-identifier heuristic; `36.9%` from `Code Quality`).
- Statistical Analysis: [docs/PHASE7_STATISTICAL_ANALYSIS.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE7_STATISTICAL_ANALYSIS.md) (exploratory per-bug & per-repository breakdown).
- Cost & Latency: Deterministic Config A completed all 26 authentic bugs in `2.73 seconds` total (`$0.00`, `0` tokens). Live LLM token/cost/latency overhead remains unmeasured.

## 5. Discussion & Conclusions (Strictly Evidence-Backed)
- **Measured Finding #1:** ReviewX AI's deterministic AST analyzer suffers severe false-positive inflation on real-world Python code (`P=0.0201` on BugsInPy vs. `P=1.0000` on the synthetic sample). Fixing scope tracking in `ast_analyzer.py` is an empirically high-priority improvement before relying on AST findings in production.
- **Measured Finding #2:** Generic complexity warnings can artificially inflate `function_level` recall on large buggy functions; researchers should always inspect `line_window` and manual error analysis alongside coarse matchers.
- **RQ1–RQ7 Live LLM Conclusions:** *[TODO: Cannot be answered until live Configurations B–F execute with real provider credentials.]*

## 6. Related Work & References
- *[TODO: Researcher-written literature review and verified BibTeX/DOI references. Zero citations are fabricated in this draft.]*
