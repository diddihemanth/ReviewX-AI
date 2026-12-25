# Phase 18 — Public Deployment & Release v1.0 Report

**Date:** 2026-12-25  
**Release Tag Status:** Draft prepared (`v1.0.0` — **NOT created or pushed**, awaiting user authorization)

---

## 1. Honest Status Matrix

| Deliverable / Gate | Status | Details |
| --- | --- | --- |
| Release Audit ([PHASE18_RELEASE_AUDIT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_RELEASE_AUDIT.md)) | **PASS** | `0` secrets, `20/20` README links valid, `1` gated SQLite line |
| Public Rate Limiting & Live-LLM Guard | **PASS** | `rate_limit.py`, `ENABLE_PUBLIC_LIVE_LLM=false` default in prod, `X-ReviewX-Key`, HTTP `403`/`429` verified |
| GitHub Release Preparation ([PHASE18_GITHUB_RELEASE_CHECKLIST.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_GITHUB_RELEASE_CHECKLIST.md)) | **PASS** *(prep)* / **BLOCKED** *(publish)* | Clean repo & `.gitignore` ready; requires user license choice & push approval |
| License File (`LICENSE`) | **BLOCKED** | User must choose (MIT / Apache 2.0 / All Rights Reserved) |
| Render Backend Deployment ([PHASE18_RENDER_DEPLOYMENT_REPORT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_RENDER_DEPLOYMENT_REPORT.md)) | **BLOCKED** | Config ready (`render.yaml`, `Dockerfile`, `.dockerignore`); requires user Render account |
| PostgreSQL Validation ([PHASE18_POSTGRESQL_VALIDATION.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_POSTGRESQL_VALIDATION.md)) | **PASS** *(static)* / **NOT TESTED** *(live)* | `normalize_database_url()` + `psycopg[binary]` ready; no local Postgres server in sandbox |
| Vercel Frontend Deployment ([PHASE18_VERCEL_DEPLOYMENT_REPORT.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_VERCEL_DEPLOYMENT_REPORT.md)) | **BLOCKED** | Config ready (`frontend/vercel.json`, `frontend/.env.example`); requires user Vercel account |
| Public Security Review ([PHASE18_PUBLIC_SECURITY_REVIEW.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_PUBLIC_SECURITY_REVIEW.md)) | **PASS** | Rate limit + quota guard + headers + secret redaction + zero code execution |
| Deterministic Demo Validation ([PHASE18_PUBLIC_DEMO_VALIDATION.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_PUBLIC_DEMO_VALIDATION.md)) | **PASS** *(local)* | `rev-6cedaa409ebc` (`15` AST findings, `39 ms`, labeled `Static AST Only`) |
| Live Gemini Fresh Probe ([PHASE18_LIVE_GEMINI_VALIDATION.md](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/docs/PHASE18_LIVE_GEMINI_VALIDATION.md)) | **BLOCKED** | Upstream `HTTP 429 quota_exceeded` (prior Phase 14–16 live runs intact in SQLite) |
| Local End-to-End Smoke Tests | **PASS** | `/api/health`, `/api/ready`, headers, 9/9 browser pages (`0` console errors, `0` HTTP >= 400) |
| Cloud End-to-End Smoke Tests | **NOT TESTED** | Pending Render/Vercel live URLs |
| Live Deployed Screenshots (`docs/screenshots/phase18/`) | **NOT TESTED** | Pending live hosted URLs (local QA screenshot saved under `docs/screenshots/phase17/settings_qa.png`) |
| Historical Benchmark Data Preserved | **PASS** | `27` datasets, `321` experiments, `628` runs, `577` scorecards intact in `backend/reviewx.db` |

---

## 2. Files Changed / Added in Phase 18
- `backend/app/core/rate_limit.py` *(new)* — Sliding-window per-IP rate limiter + `require_live_llm_access()` (`hmac.compare_digest` on `X-ReviewX-Key`).
- `backend/app/core/config.py` — Added `enable_public_live_llm`, `public_api_key`, `rate_limit_per_minute`, `llm_rate_limit_per_minute`.
- `backend/app/main.py` — Wired `rate_limit_middleware` (exempting `/api/health`, `/api/ready`, `/`).
- `backend/app/api/routes/review.py` — Applied `require_live_llm_access()` on `/code`, `/upload`, `/repository`, `/sample` when `use_llm=True` (keeping `use_llm=False` deterministic demo always open).
- `render.yaml` & `.env.production.example` — Defaulted `ENABLE_PUBLIC_LIVE_LLM=false`, `RATE_LIMIT_PER_MINUTE=60`, `LLM_RATE_LIMIT_PER_MINUTE=10`.
- `backend/tests/test_phase18_release.py` *(new)* — 3 tests for rate limiting, HTTP `403` anonymous live-LLM guard, valid `X-ReviewX-Key`, always-open deterministic demo, and HTTP `429`.
- Phase 18 docs: `PHASE18_RELEASE_AUDIT.md`, `PHASE18_GITHUB_RELEASE_CHECKLIST.md`, `PHASE18_PUBLIC_SECURITY_REVIEW.md`, `PHASE18_POSTGRESQL_VALIDATION.md`, `PHASE18_RENDER_DEPLOYMENT_REPORT.md`, `PHASE18_VERCEL_DEPLOYMENT_REPORT.md`, `PHASE18_PUBLIC_DEMO_VALIDATION.md`, `PHASE18_LIVE_GEMINI_VALIDATION.md`, `PHASE18_DEPLOYMENT_SMOKE_TEST_REPORT.md`, `PHASE18_RELEASE_NOTES.md`, `PHASE18_PORTFOLIO_RELEASE_GUIDE.md`, `PHASE18_PUBLIC_DEPLOYMENT_RELEASE_REPORT.md`.

---

## 3. Exact Manual Steps Needed to Complete Public Release v1.0
1. **Choose a license** (e.g., MIT or Apache 2.0) and confirm creating `LICENSE`.
2. **Authorize Git initialization & push** to GitHub (`git init -b main`, commit, push to `ReviewX-AI`, tag `v1.0.0`).
3. **Deploy backend + PostgreSQL on Render** via `render.yaml`; set `CORS_ORIGINS` and optional `GEMINI_API_KEY` + `PUBLIC_API_KEY`.
4. **Deploy frontend on Vercel** (`frontend/` root dir, `VITE_API_BASE_URL=<Render URL>`); update Render `CORS_ORIGINS` to exact Vercel URL.
5. **Run cloud smoke tests & capture live screenshots** into `docs/screenshots/phase18/`.
