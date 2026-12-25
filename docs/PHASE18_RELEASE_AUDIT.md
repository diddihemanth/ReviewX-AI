# Phase 18 — Release Audit

**Date:** 2026-12-25  
**Project Root:** `C:\Users\diddi\OneDrive\Desktop\ReviewX-AI`

---

## 1. Pre-Release Audit Findings

| Area | Status | Evidence |
| --- | --- | --- |
| Hardcoded secrets scan (all non-test project files) | **PASS** | `0` matches (`AIza...`, `sk-...`, `ghp_...`, `AKIA...`, private keys) |
| `.gitignore` & `.dockerignore` hygiene | **PASS** | Excludes `.env`, `backend/.env`, `*.env`, `*.db`, `frontend/dist/`, `node_modules/`, caches |
| Local SQLite database excluded | **PASS** | `backend/reviewx.db` (`61.28 MB`) ignored by Git & Docker |
| README local links | **PASS** | `20 / 20` local links resolve with `0` broken |
| Frontend production API URL | **PASS** | `client.ts` uses `import.meta.env.VITE_API_BASE_URL ?? ""` (zero hardcoded `localhost`) |
| SQLite-specific syntax in `backend/app/` | **PASS** | Only 1 line (`PRAGMA foreign_keys=ON`), strictly gated behind `if is_sqlite:` |
| Rate limiting & public live-LLM guard | **PASS** *(added P18)* | `rate_limit.py`, `ENABLE_PUBLIC_LIVE_LLM=false` in `render.yaml` & `.env.production.example` |
| Git repository initialized & pushed | **BLOCKED** | `.git/` directory does not exist yet; requires user approval to initialize/push |
| License file (`LICENSE`) | **BLOCKED** | No `LICENSE` present; user must choose (e.g., MIT vs Apache 2.0) |
| Live Render / PostgreSQL / Vercel deploy | **BLOCKED** | No external cloud accounts/CLI tokens in sandbox |
| Live Gemini API quota | **BLOCKED** | Upstream `HTTP 429 quota_exceeded` on current free-tier key |

---

## 2. Exact Release Plan
1. Apply public-deployment rate limiting & live-LLM quota protection (`ENABLE_PUBLIC_LIVE_LLM=false` + `X-ReviewX-Key`). *(Done in Phase 18.)*
2. User chooses a `LICENSE`, approves `git init` + push to `https://github.com/<user>/ReviewX-AI`.
3. User connects repo to Render Blueprint (`render.yaml`) → provisions PostgreSQL + FastAPI backend → confirms `/api/health` and `/api/ready`.
4. User connects `frontend/` to Vercel (`frontend/vercel.json`) → sets `VITE_API_BASE_URL` → updates Render `CORS_ORIGINS`.
5. Run smoke tests on the live hosted URLs and tag `v1.0.0`.
