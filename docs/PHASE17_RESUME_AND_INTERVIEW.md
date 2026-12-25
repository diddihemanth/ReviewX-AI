# ReviewX AI — Resume Entry & Interview Preparation

## Resume Project Entry

**ReviewX AI — Intelligent Code Review, Bug Detection & Benchmarking Platform**  
*React, TypeScript, Vite, Tailwind CSS, FastAPI, Pydantic v2, SQLAlchemy, SQLite/PostgreSQL, Google Gemini API, Python AST, Docker, GitHub Actions*

- Built a full-stack Python code review platform combining LEGB scope-aware AST static analysis, Gemini (`gemini-3.5-flash-lite`) structured JSON review, repository dependency/call graphs, and multi-agent verification (Logic, Security, Performance, Test Generation, and Verification agents).
- Hardened LLM reliability using Gemini `responseSchema` definitions, bounded transient/JSON retries, and secret-redaction/prompt-injection boundaries—eliminating malformed JSON failures (`4 → 0`) across 130 live benchmark runs with zero mock fallback.
- Discovered and fixed an autoregressive verdict-before-reasoning contradiction in the Verification Agent (reordering `"reason"` before `"decision"`) and added `hard_reject`, `soft_downgrade`, and `calibrated` policies, lifting real-world BugsInPy strict F1 from `0.0247` (static AST) to `0.1573` (`+537%`, `P=0.1892`) and function-level F1 to `0.2720` (`TP=17`, `0` false GT rejections).
- Engineered a reproducible benchmarking engine with strict ground-truth isolation, 1-to-1 matching (`line_window` / `function_level`), resume-safe experiment tracking, `106` passing automated backend tests, Docker/Postgres readiness, and CI build gates.

---

## 20 Technical Interview Questions & Answers

1. **What problem does ReviewX AI solve?**  
   Static analyzers have low semantic recall on real bugs and noisy heuristics; raw LLMs hallucinate paths or emit inconsistent findings. ReviewX AI combines deterministic AST grounding, repository context, structured Gemini reasoning, adversarial verification, and honest real-world benchmarking.
2. **Walk me through the architecture end-to-end.**  
   React/TS frontend calls FastAPI REST routes → ingestion validates `.py`/`.zip` strictly in memory → LEGB AST analyzer + repo intelligence build symbols, call/dependency graphs, and function-scoped context → Gemini `responseSchema` agents produce candidates → reason-first Verification Agent challenges every candidate → consolidator deduplicates & persists to SQLAlchemy (SQLite/PostgreSQL).
3. **Why Google Gemini (`gemini-3.5-flash-lite`) as the sole provider?**  
   Fast structured JSON output (`responseSchema`), generous context window, native token usage reporting (`usageMetadata`), and simpler production maintenance after removing unused multi-provider code in Phase 13.
4. **Why combine static analysis and AI instead of using only an LLM?**  
   Static AST is instantaneous (`~43 ms`), free, and deterministic on clear defects (e.g., undefined variables, literal div-by-zero), while Gemini detects semantic/logic flaws (e.g., case-sensitive HTTP header lookup, wrong positional args in `tqdm`).
5. **How did you eliminate malformed Gemini JSON failures?**  
   Two root causes: (1) unanchored regex fence stripping matched ```` ```python ```` inside `suggested_fix` strings (fixed by parsing JSON directly first + anchored outer fences); (2) missing `responseSchema` caused unescaped regex/quote syntax errors on `tqdm` (fixed with strict OpenAPI-subset `responseSchema` + 1 bounded retry). Dropped malformed failures from `4 → 0`.
6. **What was the `tqdm #1` verification bug you found?**  
   In Phase 15, Gemini emitted `"decision": "Rejected"` *before* reasoning in `"reason"` that *"Thus LOG-001 is actually Verified."* Putting `"reason"` before `"decision"` in `VERIFICATION_RESPONSE_SCHEMA` eliminated that premature commitment (`3/3` modes verified `tqdm #1` line 41 afterward).
7. **Compare `hard_reject`, `soft_downgrade`, and `calibrated` verification.**  
   `hard_reject` gave the best strict Precision (`0.1892`) and strict F1 (`0.1573`, best for low-noise CI). `soft_downgrade` preserves uncertain non-hallucinated risks as `Needs Human Review` (`rej_gt=0`). `calibrated` rejects hallucinations, complexity, style, and concrete disproof while routing unproven risks and self-contradictions to `Needs Human Review` (all-time high strict Recall `0.1538` and function-level F1 `0.2720`).
8. **How do you prevent benchmark ground-truth leakage?**  
   Reviewers only receive buggy source files from `load_reviewer_files()`. Ground-truth defects, patches, and fixed revisions are loaded exclusively offline by `load_evaluator_defects()` *after* the review run finishes.
9. **Why keep `line_window ±2` and `function_level` metrics strictly separate?**  
   Exact/window line matching penalizes valid findings shifted a few lines from a patch hunk, while function-level matching credits finding the buggy function. Mixing them hides localization error; reporting both gives an honest picture.
10. **Why are TN, specificity, and FPR omitted?**  
    BugsInPy provides patched bug locations, not a labeled population of bug-free negative examples. Computing TN/FPR without real negatives would fabricate metrics.
11. **Why is raw LLM confidence poorly calibrated?**  
    On `p14-E` and `p15-E v2`, active TPs and FPs both averaged ~`0.84–0.90` confidence. Verification evidence and grounding checks outperform arbitrary confidence cutoffs.
12. **How did you cut AST false positives on BugsInPy?**  
    Phase 8 implemented LEGB scope tracking (eliminating `95 → 0` `AST-UNDEFINED-NAME` FPs without allowlists) and reclassified `AST-COMPLEXITY` as `code_quality_observation`. Phase 15 excluded Python `%` string/bytes formatting from `ast.Mod` division-by-zero checks (`28 → 24` FPs).
13. **How does the Repository Context Builder handle huge files?**  
    Scores `target_function` highest (`1.50`) so it is never silently dropped, attaches compact per-file import headers, includes resolved callers/callees, deduplicates snippets, and surfaces `completeness_status` (`complete` / `partial`) and `truncation_warning`.
14. **How do you secure uploaded ZIP archives?**  
    Never executes uploaded code; blocks path traversal (`..`, absolute paths, drive letters, null bytes), skips symlinks, rejects binaries/non-UTF-8, and enforces file count, uncompressed size, and char limits.
15. **How do you defend against prompt injection and secret leakage?**  
    Regex secret redaction runs before LLM egress (`AIza...`, `sk-...`, `AKIA...`, `ghp_...`, private keys, generic `password=` assignments). Source code is framed strictly as untrusted data inside delimiter blocks.
16. **How do you handle LLM failures during live reviews or benchmarks?**  
    Transient HTTP 429/5xx/timeouts retry with bounded backoff; non-retryable or exhausted calls fail honestly and return partial static findings with explicit warnings. Mock fallback is strictly forbidden in live runs.
17. **Why did you add `normalize_database_url()` for PostgreSQL?**  
    Managed hosts like Render supply `postgres://...`, whereas SQLAlchemy 2.x + psycopg3 requires `postgresql+psycopg://...`. Normalizing prevents deploy-time startup failures while keeping SQLite effortless locally.
18. **How does experiment resumption work?**  
    Each `(config_id, run_number)` commits to SQLite immediately. Passing `skip_completed=True` (`--resume`) preserves completed runs and retries only missing/failed runs—surviving server restarts, DNS outages, and quota walls without wasting tokens.
19. **What are the project's honest limitations?**  
    Python-only deep AST analysis; no multi-tenant auth/RBAC; no built-in HTTP rate limiter; single-workspace tool; PostgreSQL config prepared but not live-tested locally; Gemini free-tier daily quota limits repeated benchmark runs; no public hosted deployment yet.
20. **What would you build next?**  
    (1) Finish repeats `r2`/`r3` after quota reset; (2) add a labeled negative-control dataset to measure FPR/specificity; (3) deploy publicly on Render + Vercel + Postgres with edge rate limiting and authentication; (4) add Tree-sitter support for TypeScript/JavaScript.
