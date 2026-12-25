# Deployment Guide

> **Status:** Deployment configurations are prepared and tested structurally; **no public hosted instance is deployed yet** (requires your cloud account, domain, and API secrets).

## Recommended Stack
- **Frontend:** Vercel (`frontend/vercel.json` SPA rewrites included)
- **Backend:** Render (`render.yaml` Blueprint + non-root `backend/Dockerfile` with `/api/health` check)
- **Database:** Managed PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`)
- **Local Dev:** SQLite (`backend/reviewx.db`)

## Steps to Deploy
1. **Database:** Provision a PostgreSQL instance and capture its connection URI.
2. **Backend (Render / Fly / Railway):**
   - Point to `backend/Dockerfile` (build context = repo root).
   - Set env vars from `.env.production.example`: `APP_ENV=production`, `DEBUG=false`, `DATABASE_URL`, `CORS_ORIGINS`, and optional `GEMINI_API_KEY`.
   - Confirm `GET /api/health` returns `200 OK`.
3. **Frontend (Vercel):**
   - Set root directory to `frontend`.
   - Set `VITE_API_BASE_URL` to your deployed backend URL (e.g., `https://reviewx-api.onrender.com`).
   - Deploy (`npm run build` outputs `dist/`).
4. **Post-Deploy Verification:**
   - Verify `CORS_ORIGINS` on backend matches the exact frontend domain.
   - Confirm `/api/settings/status` never exposes secret values.
   - Run a single sample review from the deployed Dashboard.

*(Note: Ephemeral container filesystems reset local SQLite files on restart; always use managed PostgreSQL in hosted production.)*
