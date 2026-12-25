# Phase 7 — Statistical Analysis Report

**Scope:** Exploratory descriptive statistics for the **measured Configuration A (Deterministic Static Analysis Only)** baseline across **26 authentic BugsInPy bugs** (5 repositories).  
**Comparative Tests (A vs. B–F):** **Not performed** because live LLM configurations B–F could not run without provider API credentials.

---

## 1. Per-Bug Descriptive Statistics (`n = 26`, Config A Deterministic)

| Metric | Mean | Median | Std Dev (sample) | Min | Max | Analysis Type |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `line_window (±2)` F1 | `0.0269` | `0.0000` | `0.0800` | `0.0000` | `0.3333` | Exploratory |
| `function_level` F1 | `0.1714` | `0.0975` | `0.2082` | `0.0000` | `0.6667` | Exploratory |
| Pipeline latency (ms) | `105.1` | `75.0` | — | `13` | `308` | Deterministic |

*(Note: Repeated deterministic runs produce identical outputs and carry zero sampling variance; therefore only 1 run per bug was executed for Config A.)*

## 2. Repository-Level Clustering Breakdown

| Repository | Bugs (`n`) | `line_window` P / R / F1 | `function_level` P / R / F1 |
| --- | ---: | --- | --- |
| `PySnooper` | 3 | `0.1304` / `0.2143` / `0.1621` | `0.4375` / `0.4375` / `0.4375` |
| `cookiecutter` | 4 | `0.0000` / `0.0000` / `0.0000` | `0.3333` / `0.0909` / `0.1428` |
| `httpie` | 5 | `0.0000` / `0.0000` / `0.0000` | `0.2222` / `0.2857` / `0.2500` |
| `sanic` | 5 | `0.0000` / `0.0000` / `0.0000` | `0.0698` / `0.5000` / `0.1225` |
| `tqdm` | 9 | `0.0083` / `0.0625` / `0.0147` | `0.0667` / `0.4706` / `0.1168` |

## 3. Methodological Limitations
1. **Small sample size (`n = 26`, `5` repos):** Too small for confirmatory hypothesis testing or narrow confidence intervals.
2. **Repository clustering:** `tqdm` accounts for 9/26 bugs (34.6%) and 119/195 FPs (61.0%); individual bugs within the same repository are not independent observations.
3. **Zero negative-example population:** TN, Specificity, and FPR are omitted (not fabricated).
4. **No paired LLM comparisons yet:** Paired Cohen's `d` and bootstrap CIs between A and B–F require live LLM executions once API credentials are provided.
5. **Pretraining contamination & patch ambiguity:** Older public BugsInPy commits may overlap modern LLM pretraining sets; 34/57 extracted patch hunks were ambiguous.
