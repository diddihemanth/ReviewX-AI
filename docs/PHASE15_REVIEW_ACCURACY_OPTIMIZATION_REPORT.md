# Phase 15 — ReviewX AI: Review Accuracy & Context Optimization Report

**Date:** 2026-12-24  
**Active Provider / Model:** Google Gemini (`gemini-3.5-flash-lite`)  
**Prompt Bundle SHA-256:** `c34f75c3a9c6ffa81e3df968739f861381733387257c4378c32cdf05d8579853`  
**Evaluation Population:** Same 26 authentic BugsInPy bugs & SHA-256 checksums as Phase 14  
**Historical Preservation:** **189** prior Phase 1–14 experiments untouched in `backend/reviewx.db`

---

## 1. Executive Summary & Phase 14 vs Phase 15 Measured Outcomes

Phase 15 targeted four evidence-backed root causes identified in [PHASE15_BASELINE_AUDIT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE15_BASELINE_AUDIT.md): malformed Gemini JSON on regex-heavy files, deterministic `%` string formatting mistaken for division-by-zero, silent bottom-of-file truncation in repository context, and wasted verifier calls rejecting `AST-COMPLEXITY` metrics.

**What measurably improved (100% SQLite-backed, zero mock fallback):**
- **Malformed JSON eliminated: `4` → `0` (`−100%`)** across all **130 / 130** completed Phase 15 runs (`p15-A` through `p15-E`, including `tqdm #4` and `tqdm #7`).
- **False positives decreased across ALL 5 configurations (`line_window ±2`):**
  - `A`: `28 → 24` (**−14.3%**), Precision `0.0345 → 0.0400`, F1 `0.0247 → 0.0259`
  - `B`: `39 → 31` (**−20.5%**), Precision `0.0930 → 0.1143`, F1 `0.0860 → 0.0919`, Median Latency **`6.8 s → 3.4 s` (−50.0%)**
  - `C`: `58 → 51` (**−12.1%**)
  - `D`: `55 → 47` (**−14.5%**), Precision `0.0678 → 0.0784`, F1 `0.0727 → 0.0776`, Tokens **`−3.4%`**, Median Latency **`6.5 s → 3.4 s` (−47.7%)**
  - `E`: `44 → 26` (**−40.9%**), Median Latency **`20.9 s → 16.8 s` (−19.9%)**
- **Function-level standalone Gemini (`p15-B`) achieved its highest precision and F1 yet:** `TP: 9 → 10`, `FP: 31 → 25`, **Precision `0.2250 → 0.2857` (+27.0% rel.)**, **F1 `0.1894 → 0.2174` (+14.8% rel.)**.

**What did NOT improve (reported honestly):**
- **Recall dropped under aggressive schema-constrained verification (`p15-E`):** `VERIFICATION_RESPONSE_SCHEMA` + deterministic `AST-COMPLEXITY` short-circuit pushed total rejections from `78 → 107` (FP `44 → 26`, **−40.9%**), but single-run recall dropped (`p14-E` `0.1154` → `p15-E` `0.0577` on `line_window ±2`; `0.2281` → `0.0877` on `function_level`).
- **Single-run variance (`run_count=1`):** `p15-C` caught fewer TPs than `p14-C` (`5` vs `6` strict; `10` vs `15` function-level), reinforcing that multi-repeat evaluation (`run_count=3`) is required before declaring small F1 deltas statistically significant.

---

## 2. Files Changed / Added

- `backend/app/services/llm_service.py` — Added `REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_RESPONSE_SCHEMA`, `VERIFICATION_RESPONSE_SCHEMA`, `MalformedLLMResponseError` (preserving safe 500-char excerpt), `retry_count` / `response_status` on `ProviderCallResult`, optional `response_schema` in `GeminiProvider`, and `invoke_structured_review()` (transient retries + max 1 bounded JSON retry).
- `backend/app/analyzers/ast_analyzer.py` — Excluded Python `%` string/bytes/f-string formatting (`str`/`bytes`/`JoinedStr` left operands on `ast.Mod`) from `AST-DIV-BY-ZERO-*`.
- `backend/app/schemas/repository.py` & `backend/app/repository_intelligence/repository_context.py` — Added `target_function` priority (never silently dropped by budget), compact per-file import headers, removed hardcoded synthetic fallback query, and added `target_function`, `target_file`, `included_imports`, `callers_included`, `callees_included`, `completeness_status`, and `truncation_warning`.
- `backend/app/agents/base_agent.py`, `logic_reviewer.py`, `security_reviewer.py`, `performance_reviewer.py` — Wired exact `AGENT_REVIEW_RESPONSE_SCHEMA` matching `RawAgentFinding` field-for-field.
- `backend/app/agents/verification_agent.py` — Deterministically short-circuited `AST-COMPLEXITY` maintainability metrics before invoking Gemini; wired `VERIFICATION_RESPONSE_SCHEMA`; added wording-flexible instruction.
- `backend/app/repository_intelligence/intelligence_service.py` & `backend/app/benchmarking/experiment_runner.py` — Wired `invoke_structured_review()` with `REVIEW_RESPONSE_SCHEMA` and recorded `retry_count`, `response_status`, and `raw_excerpt` cleanly.
- `frontend/src/types/review.ts` & `frontend/src/pages/ReviewResultsPage.tsx` — Surfaced `completeness_status`, `target_function`, `callers_included`/`callees_included`, `included_imports`, and `truncation_warning` in Repository Context tab.
- `backend/benchmarks/run_phase15_live.py` *(new)* — Phase 15 live-only, resume-safe BugsInPy runner.
- `backend/tests/test_phase15_optimization.py` *(new)* — 8 regression tests covering `responseSchema` payloads, JSON edge cases, retry recovery/exhaustion, `%` formatting AST fix, function-scoped context priority, deterministic `AST-COMPLEXITY` short-circuit, and `AGENT_REVIEW_RESPONSE_SCHEMA == RawAgentFinding` field parity.

---

## 3. Side-by-Side Full 26-Bug Comparison (Generated From SQLite)

Source files: [phase15_vs_phase14_comparison.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/phase15_vs_phase14_comparison.json) & [phase15_vs_phase14_comparison.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/phase15_vs_phase14_comparison.csv).

### 3.1 Primary Policy: `line_window` (±2, defect + risk only, strict 1-to-1)

| Config | Phase | Done | Malformed JSON | TP | FP | FN | Precision | Recall | F1 | Cross-File | Tokens | Median ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A** Static AST | P14 | 26 | 0 | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | 0/14 | 0 | 59 ms |
| **A** Fixed `%` AST | **P15** | 26 | 0 | 1 | **24** | 51 | **`0.0400`** | `0.0192` | **`0.0259`** | 0/14 | 0 | 43 ms |
| **B** Gemini Only | P14 | 24 | 2 | 4 | 39 | 46 | `0.0930` | `0.0800` | `0.0860` | 0/14 | 246,291 | 6,812 ms |
| **B** + `responseSchema` | **P15** | **26** | **0** | 4 | **31** | 48 | **`0.1143`** | `0.0769` | **`0.0919`** | 0/14 | 266,138 | **3,418 ms** |
| **C** Static + Gemini | P14 | 25 | 1 | **6** | 58 | 45 | `0.0938` | **0.1176** | **`0.1044`** | 0/14 | 266,329 | 4,533 ms |
| **C** + `responseSchema` | **P15** | **26** | **0** | 5 | **51** | 47 | `0.0893` | `0.0962` | `0.0926` | 0/14 | 266,290 | 4,304 ms |
| **D** Repo Intel + Gemini | P14 | 25 | 1 | 4 | 55 | 47 | `0.0678` | `0.0784` | `0.0727` | 0/14 | 236,692 | 6,538 ms |
| **D** + Func Context | **P15** | **26** | **0** | 4 | **47** | 48 | **`0.0784`** | `0.0769` | **`0.0776`** | 0/14 | **228,757** | **3,414 ms** |
| **E** Multi-Agent + Verify | P14 | 26 | 0 | **6** | 44 | 46 | **`0.1200`** | **0.1154** | **`0.1177`** | 1/14 | 961,312 | 20,933 ms |
| **E** Full Optimized (`v2`) | **P15** | **26** | **0** | 3 | **26** | 49 | `0.1034` | `0.0577` | `0.0741` | 0/14 | **953,914** | **16,768 ms** |

### 3.2 Separate Policy: `function_level` (Real-World Patches)

| Config | Phase 14 (TP / FP / FN · P / R / F1 · CF) | Phase 15 (TP / FP / FN · P / R / F1 · CF) |
| --- | --- | --- |
| **A** | 5 / 24 / 52 · `0.1724` / `0.0877` / `0.1163` · 1/16 | 4 / **21** / 53 · `0.1600` / `0.0702` / `0.0976` · 1/16 |
| **B** | 9 / 31 / 46 · `0.2250` / `0.1636` / `0.1894` · 3/16 | **10** / **25** / 47 · **`0.2857`** / **`0.1754`** / **`0.2174`** · 2/16 |
| **C** | **15** / 46 / 41 · **`0.2459`** / **`0.2679`** / **`0.2564`** · 3/16 | 10 / 45 / 47 · `0.1818` / `0.1754` / `0.1785` · 1/16 |
| **D** | 14 / 44 / 42 · `0.2414` / `0.2500` / `0.2456` · 3/16 | 9 / **40** / 48 · `0.1837` / `0.1579` / `0.1698` · 1/16 |
| **E** | 13 / 36 / 44 · `0.2653` / `0.2281` / `0.2453` · 2/16 | 5 / **23** / 52 · `0.1786` / `0.0877` / `0.1176` · 1/16 |

### 3.3 Agent & Verifier Breakdown (`p14-E` vs `p15-E v2`)
- **`p14-E`:** Total rejected **`78`** (`valid_gt_rejected = 2`) — `static_analysis`: `63/101`, `logic_reviewer`: `4/29`, `performance_reviewer`: `5/14`, `security_reviewer`: `8/17`.
- **`p15-E (v2)`:** Total rejected **`107`** (`valid_gt_rejected = 2`) — `static_analysis`: **`85/98`** (deterministic `AST-COMPLEXITY` short-circuit worked cleanly), `logic_reviewer`: `10/29`, `performance_reviewer`: `8/11`, `security_reviewer`: `13/17`.

### 3.4 Schema Mismatch Bug Caught & Fixed Mid-Phase
During the first `p15_full26_e` run, `base_agent.py` inadvertently passed `REVIEW_RESPONSE_SCHEMA` (Phase 1 keys: `explanation`, `why_problematic`, `verification_status`) instead of `RawAgentFinding`'s keys (`description`, `reasoning`, `status`, `evidence`). SQLite inspection immediately revealed `detected_by = {'static_analysis': 98}` (`TP=1, FP=11`). That run is preserved honestly as `p15_full26_e` in SQLite, fixed via `AGENT_REVIEW_RESPONSE_SCHEMA` + regression test, and cleanly re-run as `p15_full26_e_v2`.

---

## 4. Verification Results
- **Backend pytest:** `python -m pytest backend/tests -q --tb=short` → **`97 passed, 1 warning`** in 21.31s.
- **Frontend build:** `npm.cmd run build --prefix frontend` → **`tsc && vite build` passed** (`1630 modules`, `dist/assets/index-BqYjf9co.js 480.40 kB`).
- **Live Gemini Pilot (`p15_pilot5`):** `20 / 20` completed, `0` failures, `0` malformed JSON (including `tqdm #4` & `tqdm #7`).
- **Full 26-bug Live Gemini (`p15_full26_abcd` + `p15_full26_e_v2`):** **130 / 130** bugs completed across A–E (with `httpie #3` and `httpie #4` transiently hitting HTTP 429 RPM bursts, preserved & recovered via `--resume`), **`0` malformed JSON**, **1,715,099** actual provider-reported tokens (`266,138 + 266,290 + 228,757 + 953,914`).
- **Exports:** [p15_pilot5.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/p15_pilot5.json), [p15_full26_abcd.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/p15_full26_abcd.json), [p15_full26_e_v2.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/p15_full26_e_v2.json), [phase15_vs_phase14_comparison.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/phase15_vs_phase14_comparison.json), [phase15_vs_phase14_comparison.csv](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/phase15_results/phase15_vs_phase14_comparison.csv).

---

## 5. Limitations & Next Recommended Improvement
1. Single run (`run_count=1`) per config/bug leaves LLM non-determinism unmeasured (`p14-C` vs `p15-C` variance).
2. `p15-E`'s stricter `VERIFICATION_RESPONSE_SCHEMA` rejected more real LLM findings (`31/57` LLM candidates vs `17/60` in `p14-E`); tune verifier threshold to prefer `Needs Human Review` instead of hard `Rejected` for plausible logic/security risks lacking disproof.
3. **Top next engineering step:** Run a **3-repeat stability ablation (`run_count=3`)** comparing soft-downgrade verification vs. hard-reject verification on BugsInPy using the now-reliable `responseSchema` pipeline.
