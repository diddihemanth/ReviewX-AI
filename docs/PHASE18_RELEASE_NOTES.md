# ReviewX AI — Release Notes (`v1.0.0` Draft)

> **Draft Status:** Do not tag or publish until user approves `git init`, license choice, and GitHub push. Insert verified live URLs only after Render & Vercel deployment completes.

## Highlights
- **Full-Stack Platform:** React 18 + TypeScript + Vite + Tailwind CSS frontend and FastAPI + Pydantic v2 + SQLAlchemy 2.x backend (SQLite dev / PostgreSQL `psycopg3` prod).
- **LEGB Scope-Aware Python AST:** Separates confirmed defects, potential risks, and code-quality observations; eliminates `AST-UNDEFINED-NAME` false positives (`95 → 0` on BugsInPy) and fixes `%` string-formatting modulo checks.
- **Google Gemini (`gemini-3.5-flash-lite`) Integration:** Structured `responseSchema` definitions (`REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_RESPONSE_SCHEMA`, reason-first `VERIFICATION_RESPONSE_SCHEMA`), bounded retries, honest token reporting, zero mock fallback.
- **Repository Intelligence:** Symbol extraction, import resolution, dependency & call graphs, semantic retrieval, and target-function-scoped context with completeness warnings.
- **Multi-Agent Verification:** Logic, Security, Performance, Test Generation, and reason-first Verification Agent supporting `hard_reject`, `soft_downgrade`, and `calibrated` modes.
- **Real-World BugsInPy Benchmarks (26 authentic bugs):**
  - Static AST (`p14-A`): strict `F1 = 0.0247` (`P = 0.0345`, `R = 0.0192`)
  - Multi-Agent + Hard Reject (`p16-A-hard`): strict **`F1 = 0.1573`** (`P = 0.1892`, `R = 0.1346`, `0` malformed JSON)
  - Multi-Agent + Calibrated (`p16-C-cal`): strict **`R = 0.1538`** (`0` valid GT rejections) & **`function_level F1 = 0.2720`** (`TP = 17`, `P = 0.2500`, `R = 0.2982`)
- **Production & Security Hardening:** Per-IP sliding-window rate limiter, `ENABLE_PUBLIC_LIVE_LLM=false` + `X-ReviewX-Key` guard, HTTP security headers, `/api/ready` DB probe, `normalize_database_url()`, `.dockerignore`, `docker-compose.yml`, Render/Vercel configs, and GitHub Actions CI.
- **One-Click Portfolio Showcase:** Deterministic sample demo runs without any API key and clearly distinguishes static findings from live Gemini output.

## Known Limitations
- Deep AST & repository intelligence support Python only.
- No multi-tenant user accounts / RBAC.
- Live PostgreSQL execution not yet verified locally.
- Public deployment URLs pending user Render/Vercel setup.
- Gemini free-tier daily quota limits repeated multi-agent benchmark runs (`p16_r2` partial `6/26`, `p16_r3` pending).
