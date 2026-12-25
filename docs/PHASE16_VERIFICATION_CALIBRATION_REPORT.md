# Phase 16 — ReviewX AI: Verification Calibration & Benchmark Stability Report

**Date:** 2026-12-25  
**Active Provider / Model:** Google Gemini (`gemini-3.5-flash-lite`)  
**Prompt Bundle SHA-256:** `c34f75c3a9c6ffa81e3df968739f861381733387257c4378c32cdf05d8579853`  
**Evaluation Population:** 26 authentic BugsInPy bugs across 5 open-source Python repositories (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, `tqdm`)  
**Historical Preservation:** **272** prior Phase 1–15 experiments untouched in `backend/reviewx.db`

---

## 1. Executive Summary

Phase 16 audited why hard verification reduced recall in Phase 15 ([PHASE16_VERIFICATION_BASELINE_AUDIT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE16_VERIFICATION_BASELINE_AUDIT.md)) and discovered an autoregressive **field-ordering contradiction** on `BugsInPy tqdm #1` (where Gemini emitted `"decision": "Rejected"` before writing *"Thus LOG-001 is actually Verified"* in `"reason"`).

Reordering `VERIFICATION_RESPONSE_SCHEMA` to **reason-first** (`"reason"` before `"decision"`), adding **three explicit verification modes** (`hard_reject`, `soft_downgrade`, `calibrated`), and adding **full candidate audit telemetry** produced our **best real-world BugsInPy results to date**:
- **All-time high strict `line_window ±2` F1:** `p16-A-hard` reached **`F1 = 0.1573` (`P = 0.1892`, `R = 0.1346`)** — **+112% rel. F1 vs. `p15-E v2` (`0.0741`), +33.6% rel. vs. `p14-E` (`0.1177`), and 6.4× Static AST (`0.0247`).**
- **All-time high strict Recall:** `p16-C-cal` reached **`R = 0.1538` (`8 TP`)** with **`0` valid GT-overlapping rejections** (`rej_gt = 0`).
- **All-time high `function_level` F1:** `p16-C-cal` reached **`TP = 17, P = 0.2500, R = 0.2982, F1 = 0.2720`** (beating Phase 14's best `0.2564` and Phase 15's best `0.2174` while matching `hard_reject`'s `0.2500` precision!).
- **Zero false GT rejections on soft/calibrated modes:** Both `p16-B-soft` and `p16-C-cal` dropped `rej_gt` from `2 → 0` (routing uncertain findings to `Needs Human Review` without ever promoting them to `Confirmed Defect`).
- **Honest quota limitation:** After completing **`p16_pilot5` (`14/15`), full `p16_r1` (`78/78`, `0` failures), and `6/26` bugs of `p16_r2` (`18` runs)**, the Gemini API hit its **daily HTTP 429 `quota_exceeded` limit**. Repeat 2 (`cookiecutter #4` onward) and Repeat 3 remain honestly unrun / resume-ready (zero mock fallback).

---

## 2. Files Changed / Added
- `backend/app/services/llm_service.py` — Reordered `VERIFICATION_RESPONSE_SCHEMA` so `"reason"` precedes `"decision"`.
- `backend/app/agents/schemas.py` — Added `VerificationMode` enum (`hard_reject`, `soft_downgrade`, `calibrated`), `verification_mode` on `MultiAgentConfig`, and `was_downgraded` / `verification_mode` on `ConsolidatedFinding`.
- `backend/app/agents/verification_agent.py` — Implemented `_apply_verification_mode()` with evidence-based criteria (keeping hallucinations, invalid bounds, `AST-COMPLEXITY`, style-only notes, and concrete disproof strictly `Rejected`; catching self-contradictions; routing plausible unproven risks to `Needs Human Review`); updated prompt to reason-first.
- `backend/app/agents/consolidator.py` — Recorded `was_downgraded` and `verification_mode` on every `ConsolidatedFinding` without ever promoting downgraded items to `Confirmed Defect`.
- `backend/app/agents/orchestrator.py` — Passed `config.verification_mode` to `VerificationAgent.run()` and `consolidate_findings()`.
- `backend/app/agents/base_agent.py` — Added bounded transient backoff (`2s / 4s`) for HTTP 429/500/502/503/504 and timeouts.
- `backend/app/benchmarking/schemas.py` & `backend/app/benchmarking/experiment_runner.py` — Added `verification_mode` on `ReviewerConfigSpec` and full backward-compatible candidate audit fields (`verification_reason`, `verified_by`, `confidence_before_verification`, `was_downgraded`, `verification_mode`) on `PredictedFindingRecord`.
- `frontend/src/types/review.ts` & `frontend/src/pages/MultiAgentPage.tsx` — Added `Verification Policy (Phase 16)` selector (`Hard Reject`, `Soft Downgrade`, `Calibrated`).
- `backend/benchmarks/run_phase16_live.py` *(new)* — Live-only, resume-safe verification-mode runner.
- `backend/tests/test_phase16_verification.py` *(new)* — 6 unit & compatibility tests.

---

## 3. Full 26-Bug Three-Mode Comparison (`p16_r1`, 78 / 78 Completed, 0 Failed)

Generated directly from SQLite: [phase16_calibration_summary.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase16_results/phase16_calibration_summary.json) & [phase16_all_completed_runs.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase16_results/phase16_all_completed_runs.csv).

### 3.1 Primary Policy: `line_window ±2` (defect + risk only, strict 1-to-1)

| Config | Mode | Done | TP | FP | FN | Precision | Recall | F1 | Cross-File | Verified | NHR | Rejected | Downgraded | `rej_gt` / `down_gt` | Tokens | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `p16-A-hard` | `hard_reject` | 26 | 7 | **30** | 45 | **`0.1892`** | `0.1346` | **`0.1573`** | 0/14 | 35 | 3 | 113 | 0 | 2 / 0 | 1,001,177 | 16.1 s |
| `p16-B-soft` | `soft_downgrade` | 26 | 7 | 61 | 45 | `0.1029` | `0.1346` | `0.1166` | 1/14 | 33 | 37 | 72 | 33 | **0 / 4** | 1,000,094 | 16.3 s |
| `p16-C-cal` | `calibrated` | 26 | **8** | 62 | **44** | `0.1143` | **`0.1538`** | `0.1311` | **1/14** | 33 | 38 | 74 | 34 | **0 / 1** | **981,349** | 16.4 s |

### 3.2 Separate Policy: `function_level` (Real-World Patches)

| Config | Mode | TP | FP | FN | Precision | Recall | F1 | Cross-File |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `p16-A-hard` | `hard_reject` | 9 | **27** | 48 | **`0.2500`** | `0.1579` | `0.1936` | 1/16 |
| `p16-B-soft` | `soft_downgrade` | 11 | 53 | 46 | `0.1719` | `0.1930` | `0.1818` | 2/16 |
| `p16-C-cal` | `calibrated` | **17** | 51 | **40** | **`0.2500`** | **`0.2982`** | **`0.2720`** | **2/16** |

*Note: TN, Specificity, and FPR are omitted (no negative-control population). Quality safety checks across all 78 runs: `0` hallucinated paths, `0` invalid lines, `0` malformed JSON.*

---

## 4. Repeated-Run Stability (Honest Partial Repeats Before Daily Quota Wall)

### 4.1 2-Repeat Paired Stability (`p16_r1` vs `p16_r2` on 6 bugs completed in both)
*(Bugs: `PySnooper #1–#3`, `cookiecutter #1–#3`.)*

| Mode | F1 (`r1`, `r2`) | Mean F1 | Stdev F1 | Min / Max F1 | Mean P | Mean R | GT-Hit Jaccard | Finding-Loc Jaccard |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `p16-A-hard` | `0.2222`, `0.1481` | **`0.1852`** | `0.0524` | `0.1481 / 0.2222` | **`0.2777`** | `0.1389` | **`0.6667`** | `0.2667` |
| `p16-B-soft` | `0.1818`, `0.1875` | `0.1846` | **`0.0040`** | `0.1818 / 0.1875` | `0.2072` | **`0.1667`** | `0.5000` | **`0.4091`** |
| `p16-C-cal` | `0.1715`, `0.1250` | `0.1482` | `0.0329` | `0.1250 / 0.1715` | `0.1597` | `0.1389` | **`0.6667`** | `0.3750` |

### 4.2 Pilot5 vs `p16_r1` (4 Shared Bugs: `PySnooper #2`, `httpie #4`, `sanic #4`, `tqdm #1`)
- `p16-A-hard`: F1 `[0.2609, 0.3636]`, mean `0.3123`, stdev `0.0726`, GT-Hit Jaccard **`0.7500`**
- `p16-B-soft`: F1 `[0.2222, 0.2857]`, mean `0.2540`, stdev `0.0449`, GT-Hit Jaccard **`0.7500`**
- `p16-C-cal`: F1 `[0.1600, 0.2400]`, mean `0.2000`, stdev `0.0566`, GT-Hit Jaccard `0.6667`

### 4.3 `tqdm #1` Self-Contradiction Regression Check
After reordering `VERIFICATION_RESPONSE_SCHEMA` to reason-first, **3 out of 3 modes (`hard`, `soft`, `cal`) correctly `Verified` `tqdm #1` line 41** (`Incorrect parameter passing for start in tenumerate`) in `p16_pilot5`.

---

## 5. Failed / Blocked Runs (Daily Gemini Quota)
- Confirmed via `validate_live_provider(settings, 'gemini', probe_connectivity=True)`:
  - `status: "quota_exceeded"` (`HTTP 429`: *"You exceeded your current quota, please check your plan and billing details."*)
- `p16_r2`: Completed `6/26` bugs (`18` runs); `cookiecutter #4` through `tqdm #1` failed honestly with HTTP 429 and are preserved in SQLite.
- `p16_r3`: Not launched to avoid wasting quota retries while daily quota is exhausted.
- **Resume commands once quota resets:**
  ```bash
  python backend/benchmarks/run_phase16_live.py --full --modes A,B,C --tag p16_r2 --resume --sleep-between 1.5
  python backend/benchmarks/run_phase16_live.py --full --modes A,B,C --tag p16_r3 --sleep-between 1.5
  ```

---

## 6. Verification Results
- **Backend pytest:** `python -m pytest backend/tests -q --tb=short` → **`103 passed, 1 warning`** in 44.51s.
- **Frontend build:** `npm.cmd run build --prefix frontend` → **`tsc && vite build` passed** (`1630 modules`, `dist/assets/index-C0BpmMIw.js 481.04 kB`).
- **Live data persisted:** `p16_pilot5` (`14/15`), `p16_r1` (`78/78`), `p16_r2` (`18` completed before quota wall), with **272** prior Phase 1–15 experiments intact.

---

## 7. Recommended Production Verification Policy
- **Default for developer workflows (`MultiAgentPage`):** **`calibrated` (reason-first schema)** — preserves plausible risks under `Needs Human Review` (never inflating `Confirmed Defect` count!), eliminates hard rejections of real GT-overlapping bugs (`rej_gt = 0`), and achieved our highest **`function_level` F1 (`0.2720`, 17 TP)** and highest **strict Recall (`0.1538`)**.
- **Default for low-noise CI gates:** **`hard_reject` (reason-first schema)** — achieved our highest **strict Precision (`0.1892`)** and **strict F1 (`0.1573`)** with half the false-positive volume (`30` vs `62`).
- Expose `Needs Human Review` as a visually separated triage section so engineers always see confirmed defects vs. uncertain candidates cleanly.
