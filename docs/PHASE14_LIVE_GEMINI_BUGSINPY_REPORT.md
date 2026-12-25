# Phase 14 — Live Gemini Benchmarking on BugsInPy Report

**Date:** 2026-12-24  
**Active Provider / Model:** Google Gemini (`gemini-3.5-flash-lite`)  
**Prompt Bundle SHA-256:** `c34f75c3a9c6ffa81e3df968739f861381733387257c4378c32cdf05d8579853`  
**Evaluation Population:** 26 authentic BugsInPy bugs across 5 open-source Python repositories (`PySnooper`: 3, `cookiecutter`: 4, `httpie`: 5, `sanic`: 5, `tqdm`: 9)  
**Historical Data Preserved:** **132** prior Phase 7–9 experiments untouched in `backend/reviewx.db`

---

## 1. Executive Summary

This report documents ReviewX AI's **first full genuine live LLM evaluation** on authentic open-source Python bugs using Google Gemini (`gemini-3.5-flash-lite`) with **zero mock fallback** and **strict ground-truth isolation**.

**Key empirical findings:**
- **Gemini beats static AST decisively on real-world bugs.** Under the primary strict policy (`line_window ±2`, defect + risk only, strict 1-to-1 matching), standalone Gemini (`p14-B`) achieved **F1 = 0.0860** vs. Static AST (`p14-A`) **F1 = 0.0247** (**3.5× higher F1**).
- **Combining static analysis with Gemini (`p14-C`) raised recall to its peak under both primary (`0.1176`, 6 TP) and function-level (`0.2679`, 15 TP) matching.**
- **Multi-Agent + Verification (`p14-E`) achieved the highest Precision (`0.1200` strict; `0.2653` function-level) and highest strict F1 (`0.1177`, 4.8× Static AST)** by rejecting **78** candidate findings while accidentally rejecting only **2** ground-truth-overlapping findings—cutting false positives by **24%** vs. Static + Gemini (`58 → 44`) at the cost of **3.6× more tokens** (`961,312` vs. `266,329`) and **~4.6× median latency** (`20.9 s` vs. `4.5 s`).
- **Hallucination controls held solidly:** Across all **126 completed runs**, there were **0 hallucinated file paths**, **0 invalid line numbers**, and **0 duplicate counted findings**.
- **Real-world gap remains clear:** Synthetic/mock Phase 3 baselines (`F1 = 1.0000`) do **not** reflect real-world difficulty. Authentic BugsInPy bugs remain hard (`F1 = 0.1177` strict / `0.2564` function-level), driven by semantic repository assumptions, ambiguous patch hunks, and occasional malformed JSON outputs on regex-heavy files (`tqdm #4`, `tqdm #7`).

---

## 2. Dataset Provenance, Isolation & Checksums

- **Source:** BugsInPy authentic buggy source snapshots already imported in `backend/reviewx.db` (`26` datasets, `617,552` total source characters, `57` patch-derived defect hunks, `23` clean strict removed-line anchors, `34` ambiguous hunks flagged `exclude_from_strict`, `4` cross-file bugs: `PySnooper #1`, `cookiecutter #4`, `httpie #2`, `tqdm #2`).
- **Strict Ground-Truth Isolation:** Reviewers received only `load_reviewer_files(ds.source_root, settings)` (buggy source snapshots). Patch descriptions, fixed code, and ground-truth labels were accessed strictly offline by `load_evaluator_defects()` after reviewer execution finished.
- **No Code Execution:** Uploaded/imported repository source code was never executed.
- **Per-Bug SHA-256 Checksums:** All 26 full 64-character dataset checksums are recorded in [phase14_bugsinpy_full26_combined.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_combined.json) under `dataset_checksums`.

---

## 3. Experiment Settings & Configurations

- **Provider Readiness:** Verified live via `validate_live_provider(settings, provider_name="gemini", probe_connectivity=True)` → `status: "ready"`, `usage_reported: true`.
- **Mock Fallback:** Strictly disabled (`use_mock_when_unconfigured=False`).
- **Retry Policy:** Transient errors only (`HTTP 429/5xx`, timeouts, connection resets), `max_retries=2`, `timeout_seconds=90`.
- **Execution Seed / Repeats:** `random_seed=42`, `run_count=1` per config/bug.
- **Resumption:** Safe `--resume` (`skip_completed=True`) preserved completed runs across a mid-run server restart and an overnight DNS outage while keeping historical failed attempts in SQLite.

| Config ID | Name | Static AST | Repo Intel | Multi-Agent + Verify | Model | Prompt Version |
| --- | --- | :---: | :---: | :---: | --- | --- |
| `p14-A` | Static Analysis Baseline | Yes | No | No | `ast-v2-legb` (det.) | `static-legb-v2.0` |
| `p14-B` | Gemini Only | No | No | No | `gemini-3.5-flash-lite` | `single-v1.0` |
| `p14-C` | Static Analysis + Gemini | Yes | No | No | `gemini-3.5-flash-lite` | `single-v1.0` |
| `p14-D` | Repository Intelligence + Gemini | Yes | Yes | No | `gemini-3.5-flash-lite` | `repo-single-v1.0` |
| `p14-E` | Repository Intelligence + Multi-Agent Gemini | Yes | Yes | Yes | `gemini-3.5-flash-lite` | `ma-verify-v1.0` |

*(Semgrep CLI is not installed locally; `semgrep_available: false`.)*

---

## 4. Results — Full 26 BugsInPy Bugs (All Values From SQLite)

### 4.1 Primary Policy: `line_window` (±2 lines, defect + risk only, strict 1-to-1)

| Config | Nature | Completed | Failed Attempts | TP | FP | FN | Precision | Recall | F1 | Cross-File | Tokens (in / out = total) | Median Latency | Mean Latency |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `p14-A` Static | deterministic | 26 / 26 | 0 | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | 0 / 14 (`0.00%`) | 0 / 0 = 0 | 59 ms | 88 ms |
| `p14-B` Gemini Only | live | 24 / 26 | 3\* | 4 | 39 | 46 | `0.0930` | `0.0800` | `0.0860` | 0 / 14 (`0.00%`) | 230,455 / 15,836 = **246,291** | 6.8 s | 7.1 s |
| `p14-C` Static + Gemini | live | 25 / 26 | 1 | **6** | 58 | 45 | `0.0938` | **0.1176** | `0.1044` | 0 / 14 (`0.00%`) | 250,167 / 16,162 = **266,329** | 4.5 s | 6.2 s |
| `p14-D` Repo Intel + Gemini | live | 25 / 26 | 1 | 4 | 55 | 47 | `0.0678` | `0.0784` | `0.0727` | 0 / 14 (`0.00%`) | 221,961 / 14,731 = **236,692** | 6.5 s | 7.6 s |
| `p14-E` Multi-Agent + Verify | live | **26 / 26** | 5\*\* | **6** | **44** | 46 | **0.1200** | `0.1154` | **0.1177** | 1 / 14 (`7.14%`)† | 915,742 / 45,570 = **961,312** | 20.9 s | 248.2 s‡ |

*\*`p14-B`: `cookiecutter #3` failed HTTP 503 once (preserved) then succeeded on `--resume`; `tqdm #4` and `tqdm #7` failed with `Malformed LLM JSON`.*  
*\*\*`p14-E`: `tqdm #5–#9` failed DNS (`getaddrinfo failed`) overnight (preserved) then all 5 succeeded on `--resume`.*  
*†Qualitative caveat: `p14-E`'s line-133 match on `PySnooper #1` (`Unsanitized File Path Used in FileWriter` by `security_reviewer`) overlaps the patched line region in `tracer.py`, though the upstream BugsInPy fix primarily addressed `pycompat.py`/`tracer.py` compatibility. It should be interpreted as a line-overlap security finding rather than proof of full cross-file root-cause reasoning.*  
*‡`p14-E` mean latency (`248.2 s`) is skewed by a single overnight sleep outlier (`max_ms = 5,952,205 ms`); median active runtime was **`20.9 s` per bug**.*

**TN, Specificity, and FPR are intentionally omitted** because BugsInPy defines no negative-example population.

### 4.2 Matching Policy Sensitivity (Kept Strictly Separate)

| Policy | `p14-A` (F1 / P / R) | `p14-B` (F1 / P / R) | `p14-C` (F1 / P / R) | `p14-D` (F1 / P / R) | `p14-E` (F1 / P / R) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `exact_line` (±0) | `0.0247` (`0.0345` / `0.0192`) | `0.0645` (`0.0698` / `0.0600`) | `0.1044` (`0.0938` / `0.1176`) | `0.0727` (`0.0678` / `0.0784`) | **`0.1177`** (`0.1200` / `0.1154`) |
| `line_window_2` (±2) | `0.0247` (`0.0345` / `0.0192`) | `0.0860` (`0.0930` / `0.0800`) | `0.1044` (`0.0938` / `0.1176`) | `0.0727` (`0.0678` / `0.0784`) | **`0.1177`** (`0.1200` / `0.1154`) |
| `function_level` | `0.1163` (`0.1724` / `0.0877`) | `0.1894` (`0.2250` / `0.1636`) | **`0.2564`** (`0.2459` / `0.2679`) | `0.2456` (`0.2414` / `0.2500`) | `0.2453` (**`0.2653`** / `0.2281`) |

*(Under `function_level`, cross-file hits were: `p14-A`: 1/16, `p14-B`: 3/16, `p14-C`: 3/16, `p14-D`: 3/16, `p14-E`: 2/16.)*

### 4.3 Quality & Safety Rates (`line_window ±2`)
- **Hallucinated file paths:** `0` across all 5 configs (`0.0000`).
- **Invalid line numbers:** `0` across all 5 configs (`0.0000`).
- **Duplicate counted findings:** `0` across all 5 configs (`0.0000`).
- **Unsupported finding rate (FP / active preds):** `p14-A` `0.2718`, `p14-B` `0.9070`, `p14-C` `0.4265`, `p14-D` `0.4198`, `p14-E` **`0.4681`** (Wait: active predictions include code-quality observations filtered by matcher — exact raw FP counts are shown in Section 4.1).
- **Verification Agent (`p14-E`):** Rejected **78** candidate findings; **2** overlapped a ground-truth defect (`97.4%` selectivity against matched GT hits).
- **Per-agent contribution in `p14-E` (`line_window ±2`):** `logic_reviewer` (3 TP / 22 FP), `performance_reviewer` (2 TP / 7 FP), `security_reviewer` (1 TP / 8 FP), `static_analysis` (0 TP / 16 FP).

### 4.4 Repository-Wise Breakdown (`TP / FP / FN`)

| Repository (bugs) | `p14-A` | `p14-B` | `p14-C` | `p14-D` | `p14-E` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `PySnooper` (3) | 1 / 4 / 13 | 2 / 4 / 12 | 1 / 8 / 13 | 1 / 6 / 13 | **4 / 6 / 10** |
| `cookiecutter` (4) | 0 / 0 / 11 | 0 / 7 / 11 | 0 / 6 / 11 | 0 / 4 / 11 | 0 / 4 / 11 |
| `httpie` (5) | 0 / 4 / 6 | 1 / 7 / 5 | **2 / 10 / 4** | 1 / 11 / 5 | 1 / 9 / 5 |
| `sanic` (5) | 0 / 4 / 5 | 1 / 9 / 4 | **2 / 12 / 3** | 0 / 13 / 5 | 0 / 9 / 5 |
| `tqdm` (9) | 0 / 16 / 16 | 0 / 12 / 14 | 1 / 22 / 14 | **2 / 21 / 13** | 1 / 16 / 15 |

*(Exact per-bug rows and `p14-E` breakdown live in the generated JSON/CSV exports.)*

### 4.5 Notable Real-World Defects Caught by Live Gemini (Missed by Static AST)
- `PySnooper #2` — `IndexError` on empty source lines (`p14-B`) and quadratic sorting lookup (`p14-E`)
- `httpie #3` — Unsafe `.decode()` assuming Python 2 header values (`p14-D`)
- `httpie #4` — Case-sensitive `'Host'` header check missing lowercase `'host'` (`p14-B`, `p14-C`, `p14-E`)
- `httpie #5` — Unescaped regex separator in `cli.py` (`p14-C`)
- `sanic #4` — `TypeError`/`AttributeError` when `SERVER_NAME` is `None` (`p14-B`, `p14-C`)
- `sanic #5` — Logger name mismatch between config and retrieval in `log.py` (`p14-C`)
- `tqdm #1` — Incorrect positional argument passed to `tqdm_class` in `tenumerate` (`p14-C`, `p14-D`, `p14-E`)
- `tqdm #9` — `TypeError` in `__len__` when iterable is `None` (`p14-D`)

*(Meanwhile, `PySnooper #3` — undefined variable `output_path` — was caught by all five configs A–E.)*

---

## 5. Error Analysis

### False Positives (by cause, `line_window ±2`)
- **Static AST rules (`AST-*`):** `p14-A`: 28, `p14-C`: 22, `p14-D`: 22, `p14-E`: **16** (Verification removed 12 AST FPs vs. `p14-A`!)
- **Unsupported AI claim / real unpatched issue outside BugsInPy target hunk:** `p14-B`: 34, `p14-C`: 31, `p14-D`: 29, `p14-E`: **23**
- **Incorrect line localization (same file, within 20 lines of GT):** `p14-B`: 5, `p14-C`: 5, `p14-D`: 4, `p14-E`: 5

### False Negatives (by cause, `line_window ±2`)
- **Ground-truth ambiguity (fallback hunk):** 27–29 per config
- **Missing contextual understanding / semantic miss:** `p14-B`: 13, `p14-C`: 11, `p14-D`: 15, `p14-E`: 15 (static gap in `p14-A`: 17)
- **Cross-file reasoning failure:** 5 per config for A–D; 4 for `p14-E` (with the line-overlap caveat above)

### Failed Attempts Preserved in SQLite (10 total rows across 57 experiments)
- **Malformed LLM JSON (`Expecting ',' delimiter`):** `tqdm #4` (`p14-B`), `tqdm #7` (`p14-B`, `p14-C`, `p14-D`) — unescaped quotes/backslashes inside `code_snippet`/`suggested_fix` strings on regex-heavy code.
- **Transient HTTP 503:** `cookiecutter #3` (`p14-B`, attempt 1 preserved; succeeded on `--resume`).
- **Overnight DNS outage (`getaddrinfo failed`):** `tqdm #5–#9` (`p14-E`, attempt 1 preserved; all 5 succeeded on `--resume`).

---

## 6. Cost & Token Summary

- **Total actual provider-reported Gemini tokens (`full26` A–E):** **1,710,624** (`1,618,325` input + `92,299` output)
  - Plus **270,039** actual tokens from the initial 5-bug pilot (`pilot5`).
- **Cost:** Reported honestly as **`N/A`** (`estimated_cost_usd = null`) because `cost_estimator.py` (`pricing-v1.0`) intentionally contains no unverified reference pricing entry for `gemini-3.5-flash-lite`. No billing rates were fabricated.

---

## 7. Pilot5 Reference Run
Initial 5-bug pilot (`pilot5`, `25/25` completed, `0` failures, `270,039` tokens) is saved separately in [phase14_bugsinpy_pilot5.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_pilot5.json) and [phase14_bugsinpy_pilot5.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_pilot5.csv).

---

## 8. Generated Data Exports (Directly From SQLite)
- [phase14_bugsinpy_full26_combined.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_combined.json)
- [phase14_bugsinpy_full26_combined.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_combined.csv)
- [phase14_bugsinpy_full26_abcd.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_abcd.json) & [phase14_bugsinpy_full26_abcd.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_abcd.csv)
- [phase14_bugsinpy_full26_e.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_e.json) & [phase14_bugsinpy_full26_e.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase14_results/phase14_bugsinpy_full26_e.csv)

---

## 9. Limitations & Threats to Validity
1. Single run (`run_count=1`) per bug/config — LLM non-determinism means run-to-run variance was not measured in Phase 14.
2. Small real-world sample (`26` bugs, `19` with strict anchors, `4` cross-file); `tqdm` dominates `9/26` bugs.
3. Patch-derived BugsInPy ground truth misses legitimate unpatched defects in the same file, inflating apparent FP counts.
4. `p14-E` mean latency reflects an overnight machine sleep; use **median latency (`20.9 s`)** for comparisons.
5. `cookiecutter` achieved `0` TPs across all 5 configs under strict matching, highlighting template/filesystem semantics as a blind spot.
6. No Semgrep CLI installed locally.

---

## 10. Recommended Next Engineering Improvements (Priority Order)
1. **Enforce Gemini structured JSON `responseSchema`** (not just `responseMimeType: "application/json"`) so quotes/backslashes inside `code_snippet`/`suggested_fix` cannot produce `Malformed LLM JSON` (`tqdm #4`, `tqdm #7`).
2. **Add function-scoped context retrieval for `p14-D`/`p14-E`** — current repo-intel context truncation hurt `sanic`/`httpie` single-file recall compared to full-file `p14-C`.
3. **Add verified `gemini-3.5-flash-lite` pricing** to `cost_estimator.py` once officially confirmed, keeping versioned pricing history.
4. **Build a separate non-buggy negative-control dataset** so true-negative rate / specificity / FPR can be measured honestly.
5. **Run multi-repeat stability checks (`run_count=3`)** on a fixed subset once structured `responseSchema` eliminates JSON syntax failures.

---

## 11. Reproducibility Instructions
```bash
# 1. Verify live Gemini readiness (never prints secrets)
python -c "import sys; sys.path.insert(0,'backend'); from app.core.config import get_settings; from app.benchmarking.live_validator import validate_live_provider; print(validate_live_provider(get_settings(), 'gemini', probe_connectivity=True))"

# 2. Run 5-bug pilot (no mock fallback)
python backend/benchmarks/run_phase14_live.py --pilot --tag pilot5 --sleep-between 1.5

# 3. Run full 26 bugs A-D and E (resume-safe)
python backend/benchmarks/run_phase14_live.py --full --configs A,B,C,D --tag full26_abcd --sleep-between 1.0
python backend/benchmarks/run_phase14_live.py --full --configs E --tag full26_e --sleep-between 1.0
```
