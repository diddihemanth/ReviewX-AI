# Phase 18 — Public Demo Validation

**Local Demo Status:** **PASS** | **Hosted Public URL:** **NOT TESTED** (pending Render/Vercel deployment)

## Verified Behavior (Local Stack `http://127.0.0.1:5173`)
- **Showcase Page:** Loads cleanly with tagline, 6 capability cards, BugsInPy results table (strict `line_window ±2` vs `function_level` separate), Tech Stack, and Honest Limitations.
- **Deterministic Demo (No API Key Required):** Clicking **Run Deterministic Demo (No API Key)** executed `POST /api/reviews/sample?use_llm=false` → `rev-6cedaa409ebc` (`15` AST findings: `3` Critical, `6` High, `5` Medium, `1` Low; `39 ms`; Health `39.7`).
- **Honest Labeling:** Explicitly displays `Static AST Only` / `"AI review was disabled for this run; static analysis only."` — never presents deterministic output as live Gemini findings.
- **Ground-Truth Isolation:** `sample_project/ground_truth.json` is excluded from reviewer input.
- **Code Execution Safety:** Uploaded/sample Python code is parsed via `ast.parse()` only, never executed.
- **Live Gemini Sample:** Disabled cleanly when `GEMINI_API_KEY` is unconfigured or when `ENABLE_PUBLIC_LIVE_LLM=false` (protected by `X-ReviewX-Key` + rate limiting).
