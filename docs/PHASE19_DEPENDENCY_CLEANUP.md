# Phase 19 — Dependency Cleanup Report

**Date:** 2026-12-25  
**Dependencies Removed:** `0` (all retained packages are actively imported or required at runtime/build/test time — zero speculative removals!).

## Backend (`backend/requirements.txt` — 11 packages)
| Package | Role | Decision |
| --- | --- | --- |
| `fastapi>=0.115.0` | REST API framework | **KEEP** |
| `uvicorn[standard]>=0.32.0` | Production ASGI server (`Dockerfile` / CLI) | **KEEP** |
| `pydantic>=2.9.0` | Schema validation | **KEEP** |
| `pydantic-settings>=2.5.0` | Typed `.env` configuration | **KEEP** |
| `sqlalchemy>=2.0.35` | ORM (SQLite & PostgreSQL) | **KEEP** |
| `psycopg[binary]>=3.2.0` | PostgreSQL production driver | **KEEP** |
| `python-multipart>=0.0.12` | FastAPI `UploadFile` / `Form` runtime parser | **KEEP** |
| `python-dotenv>=1.0.1` | CWD-independent `.env` loader | **KEEP** |
| `httpx>=0.27.2` | Gemini REST client & FastAPI TestClient | **KEEP** |
| `pytest>=8.3.0` | Automated test suite | **KEEP** |
| `pytest-asyncio>=0.24.0` | Async pytest support | **KEEP** |

*(Optional future improvement: split `pytest` / `pytest-asyncio` into `requirements-dev.txt` when optimizing container image size.)*

## Frontend (`frontend/package.json` — 4 deps, 8 devDeps)
- **Runtime `dependencies` (4/4 actively imported):** `lucide-react`, `react`, `react-dom`, `reactflow`.
- **Build/type `devDependencies` (8/8 required):** `@types/react`, `@types/react-dom`, `@vitejs/plugin-react`, `autoprefixer`, `postcss`, `tailwindcss`, `typescript`, `vite`.
- **Overrides:** `"rollup": "npm:@rollup/wasm-node@4.71.1"` — **KEEP** (prevents Windows Application Control native DLL blocks).

## Risks
- Upstream `StarletteDeprecationWarning` regarding `httpx` with `starlette.testclient` remains non-blocking in pytest.
