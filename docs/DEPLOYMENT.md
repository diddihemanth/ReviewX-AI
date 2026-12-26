# Deployment Guide

## Current Deployment Topology
- **Frontend (Vercel):** https://reviewx-ai.vercel.app/ (`frontend/vercel.json`, `Root Directory: frontend`)
- **Backend (Render, Docker):** https://reviewx-ai-backend.onrender.com/ (`render.yaml`, `backend/Dockerfile`, `/api/health`, `/api/ready`)
- **Database:** Local SQLite by default (`backend/reviewx.db`); PostgreSQL-ready via `DATABASE_URL` (`postgres://` / `postgresql://` auto-normalized to `postgresql+psycopg://` by `backend/app/database/connection.py`).

## 1. Local Docker (PostgreSQL + Backend)
```bash
docker compose up --build -d
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/ready
docker compose down
```

## 2. Backend Deployment (Render)
1. Use `render.yaml` (`dockerfilePath: ./backend/Dockerfile`, `dockerContext: .`, `healthCheckPath: /api/health`).
2. Configure environment variables (see `.env.production.example`):
   - `APP_ENV=production`, `DEBUG=false`
   - `CORS_ORIGINS=https://reviewx-ai.vercel.app` (exact origin; wildcard `*` is rejected in production)
   - `ENABLE_PUBLIC_LIVE_LLM=false` (protects Gemini API quota; deterministic demo stays open)
   - `PUBLIC_API_KEY` (optional shared secret checked via `X-ReviewX-Key` header for authorized live calls)
   - `GEMINI_API_KEY` (optional; backend-only)
   - `DATABASE_URL` (attach managed PostgreSQL for durable persistence; ephemeral container disks reset SQLite on restart)
3. Verify `GET /api/health` and `GET /api/ready` return `200 OK`.

## 3. Frontend Deployment (Vercel)
1. Import repository in Vercel with **Root Directory** = `frontend`.
2. `frontend/vercel.json` handles SPA rewrites (`/(.*) -> /index.html`).
3. Set `VITE_API_BASE_URL=https://reviewx-ai-backend.onrender.com` (no trailing `/api`).
4. Optional: `VITE_GITHUB_REPO_URL=https://github.com/diddihemanth/ReviewX-AI`.

## 4. Common Issues
- **CORS blocked:** Verify `CORS_ORIGINS` matches the exact `https://` frontend origin.
- **SQLite data wiped on redeploy:** Attach managed PostgreSQL (`DATABASE_URL`).
- **Gemini HTTP 429 quota exceeded:** Free-tier daily/RPM quota reached; deterministic AST analysis continues working.
