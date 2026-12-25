# Phase 15 — Baseline Audit (Evidence From Phase 14 BugsInPy)

**Date:** 2026-12-24  
**Baseline Dataset:** 26 authentic BugsInPy bugs (`617,552` chars, `57` patch hunks, `23` clean strict anchors, `34` ambiguous hunks, `4` cross-file bugs)  
**Baseline Model:** Google Gemini (`gemini-3.5-flash-lite`)  
**Prompt Bundle SHA-256:** `c34f75c3a9c6ffa81e3df968739f861381733387257c4378c32cdf05d8579853`

---

## 1. Phase 14 Baseline Summary (`line_window ±2`, defect + risk only, strict 1-to-1)

| Config | Completed | TP | FP | FN | Precision | Recall | F1 | Cross-File | Tokens | Median Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `p14-A` Static AST | 26 / 26 | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | 0 / 14 | 0 | 59 ms |
| `p14-B` Gemini Only | 24 / 26 | 4 | 39 | 46 | `0.0930` | `0.0800` | `0.0860` | 0 / 14 | 246,291 | 6.8 s |
| `p14-C` Static + Gemini | 25 / 26 | 6 | 58 | 45 | `0.0938` | `0.1176` | `0.1044` | 0 / 14 | 266,329 | 4.5 s |
| `p14-D` Repo Intel + Gemini | 25 / 26 | 4 | 55 | 47 | `0.0678` | `0.0784` | `0.0727` | 0 / 14 | 236,692 | 6.5 s |
| `p14-E` Multi-Agent + Verify | 26 / 26 | 6 | 44 | 46 | `0.1200` | `0.1154` | `0.1177` | 1 / 14† | 961,312 | 20.9 s |

---

## 2. Evidence-Backed Root Causes Identified

### RC-1: Malformed Gemini JSON on Regex-/Escape-Heavy Files (High)
- **Evidence:** `4` of `5` permanent non-network run failures in Phase 14 `full26_abcd` were `JSONDecodeError: Expecting ',' delimiter`:
  - `BugsInPy tqdm #4` (`p14-B`, char `1433`, `_tqdm.py` `50,830` chars / `1,307` lines)
  - `BugsInPy tqdm #7` (`p14-B`, `p14-C`, `p14-D`, `_main.py` `6,379` chars / `206` lines)
- **Root Cause:** `GeminiProvider.generate_json_with_metadata()` in `backend/app/services/llm_service.py` set `responseMimeType: "application/json"` **without** a strict `responseSchema`. Furthermore, `classify_provider_error()` treated `json.JSONDecodeError` / `ValueError` as non-retryable, and `experiment_runner.py` called `validate_llm_json()` outside the retry loop.

### RC-2: Deterministic `%` String Formatting Mistaken for Division-by-Zero (High)
- **Evidence:** Phase 14 `BenchmarkRejectedOutput` rows on `BugsInPy httpie #1` caught our own Verification Agent rejecting `AST-DIV-BY-ZERO-PARAM` twice with:
  > `"Hallucination. The code uses string formatting ('%') on a string literal, not mathematical division by the parameter."`
- **Root Cause:** `backend/app/analyzers/ast_analyzer.py:878` checks `isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod))` without excluding string/bytes/f-string `%` formatting (`isinstance(node.left, (ast.Constant with str/bytes, ast.JoinedStr))`).

### RC-3: Repository Context Builder Drops Bottom Functions & Omits Imports (High)
- **Evidence:** `p14-D` (`Repo Intel + Gemini`) scored **lower** than full-file `p14-C` (`F1: 0.0727` vs `0.1044`) on `sanic` (`0` vs `2` TP) and `httpie` (`1` vs `2` TP) despite using a `36,000`-char budget (`max_context_chars` in `config.py`).
- **Root Cause:** In `backend/app/repository_intelligence/repository_context.py`:
  1. All target-file symbols receive identical score `1.0` and are added sequentially by file path & line order—so on large files (`tqdm/_tqdm.py` `50,830` chars, `sanic/request.py` `20,567` chars), later functions get silently dropped when budget is hit.
  2. File-level imports and module-level context headers are omitted from `CONTEXT` blocks.
  3. The default fallback query (`"authentication authorization validation billing payment database error"`) is hardcoded to the synthetic sample app and irrelevant to real-world repos.
  4. `RepositoryContextReport` lacks explicit target-function, included-import, caller/callee count, and completeness fields.

### RC-4: Verification Agent Wastes Calls Rejecting `AST-COMPLEXITY` Observations (Medium)
- **Evidence:** Out of `83` rejected output rows in Phase 14 `full26`, a large fraction were `AST-COMPLEXITY` metrics (`PySnooper #1–#2`, `cookiecutter #1, #3, #4`, `httpie #1`), where Gemini had to spend tokens rejecting maintainability metrics that static analysis already labels `code_quality_observation`.
- **Root Cause:** `_deterministic_challenge()` in `verification_agent.py` does not short-circuit `AST-COMPLEXITY` code-quality observations before invoking the LLM verifier, and `deterministic_verifier` vs `verification_agent` telemetry is not surfaced distinctly in verification summaries.

### RC-5: Line Localization & Unpatched-Issue FPs (Medium — Intrinsic Limitation)
- **Evidence:** `4–5` FPs per live config fell within `20` lines of the ground-truth hunk (same file), and `23–34` FPs per live config flagged real or speculative issues outside BugsInPy's single patched hunk.
- **Root Cause:** BugsInPy patches are narrow single-bug diffs; legitimate defects elsewhere in a `1,300`-line file count as FPs under patch-location matching. No allowlist or suppression rule should be added for this.

---

## 3. Targeted Phase 15 Changes Planned
1. **Gemini Structured Output (`llm_service.py` + `base_agent.py` + `experiment_runner.py`):** Add compatible `responseSchema` definitions (`REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_SCHEMA`, `VERIFICATION_RESPONSE_SCHEMA`), keep direct `json.loads()` first + anchored outer fence stripping, add **1 bounded retry** for recoverable malformed JSON, and record `retry_count` + `json_recovered` honestly.
2. **AST `%` String-Formatting Fix (`ast_analyzer.py`):** Exclude `str`/`bytes`/`JoinedStr` left operands on `ast.Mod` from division-by-zero checks (pure Python semantics fix, zero allowlists).
3. **Function-Scoped Context Builder (`repository_context.py` + `schemas/repository.py`):** Add optional `target_function` support, include required file imports per context file, preserve target function first before filling surrounding callers/callees/dependencies, remove hardcoded synthetic fallback query, avoid duplicate snippets, and add `target_function`, `included_imports`, `callers_callees_included`, `completeness_status`, and `truncation_warning` fields to `RepositoryContextReport`.
4. **Finding Quality & Verifier Telemetry (`verification_agent.py` + `finding_normalizer.py`):** Short-circuit `AST-COMPLEXITY` observations deterministically before LLM verification, require non-empty evidence or extract exact source snippet at cited lines, separate `deterministic_verifier` vs `verification_agent` counts, and keep verification wording-flexible.
5. **Phase 15 Live Evaluation (`run_phase15_live.py`):** Compare A (Phase 14 baseline), B (Structured Output only), C (Structured Output + Function-Scoped Context), D (Structured Output + Context + Improved Verification), and E (Full Optimized Pipeline) on the **same 26 BugsInPy bugs & checksums**, keeping `line_window ±2` and `function_level` strictly separate.
