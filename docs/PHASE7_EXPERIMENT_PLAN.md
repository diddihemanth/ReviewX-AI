# Phase 7 — Pre-Experiment Audit & Experiment Plan

**Date:** `2026-12-22`  
**Phase Objective:** First genuine empirical evaluation of ReviewX AI on authentic Python bug-fix snapshots (`soarsmu/BugsInPy`) comparing Configurations A–F under strict ground-truth isolation.

---

## 1. Pre-Experiment Audit & Blockers Fixed

Audited all Phase 1–6 components before execution:
- Dataset acquisition & BugsInPy importer (`dataset_acquisition.py`, `dataset_manager.py`) — **ready**
- Unified diff ground-truth extraction adapter (`bugfix_gt_adapter.py`) — **ready**
- Evaluator leakage guard (`assert_no_evaluator_leakage`) — **ready**
- Ground-truth matcher (`line_window`, `exact_line`, `file_and_category`, `source_region_overlap`, `function_level`) — **ready**
- Multi-agent orchestrator, prompt registry, statistical analysis, error analysis, agent contribution analysis, prompt ablation, reproducibility manifest, paper generator, research package ZIP — **ready**

### Blockers Discovered & Fixed (Minimal, Backward-Compatible)
1. **Live provider override & silent fallback in Config D (`Repo Intel + Single LLM`):**
   - *Before:* `experiment_runner.py` passed `provider_override=None` to `run_repository_aware_review()` in live mode (ignoring `spec.provider`/`spec.model`), and `run_repository_aware_review()` swallowed provider errors and returned static-only findings with a warning.
   - *Fix:* `experiment_runner.py` now builds `build_provider_for_agent(settings, provider_name=spec.provider, model_name=spec.model)` for live Case 2 runs and passes `raise_on_llm_error=(nature == "live")` to `run_repository_aware_review()` (`backend/app/repository_intelligence/intelligence_service.py`), which now uses `generate_json_with_metadata()`.
2. **Dropped token usage & AI-only latency in Configs B & C (`Single LLM Only`, `Static + Single LLM`):**
   - *Before:* Case 3 passed `agent_records=[]` to `build_cost_latency_summary()`, discarding `ProviderCallResult` token metadata and `ai_only_duration_ms`.
   - *Fix:* Case 3 now records an `AgentExecutionRecord(agent_name="single_llm_reviewer", ...)` capturing `duration_ms`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `usage_is_actual`, and `estimated_tokens`.

---

## 2. Research Questions & Falsifiable Hypotheses

| ID | Research Question | Hypothesis |
| --- | --- | --- |
| **RQ1** | Does a single LLM reviewer outperform deterministic static analysis on authentic BugsInPy defects? | Single LLM achieves higher recall on semantic/logic bugs than AST alone, potentially with more FPs. |
| **RQ2** | Does repository intelligence improve defect detection over single-file review? | Repo context improves cross-file recall on multi-file fixes. |
| **RQ3** | Does multi-agent review improve P/R/F1 over single LLM review? | Specialized Logic/Security/Performance agents capture defects missed by a single generic pass. |
| **RQ4** | Does verification reduce FPs without severely harming recall? | Verification lowers FP count while tracking accidental valid-defect rejections (`valid_defects_rejected`). |
| **RQ5** | Which defect categories benefit most? | Category-specific recall differs across deterministic AST vs. specialized LLM agents. |
| **RQ6** | What is the accuracy–latency–cost tradeoff? | Multi-agent + verification increases latency and tokens relative to A/B/C/D. |
| **RQ7** | How stable are live LLM runs across repeats? | Measured via repeated-run std dev, bootstrap 95% CI, and Jaccard detection consistency. |

*(Every hypothesis may be rejected by measured data; negative and null results are reported honestly.)*

---

## 3. Dataset Selection & Evaluation Population

- **Source:** Official `soarsmu/BugsInPy` metadata repository + upstream GitHub raw files at exact `buggy_commit_id` / `fixed_commit_id` hashes.
- **Selected Subset:** 5 compact Python open-source repositories (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, `tqdm`), totaling **26 authentic bug directories** (19 with clean removed-line anchors; 7 flagged ambiguous-only because of pure-addition or sprawling 6–11 hunk patches; 4 multi-file/cross-file fixes).
- **Safety:** Zero imported code, `setup.sh`, or `run_test.sh` scripts are ever executed.
- **Isolation:** Buggy and fixed snapshots reside in separate directories; fixed code, patches, commit hashes, and GT labels are never passed to reviewer prompts.

---

## 4. Controlled Configurations (Phase 6 Empirical Presets A–F)

| Preset | Label | Static AST | Repo Context | Multi-Agent | Verification | Execution Nature |
| --- | --- | :---: | :---: | :---: | :---: | --- |
| **A** | Static Analysis Only | Yes | No | No | No | `deterministic` (executable without API key) |
| **B** | Single LLM Only | No | No | No | No | `live` (blocked until key configured) |
| **C** | Static + Single LLM | Yes | No | No | No | `live` (blocked until key configured) |
| **D** | Repo Intel + Single LLM | Yes | Yes | No | No | `live` (blocked until key configured) |
| **E** | Repo Intel + Multi-Agent | Yes | Yes | Yes | No | `live` (blocked until key configured) |
| **F** | Repo Intel + Multi-Agent + Verification | Yes | Yes | Yes | Yes | `live` (blocked until key configured) |

---

## 5. Matching Rules, Model & Prompt Versions

- **Primary Matcher:** `line_window` (`±2` lines, `matcher-v1.0`, strict 1-to-1 crediting; `exclude_from_strict=True` hunks excluded automatically).
- **Secondary Matcher:** `function_level` (matches enclosing AST-resolved `modified_function` or generous function-scope window when justified by patch metadata).
- **Planned Live Model:** `gemini / gemini-2.5-flash` (`temperature=0.1`, `timeout=60s`, `max_retries=2`, `use_mock_when_unconfigured=False`).
- **Prompt Bundle Checksum (SHA-256):** `c34f75c3a9c6ffa81e3df968739f861381733387257c4378c32cdf05d8579853`
  - `logic_review.txt` (`logic-v1.0`): `b951043dccc885472122fb5edd72b4150fbcd49f10511d294cfc126955636c01`
  - `performance_review.txt` (`performance-v1.0`): `e42e2373a5a421a5d1d7983fe438d75ed5afda2ed094ffbaecfc2d6a0ea9fe2e`
  - `security_review.txt` (`security-v1.0`): `30a3ab73861acfe3c7f72155dd656706d013df70aa2c95680858260dc9f993d4`
  - `test_generation.txt` (`test-gen-v1.0`): `efadc3dda7597f695b9656b1396b013a6c30f3577c650c476d96f96cc8f774f4`
  - `verification.txt` (`verification-v1.0`): `7305310e78fe6aaf59d918153cdacd14896dac7372b3f2897f2b6d476f8f6483`

---

## 6. Repeated-Run Policy, Metrics & Cost Estimate

- **Deterministic (Config A):** `1` run per bug (deterministic output; repeats carry zero variance).
- **Live Pilot (when key available):** `5` authentic bugs × Configs A–F × `1` run.
- **Live Main Study (when key available):** All validated clean-anchor bugs × Configs A–F × `3` repeated runs for B–F.
- **Metrics:** TP, FP, FN, Precision, Recall, F1, Cross-file Recall, Category Recall, Duplicate/Hallucination/Invalid-line/Unsupported/Verification-rejection rates, Latency, Tokens (`provider_reported` vs `estimated`), Cost (`actual` vs `estimated`). TN/Specificity/FPR omitted because no valid negative-example population exists.
- **Expected Cost Estimate:** Cannot be computed authoritatively before measuring real input/output tokens against live provider billing; rough ballpark for `gemini-2.5-flash` (~$0.15/M input, ~$0.60/M output reference table in `cost_estimator.py`) over 20 small files × 5 LLM configs × 3 repeats is typically well under $1–$3 USD, depending on file sizes and output verbosity.

---

## 7. Key Threats to Validity
1. Small sample size (≤ 26 bugs across 5 repositories → exploratory, wide CIs).
2. Repository clustering (multiple bugs per repo are not strictly i.i.d.).
3. Pretraining contamination risk (public BugsInPy commits predate modern LLMs).
4. Bug-fix diff != complete root-cause location (especially pure-addition or multi-hunk fixes).
5. Single-file context when only modified files are fetched (note: full-repo checkout is needed for deeper cross-file call-graph studies on Configs D/E/F).
6. Hosted LLM nondeterminism and silent model-alias updates.
7. Reference pricing table approximates cost unless billing APIs report exact charges.
