# Phase 17 — Deployment Guide

> **Status:** Deployment configs are prepared and verified structurally; **no public hosted instance is deployed yet** (requires your Render/Vercel/PostgreSQL accounts and `GEMINI_API_KEY`).

---

## 1. Local Development (SQLite)
```bash
# Backend
cp .env.example .env
python -m pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000

# Frontend (use npm.cmd on Windows PowerShell if needed)
cd frontend && npm install && npm run dev
```
- Liveness: `GET http://127.0.0.1:8000/api/health`
- DB Readiness: `GET http://127.0.0.1:8000/api/ready`
- OpenAPI docs: `http://127.0.0.1:8000/docs`
- Frontend: `http://127.0.0.1:5173`

## 2. Local Docker Execution (PostgreSQL + Backend)
```bash
# Optional: set GEMINI_API_KEY in your shell or .env (leave empty for deterministic demo mode)
docker compose up --build -d
docker compose ps
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/ready
```
To stop and clean up (add `-v` only if you want to erase the local Postgres volume):
```bash
docker compose down
```
*(Note: Docker Engine is not installed/run inside this sandbox, so live container startup was not executed here.)*

## 3. Backend + PostgreSQL Deployment (Render)
1. Push repository to GitHub (confirm `.env` and `backend/reviewx.db` are **not** tracked).
2. In Render, create a Blueprint from [render.yaml](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/render.yaml):
   - Provisions managed PostgreSQL (`reviewx-db`) and Docker web service (`reviewx-ai-backend`).
   - `normalize_database_url()` automatically rewrites `postgres://` / `postgresql://` to `postgresql+psycopg://`.
   - `healthCheckPath: /api/health` verifies container health.
3. Set secrets in Render dashboard:
   - `CORS_ORIGINS` → exact Vercel origin (e.g., `https://reviewx-ai.vercel.app`, **never** `*` in production; startup validation rejects wildcard `*` when `APP_ENV=production`).
   - `GEMINI_API_KEY` → your Google AI Studio key (optional; deterministic mode works without it).
4. Verify `GET https://<backend>/api/ready` returns `{"status":"ready","database":"connected"}`.

## 4. Frontend Deployment (Vercel)
1. Import repo into Vercel with **Root Directory** = `frontend`.
2. [frontend/vercel.json](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/frontend/vercel.json) already configures SPA rewrites (`/(.*) -> /index.html`).
3. Set environment variables:
   - `VITE_API_BASE_URL` → your deployed Render backend URL (no trailing slash).
   - `VITE_GITHUB_REPO_URL` → optional link shown on the Showcase page.
4. Deploy and smoke-test: open **Showcase → Run Deterministic Demo**, check **Settings**, check **History**.

## 5. Common Deployment Failures
- **CORS blocked:** Ensure `CORS_ORIGINS` matches the exact `https://` frontend origin with no trailing slash.
- **`Wildcard CORS_ORIGINS='*' is not permitted`:** Expected safeguard when `APP_ENV=production`; list explicit origins.
- **`SQLAlchemy NoSuchModuleError`:** Ensure `psycopg[binary]>=3.2.0` is installed from `backend/requirements.txt`.
- **SQLite data wiped on redeploy:** Always attach managed PostgreSQL in hosted container environments.
- **Gemini HTTP 429 `quota_exceeded`:** Free-tier daily/RPM quota reached; deterministic demo & AST analysis continue operating cleanly.
