# Phase 16 — Verification Baseline Audit

**Date:** 2026-12-24  
**Source Data:** Persisted SQLite runs from `p14-E` (`full26_e`) and `p15-E v2` (`p15_full26_e_v2`) across all 26 BugsInPy bugs  
**Model:** Google Gemini (`gemini-3.5-flash-lite`)

---

## 1. Key Quantitative Findings

| Metric | `p14-E` (Hard Reject) | `p15-E v2` (Hard Reject + `responseSchema`) |
| --- | ---: | ---: |
| Total Rejected Candidates | 78 | 107 |
| Rejected Candidates Overlapping Ground Truth | 2 | 2 |
| Active TP avg confidence | `0.873` (`n=6`) | `0.840` (`n=4`) |
| Active FP avg confidence | `0.868` (`n=44`) | `0.900` (`n=26`) |
| `line_window ±2` Precision / Recall / F1 | `0.1200` / `0.1154` / `0.1177` | `0.1034` / `0.0577` / `0.0741` |
| `function_level` Precision / Recall / F1 | `0.2653` / `0.2281` / `0.2453` | `0.1786` / `0.0877` / `0.1176` |

### Confidence Does NOT Separate TPs from FPs
- In `p14-E`, TP confidence (`0.873`) and FP confidence (`0.868`) differed by only **`0.005`**.
- In `p15-E v2`, FPs (`0.900`) actually had **higher** average confidence than TPs (`0.840`).
- **Implication:** Arbitrary raw model confidence thresholds cannot reliably filter false positives without empirical calibration.

---

## 2. Exact Rejected Findings That Overlapped Ground Truth

1. **`BugsInPy tqdm #1` (`p15-E v2`, `buggy/tqdm/contrib/__init__.py:41`, `logic_reviewer` — GENUINE ROOT-CAUSE BUG!):**
   - Exact verifier reason persisted in SQLite:
     > *"Let's check the source carefully: `return enumerate(tqdm_class(iterable, start, **tqdm_kwargs))` passes `start` to `tqdm_class`, which is indeed incorrect for `tqdm.__init__` since `tqdm.__init__` doesn't accept `start`. **Thus LOG-001 is actually Verified.**"*
   - **Root cause identified:** Autoregressive **field-ordering contradiction**! `VERIFICATION_RESPONSE_SCHEMA` listed `"decision"` **before** `"reason"`. Gemini emitted `"decision": "Rejected"` prematurely and then proved the bug was real inside `"reason"`!
2. **`BugsInPy PySnooper #2` (`p15-E v2`, `buggy/pysnooper/tracer.py:24`, `performance_reviewer`):**
   - Hard-rejected as *"micro-optimization nitpick in practice"* because frame locals are typically small.
3. **`BugsInPy PySnooper #3` (`p14-E`, `buggy/pysnooper/pysnooper.py:24-27`, `security_reviewer`):**
   - Hard-rejected as standard developer-configured tracing behavior (overlapped the real undefined-var region on line 26, though `security_reviewer` flagged path traversal rather than `NameError`).
4. **`BugsInPy httpie #2` (`p14-E`, `buggy/httpie/core.py:193-205`, `security_reviewer`):**
   - Hard-rejected as standard CLI entrypoint exception handling (overlapped the patched hunk region).

---

## 3. Verification Failure Modes Identified
1. **Premature Verdict Ordering (`decision` before `reason`):** Caused self-contradicting hard rejections like `tqdm #1`.
2. **Binary Over-Rejection:** `hard_reject` discarded plausible unproven findings instead of routing them to `Needs Human Review`.
3. **Missing Audit Fields on `PredictedFindingRecord`:** `verification_reason`, `verified_by`, `confidence_before_verification`, and `was_downgraded` were persisted in `BenchmarkRejectedOutput` rather than directly on every candidate prediction row.
4. **Uncalibrated Raw Model Confidence:** Reviewer agents return ~0.85–0.90 on both TPs and FPs.

---

## 4. Planned Phase 16 Fixes
1. **Three Explicit Verification Modes (`VerificationMode`):**
   - `hard_reject` — Preserves current strict baseline behavior.
   - `soft_downgrade` — Routes non-hallucinated, non-style uncertain/LLM-rejected findings lacking hard disproof to `Needs Human Review` (never promoted to `Confirmed Defect`, preserved out of confirmed count).
   - `calibrated` — Reason-first evidence policy: keeps **hallucinated paths, out-of-bounds lines, `AST-COMPLEXITY`, style-only notes, and concrete disproof** as `Rejected`; verifies directly source-grounded defects (`Verified`); and routes plausible/unproven logic/security/performance risks without concrete disproof to `Needs Human Review`.
2. **Reason-First JSON Schema Ordering:** Reorder `VERIFICATION_RESPONSE_SCHEMA` so `"reason"` is generated **before** `"decision"` (and keep `"decision"` / `"reason"` both required).
3. **Full Candidate Audit Telemetry:** Extend `PredictedFindingRecord` & `ConsolidatedFinding` with optional backward-compatible fields: `verification_reason`, `verified_by`, `confidence_before_verification`, `was_downgraded`, `verification_mode`.
4. **3-Repeat Live BugsInPy Evaluation:** Run `hard_reject` (A), `soft_downgrade` (B), and `calibrated` (C) **3 times each** across the 26 authentic BugsInPy bugs with the same checksums, model (`gemini-3.5-flash-lite`), and matching policies.
