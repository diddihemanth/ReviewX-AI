# Local Setup Guide

## Prerequisites
- **Python** 3.11+ (tested on Python 3.14.7)
- **Node.js** 18+ (tested on Node 24.x)
- **Optional:** Semgrep CLI for extended static rules
- **Optional:** Google Gemini API key (`GEMINI_API_KEY`) for live AI reviews (default model: `gemini-3.5-flash-lite`)

## 1. Clone & Configure Environment
```bash
git clone <your-repo-url>
cd ReviewX-AI
cp .env.example .env
```
Leave API keys blank to run deterministic AST analysis, repository intelligence, and CI tests. To enable live AI reviews, set `GEMINI_API_KEY` in `.env` (default `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.5-flash-lite`).

## 2. Backend
```bash
python -m pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```
- API root: `http://127.0.0.1:8000`
- Health check: `http://127.0.0.1:8000/api/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

## 3. Frontend
```bash
# On Windows PowerShell, use npm.cmd if execution policy blocks npm.ps1
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173`.

## 4. Verify Installation
```bash
# Backend deterministic regression suite (no API key required)
python -m pytest backend/tests -v --tb=short

# Frontend TypeScript check + production Vite build
npm run build --prefix frontend
```

## Troubleshooting
- **Windows Rollup native DLL blocked:** `frontend/package.json` pins `"overrides": { "rollup": "npm:@rollup/wasm-node@4.71.1" }` to avoid Windows Application Control issues.
- **CORS errors:** Confirm `CORS_ORIGINS` in `.env` includes the exact frontend origin (default: `http://localhost:5173,http://127.0.0.1:5173`).
