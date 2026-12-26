# ReviewX AI

Python code review, repository analysis, multi-agent finding verification, and reproducible BugsInPy benchmarking.

- **Live Frontend:** https://reviewx-ai.vercel.app/
- **Live Backend API:** https://reviewx-ai-backend.onrender.com/
- **Interactive API Docs (Swagger):** https://reviewx-ai-backend.onrender.com/docs
- **Source Repository:** https://github.com/diddihemanth/ReviewX-AI

> **Portfolio project notice:** ReviewX AI is an engineering portfolio and benchmarking project—**not** a guaranteed production-grade security scanner. AI and static findings may contain false positives or miss real defects. Always review and test suggested fixes before applying them.

> **Live deployment status (2026-12-26):** Vercel frontend, Render `/api/health`, Render `/api/ready`, CORS preflight for `https://reviewx-ai.vercel.app`, and anonymous live-LLM quota protection (`POST /api/reviews/sample?use_llm=true` → `403 Forbidden`) are all verified live with `environment: "production"`. Remaining infrastructure step: Render currently reports `database: "sqlite"` (ephemeral disk); attach managed PostgreSQL (`DATABASE_URL`) for durable persistence.

---

## Why I Built This

> *Draft for author review — edit freely to reflect your own voice.*

I built ReviewX AI to explore how Generative AI can improve software development workflows, particularly code review and bug detection. I wanted to go beyond a basic AI wrapper and build a complete system combining static analysis, repository intelligence, AI-assisted review, finding verification, and benchmark evaluation. The project gave me practical experience in full-stack development, LLM integration, evaluation workflows, and deployment.

---

## Overview

ReviewX AI combines two distinct analysis pipelines:

1. **Deterministic Analysis (`use_llm=false`, no API key required):** LEGB scope-aware Python AST analyzer that classifies findings into confirmed defects, potential risks, and code-quality observations. Optional Semgrep integration is used if installed locally.
2. **Live Gemini Analysis (`use_llm=true`, requires `GEMINI_API_KEY`):** Google Gemini (`gemini-3.5-flash-lite`) using native `responseSchema` structured JSON output, bounded retries, secret redaction before egress, and optional repository-scoped cross-file context.

On top of those pipelines, the platform provides:
- **Repository Intelligence:** AST symbol extraction, import resolution, dependency & call graphs (React Flow), semantic retrieval, and target-function-scoped cross-file context.
- **Finding Verification & Classification:** Logic, Security, Performance, Test Generation, and a reason-first Verification Agent (`hard_reject`, `soft_downgrade`, `calibrated`) whose JSON schema places `reason` before `decision`. Findings are separated into verified defects, `Needs human review` items, code-quality observations, and rejected candidates with full audit telemetry.
- **Offline Benchmarking:** Strict ground-truth isolation (`load_reviewer_files()` vs. evaluator-only `load_evaluator_defects()`), 1-to-1 matching (`line_window ±2` and `function_level`), and exported CSV/JSON/Markdown records.

---

## How It Works

### 1. Deterministic Static Analysis
`backend/app/analyzers/ast_analyzer.py` parses Python source with `ast.parse()` (never executing code) using LEGB scope-aware tracking to detect common runtime, logic, and security patterns. Rules explicitly separate confirmed defects, potential risks, and code-quality observations. Optional Semgrep scanning runs when the Semgrep CLI is installed locally (`static_analyzer.py`).

### 2. Google Gemini Integration
`backend/app/services/llm_service.py` calls Google Gemini (`gemini-3.5-flash-lite`) with native `responseSchema` JSON enforcement (`REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_RESPONSE_SCHEMA`, `VERIFICATION_RESPONSE_SCHEMA`), bounded retries for recoverable malformed output, and secret redaction before egress (`backend/app/core/security.py`). Failed live calls are surfaced as explicit errors rather than silently replaced with mock or static results.

### 3. Finding Verification Methodology
In multi-agent mode, specialized reviewer agents (Logic, Security, Performance) propose candidate findings using repository-scoped cross-file context. A Verification Agent (`backend/app/agents/verification_agent.py`) then evaluates each candidate using a reason-first JSON schema (`reason` before `decision`) under one of three policies:
- **`hard_reject`:** Drops unsupported findings to maximize precision (risks losing recall).
- **`soft_downgrade`:** Preserves uncertain findings as `Needs human review` instead of hard-dropping them.
- **`calibrated`:** Balances source grounding, file/line validity, and explicit disproof to classify candidates into verified, `Needs human review`, or rejected—while retaining all candidate audit records.

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (SQLite dev / PostgreSQL `psycopg3` prod), `ast` stdlib, optional Semgrep
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Flow, Lucide Icons
- **LLM Provider:** Google Gemini (`gemini-3.5-flash-lite`) as the sole external AI provider
- **Tooling & Deployment:** Docker / Docker Compose, Render (backend), Vercel (frontend), GitHub Actions

---

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the verified architecture diagram and security boundaries.

```text
React + TypeScript (Vercel)
  └─ frontend/src/api/client.ts (normalizeApiBase + HTML/CORS error diagnostics)
        │  HTTPS JSON (/api/*)
        ▼
FastAPI (Render / Docker)
  ├─ Middleware: exact normalized CORS_ORIGINS · per-IP rate limit · security headers
  ├─ Access & ingestion guards: ENABLE_PUBLIC_LIVE_LLM / X-ReviewX-Key · ZIP guards · secret redaction
  ├─ Static Analyzer (Python AST, optional Semgrep)
  ├─ Repository Context Builder (symbols, imports, call/dep graphs)
  ├─ Gemini Provider (responseSchema, bounded retries, token telemetry)
  ├─ Reason-First Verification Agent (hard_reject | soft_downgrade | calibrated)
  └─ SQLAlchemy 2.x (SQLite local / PostgreSQL prod)
```

---

## Measured BugsInPy Benchmark Results

All numbers below come directly from persisted SQLite runs against **26 authentic BugsInPy bugs** across `PySnooper`, `cookiecutter`, `httpie`, `sanic`, and `tqdm` (`gemini-3.5-flash-lite`, zero mock fallback). Exported source records live in `docs/evaluation/bugs_in_py/`, `docs/evaluation/baseline/`, and `docs/evaluation/verification/`.

`line_window ±2` and `function_level` policies are reported separately. True negatives, specificity, and false-positive rate are omitted because the dataset has no labeled negative-control population.

### Strict `line_window ±2` (defect + risk only, 1-to-1 matching)

| Configuration | Nature | Completed | TP | FP | FN | Precision | Recall | F1 | Malformed JSON |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Static AST Baseline (`p14-A`) | deterministic | 26 / 26 | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | 0 |
| Fixed `%` AST (`p15-A`) | deterministic | 26 / 26 | 1 | 24 | 51 | `0.0400` | `0.0192` | `0.0259` | 0 |
| Gemini Only (`p14-B`) | live | 24 / 26 | 4 | 39 | 46 | `0.0930` | `0.0800` | `0.0860` | 2 |
| Gemini + `responseSchema` (`p15-B`) | live | 26 / 26 | 4 | 31 | 48 | `0.1143` | `0.0769` | `0.0919` | 0 |
| Multi-Agent + Hard Reject (`p16-A-hard`) | live | 26 / 26 | 7 | 30 | 45 | `0.1892` | `0.1346` | `0.1573` | 0 |
| Multi-Agent + Soft Downgrade (`p16-B-soft`) | live | 26 / 26 | 7 | 61 | 45 | `0.1029` | `0.1346` | `0.1166` | 0 |
| Multi-Agent + Calibrated (`p16-C-cal`) | live | 26 / 26 | 8 | 62 | 44 | `0.1143` | `0.1538` | `0.1311` | 0 |

### Separate Policy: `function_level` (`p16_r1`, 78 / 78 completed)

| Configuration | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `p16-A-hard` (`hard_reject`) | 9 | 27 | 48 | `0.2500` | `0.1579` | `0.1936` |
| `p16-B-soft` (`soft_downgrade`) | 11 | 53 | 46 | `0.1719` | `0.1930` | `0.1818` |
| `p16-C-cal` (`calibrated`) | 17 | 51 | 40 | `0.2500` | `0.2982` | `0.2720` |

> **Incomplete repeat runs:** `p16_r2` completed 6 / 26 bugs before hitting Gemini's daily HTTP 429 quota limit; `p16_r3` was not run. Neither is reported as a completed benchmark.

---

## Screenshot

![ReviewX AI Settings and Provider Diagnostics](docs/screenshots/settings_ui.png)

---

## Local Setup

### Windows PowerShell

```powershell
# 1. Environment config (leave GEMINI_API_KEY empty for deterministic demo mode)
Copy-Item .env.example .env

# 2. Backend (http://127.0.0.1:8000)
python -m pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000

# 3. Frontend (http://127.0.0.1:5173, in a second terminal)
npm.cmd install --prefix frontend
npm.cmd run dev --prefix frontend
```

### macOS / Linux

```bash
cp .env.example .env
python3 -m pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000

# In a second terminal:
npm install --prefix frontend && npm run dev --prefix frontend
```

### Environment Variables

Templates contain placeholders only: [.env.example](.env.example), [.env.production.example](.env.production.example), and [frontend/.env.example](frontend/.env.example).

| Variable | Side | Purpose |
| --- | --- | --- |
| `APP_ENV` | Backend | `development` or `production` (rejects wildcard `CORS_ORIGINS='*'`) |
| `DATABASE_URL` | Backend | Defaults to local SQLite; accepts `postgres://` or `postgresql://` (normalized to `postgresql+psycopg://`) |
| `CORS_ORIGINS` | Backend | Comma-separated exact allowed frontend origins (trailing slashes normalized) |
| `GEMINI_API_KEY` | Backend | Optional Google Gemini API key; never exposed to the browser |
| `LLM_MODEL` | Backend | Default: `gemini-3.5-flash-lite` |
| `ENABLE_PUBLIC_LIVE_LLM` | Backend | Keep `false` on public deployments to protect Gemini quota; deterministic mode stays open |
| `PUBLIC_API_KEY` | Backend | Optional shared secret checked via `X-ReviewX-Key` when `ENABLE_PUBLIC_LIVE_LLM=false` |
| `RATE_LIMIT_PER_MINUTE` / `LLM_RATE_LIMIT_PER_MINUTE` | Backend | In-memory per-IP sliding-window limits |
| `VITE_API_BASE_URL` | Frontend | Backend origin (e.g. `https://reviewx-ai-backend.onrender.com`, no trailing `/api`) |

---

## Deterministic Demo vs. Live Gemini

- **Deterministic Demo:** Click **Run Deterministic Demo (No API Key)** on Showcase or run `POST /api/reviews/sample?use_llm=false`. Runs Python AST rules only on `sample_project/app/`.
- **Live Gemini Review:** Configure `GEMINI_API_KEY` on the backend and run with `use_llm=true`. The backend does not silently substitute static/mock results when live Gemini fails; failures are surfaced clearly.

---

## Testing

```bash
# Backend deterministic unit & integration tests (no API key required)
python -m pytest backend/tests -q --tb=short

# Frontend strict TypeScript check + production build
frontend/node_modules/.bin/tsc -p frontend/tsconfig.json --noEmit --noUnusedLocals --noUnusedParameters
npm run build --prefix frontend
```

- Automated CI: [.github/workflows/ci.yml](.github/workflows/ci.yml) runs deterministic backend pytest, `npm ci`, strict TypeScript checks, and production Vite build from `frontend/`.
- Manual live Gemini connectivity check: [.github/workflows/live-gemini-check.yml](.github/workflows/live-gemini-check.yml) (requires `GEMINI_API_KEY` repo secret).

---

## Deployment

- **Backend (Render, Docker):** Configured in [render.yaml](render.yaml) and [backend/Dockerfile](backend/Dockerfile) with `healthCheckPath: /api/health`. Set `APP_ENV=production`, `CORS_ORIGINS=https://reviewx-ai.vercel.app`, `ENABLE_PUBLIC_LIVE_LLM=false`, `GEMINI_API_KEY`, and managed PostgreSQL `DATABASE_URL`.
- **Frontend (Vercel):** Configured in [frontend/vercel.json](frontend/vercel.json) with `Root Directory: frontend`, build command `npm run build`, output directory `dist`, and `VITE_API_BASE_URL=https://reviewx-ai-backend.onrender.com`.
- **Local PostgreSQL stack:** `docker compose up --build -d` (see [docker-compose.yml](docker-compose.yml)).
- Full walkthrough: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## Security & Known Limitations

- Uploaded/submitted code is **never executed** (`ast.parse()` only; generated test scaffolds record `executed=False`).
- ZIP ingestion guards against path traversal, symlinks, binary/null-byte files, file-count limits, and uncompressed size bombs.
- Regex secret redaction runs before outbound Gemini calls; untrusted source is delimited in prompts.
- HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`), per-IP rate limiting (resets on restart; **not** authentication), and `ENABLE_PUBLIC_LIVE_LLM=false` quota protection.
- **Limitations:** Deep AST and repository intelligence support **Python only**; single-workspace tool (no multi-tenant auth/RBAC); verification does not guarantee correctness; Gemini free-tier daily quota limits repeated multi-agent benchmarks.

---

## Development Transparency

AI coding assistants were used during development for drafting, refactoring, test generation, and debugging support. Requirements, architectural decisions, benchmark isolation, real BugsInPy curation, production debugging, validation checks, and release trade-offs were directed, reviewed, and verified iteratively.

---

## License

Licensed under the [MIT License](LICENSE) — Copyright (c) 2026 Hemanth Diddi.

---

## Documentation

Browse [docs/README.md](docs/README.md) for architecture, setup, demo, deployment, security, benchmark methodology, and exported evaluation records.
