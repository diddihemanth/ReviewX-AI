# Phase 8 — Research Report: Real-World Precision Improvement & Static vs. Live Status

> **Status Banner:** **Deterministic Phase 8 Static Improvement COMPLETE & MEASURED on 26 authentic BugsInPy bugs.** Historical Phase 7 baseline preserved untouched. **Live LLM Configurations B–F remain BLOCKED** due to missing API credentials (`.env` absent, zero mock substitution).

---

## 1. Research Objective
Investigate whether fixing Python lexical scope resolution and separating `confirmed_defect` / `potential_risk` / `code_quality_observation` improves real-world precision and false-positive control on unchanged authentic BugsInPy bugs without suppressing legitimate findings or altering ground truth.

## 2. Phase 7 vs. Phase 8 Measured Comparison (Unchanged 26 BugsInPy Bugs)

| Version / Matcher | TP | FP | FN | Precision | Recall | F1 | Latency | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Phase 7 Original Static (`line_window ±2`, all)** | 4 | 195 | 48 | `0.0201` (2.01%) | `0.0769` (7.69%) | `0.0319` (3.19%) | `2,733 ms` | `$0.00` |
| **Phase 8 Improved Static (`line_window ±2`, apples-to-apples)** | 3 | **100** | 49 | **`0.0291`** (2.91%) | `0.0577` (5.77%) | **`0.0387`** (3.87%) | `2,302 ms` | `$0.00` |
| **Phase 8 Improved Static (`line_window ±2`, defect + risk only)** | 1 | **28** | 51 | **`0.0345`** (3.45%) | `0.0192` (1.92%) | `0.0247` (2.47%) | `2,128 ms` | `$0.00` |
| **Phase 8 Improved Static (`function_level`, defect + risk only)** | 5 | **24** | 52 | **`0.1724`** (17.24%) | `0.0877` (8.77%) | **`0.1163`** (11.63%) | `2,561 ms` | `$0.00` |

- **Relative change (apples-to-apples `line_window ±2`):**
  - False Positives: `195` → `100` (**`−48.7%`**, all 95 eliminated from `AST-UNDEFINED-NAME` alone)
  - Precision: `0.0201` → `0.0291` (**`+44.8%` relative**)
  - F1: `0.0319` → `0.0387` (**`+21.3%` relative**)
  - Recall: `0.0769` → `0.0577` (`−1` spurious closure TP on ambiguous `PySnooper#2`)
- **Defect + risk only (`exclude_code_quality_observations=True`):**
  - False Positives vs. Phase 7: `195` → `28` (**`−85.6%`**)
  - Genuine AST recall on real semantic bugs: **`1.92%`** (`1/52`), confirming that syntactic static analysis alone is insufficient for real-world semantic defect detection.

## 3. Dataset, Rule-Level, & Error Analyses
- Dataset provenance & upstream licenses: [PHASE7_DATASET_VALIDATION_REPORT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE7_DATASET_VALIDATION_REPORT.md)
- Baseline audit: [PHASE8_BASELINE_AUDIT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE8_BASELINE_AUDIT.md)
- Rule-level statistics: [PHASE8_RULE_LEVEL_ANALYSIS.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE8_RULE_LEVEL_ANALYSIS.md)
- Error analysis: [PHASE8_ERROR_ANALYSIS_REPORT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE8_ERROR_ANALYSIS_REPORT.md)

## 4. Live AI Evaluation Status (Configs B–F)
- Checked `.env`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and local Ollama port `11434`: **none configured**.
- Pilot (5 bugs) and full 26-bug live AI benchmarks remain **BLOCKED** pending user credentials. Zero mock results are substituted or reported as empirical LLM findings.

## 5. Threats to Validity & Limitations
1. Small sample (`26` bugs, `5` repos; repository clustering, especially `tqdm`).
2. `34/57` patch hunks are ambiguous (`pure-addition` or sprawling multi-hunk patches).
3. Modified-file-only snapshots (full repo checkouts recommended before Configs D/E/F cross-file evaluation).
4. Python-only AST & repository intelligence.
5. Zero negative-example population (TN, Specificity, FPR omitted).
6. Pretraining contamination risk on older public BugsInPy commits when evaluating live LLMs.
7. Zero fabricated citations or confirmatory significance claims.
