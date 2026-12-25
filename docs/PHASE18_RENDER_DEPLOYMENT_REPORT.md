# Phase 18 — Render Backend Deployment Report

**Status:** **BLOCKED** (Requires user GitHub push and Render account; no hosted backend deployed from this sandbox.)

## Configuration Ready
- Blueprint: [render.yaml](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/render.yaml)
- Dockerfile: [backend/Dockerfile](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/backend/Dockerfile) (non-root `appuser`, `HEALTHCHECK` on `/api/health`)
- `.dockerignore`: excludes `.env`, `*.db`, `node_modules/`, caches
- Safe defaults in `render.yaml`:
  - `APP_ENV=production`
  - `DEBUG=false`
  - `DATABASE_URL` linked from managed PostgreSQL (`reviewx-db`)
  - `ENABLE_PUBLIC_LIVE_LLM=false` (protects Gemini quota from anonymous visitors)
  - `RATE_LIMIT_PER_MINUTE=60`, `LLM_RATE_LIMIT_PER_MINUTE=10`
  - `CORS_ORIGINS` (`sync: false` — set exact Vercel URL)
  - `GEMINI_API_KEY` & `PUBLIC_API_KEY` (`sync: false` — set in Render dashboard)

## Post-Deploy Verification Steps (Run Once Deployed)
1. `GET https://<your-backend>.onrender.com/api/health` → expect `200 OK`
2. `GET https://<your-backend>.onrender.com/api/ready` → expect `200 OK`, `"database": "connected"`
3. Confirm HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`).
4. Confirm anonymous `POST /api/reviews/code` with `use_llm: true` returns `403` when `ENABLE_PUBLIC_LIVE_LLM=false`.
5. Confirm `POST /api/reviews/sample?use_llm=false` returns `201 Created` (`llm_used: false`).
