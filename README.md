# ReviewX AI

**AI-assisted Python code review and bug detection platform** combining deterministic AST static analysis, repository intelligence, multi-agent review, finding verification, and reproducible benchmark evaluation.

[![CI](https://github.com/diddihemanth/ReviewX-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/diddihemanth/ReviewX-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React%20%2B%20TypeScript-Frontend-61DAFB?logo=react&logoColor=black)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

- **Live Frontend:** https://reviewx-ai.vercel.app/
- **Backend API:** https://reviewx-ai-backend.onrender.com/
- **Interactive API Docs (Swagger):** https://reviewx-ai-backend.onrender.com/docs
- **Source Code:** https://github.com/diddihemanth/ReviewX-AI

---

## Project Overview

ReviewX AI analyzes Python code snippets, uploaded files, and ZIP archives to identify potential bugs, runtime errors, security vulnerabilities, and code-quality issues. Rather than relying solely on raw LLM prompts, the system pairs deterministic Python AST analysis with structured Google Gemini reasoning, repository-level context, and an explicit verification step that challenges candidate findings before surfacing them.

Every capability is designed to be inspectable and measurable: reviews distinguish verified defects from potential risks and code-quality observations, deterministic demo reviews run without any API key, and reviewer configurations are evaluated offline against real open-source bugs from BugsInPy.

> **Scope notice:** ReviewX AI is a software engineering portfolio and evaluation platform—not a guaranteed production-grade security scanner. AI-generated and static findings may contain false positives or miss real defects. Always review and test suggested fixes before applying them.

---

## Key Capabilities

- **Python AST Static Analysis:** Scope-aware (LEGB) static analyzer detecting common runtime, logic, and security patterns without executing submitted code. Separates confirmed defects, potential risks, and code-quality observations, with optional Semgrep integration when installed locally.
- **Structured Google Gemini Integration:** Uses `gemini-3.5-flash-lite` with native JSON `responseSchema` enforcement, bounded retries for recoverable malformed responses, regex secret redaction prior to egress, and token telemetry. Live inference failures are surfaced explicitly instead of silently falling back to static or mock output.
- **Multi-Agent Code Review & Verification:** Specialized Logic, Security, and Performance reviewer agents (plus optional test scaffold generation) analyze code using repository context. A reason-first Verification Agent (`reason` generated before `decision`) classifies candidates under three configurable policies—`hard_reject`, `soft_downgrade`, and `calibrated`—into verified defects, `Needs human review` items, or rejected candidates with preserved audit records.
- **Repository Intelligence:** Indexes uploaded Python repositories to extract symbols, resolve imports, construct dependency and call graphs (visualized with React Flow), perform semantic code retrieval, and build target-function-scoped cross-file context.
- **Review Workspace & History:** Full-stack dashboard with review submission (snippet, file, ZIP, or one-click sample project), severity/category/file filters, source line highlighting, review history, and comparison views.
- **Secure Ingestion & API Guards:** ZIP path-traversal, symlink, binary/null-byte, file-count, and uncompressed-size protections; exact normalized CORS origins; per-IP sliding-window rate limiting; HTTP security headers; and `ENABLE_PUBLIC_LIVE_LLM=false` quota protection (`HTTP 403` for anonymous live requests).
- **Offline Benchmarking & Telemetry:** Strict ground-truth isolation (`load_reviewer_files()` vs. evaluator-only `load_evaluator_defects()`), 1-to-1 defect matching (`line_window ±2` and `function_level`), latency and token tracking, and CSV/JSON/Markdown exports.
- **Automated Testing & Delivery:** 114 deterministic backend tests, strict TypeScript checking, Vite production builds, GitHub Actions CI, Docker Compose support, Render backend deployment, and Vercel frontend deployment.

---

## Architecture

```text
React + TypeScript Frontend (Vercel)
  └─ API client with base URL normalization & HTML/CORS error diagnostics
        │  HTTPS JSON (/api/*)
        ▼
FastAPI Backend (Render / Docker)
  ├─ Middleware: exact CORS_ORIGINS · per-IP rate limiting · security headers
  ├─ Guards: ENABLE_PUBLIC_LIVE_LLM / X-ReviewX-Key · ZIP validation · secret redaction
  ├─ Static Analyzer (Python AST, optional Semgrep)
  ├─ Repository Context Builder (symbols, imports, dependency & call graphs)
  ├─ Gemini Reviewer Agents (Logic · Security · Performance, responseSchema)
  ├─ Verification Agent (hard_reject | soft_downgrade | calibrated)
  └─ Structured Findings, Audit Telemetry & Benchmark Storage (SQLAlchemy 2.x)
```

Detailed diagram and module map: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, SQLite (development), PostgreSQL via `psycopg3` (production configuration), Python `ast`, optional Semgrep
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Flow, Lucide React
- **AI Provider:** Google Gemini (`gemini-3.5-flash-lite`)
- **Infrastructure & CI:** Docker, Docker Compose, GitHub Actions, Render, Vercel

---

## Screenshot

![ReviewX AI Settings and Provider Diagnostics](docs/screenshots/settings_ui.png)

---

## Evaluation on BugsInPy

Reviewer configurations were evaluated on **26 authentic BugsInPy bugs** across 5 Python repositories (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, and `tqdm`) using `gemini-3.5-flash-lite` with zero mock fallback. Preserved raw CSV/JSON records live under:

- [docs/evaluation/bugs_in_py/](docs/evaluation/bugs_in_py/) — baseline static analysis and initial live Gemini runs
- [docs/evaluation/baseline/](docs/evaluation/baseline/) — structured output (`responseSchema`), `%`-format AST fix, and function-scoped context runs
- [docs/evaluation/verification/](docs/evaluation/verification/) — verification policy comparisons (`hard_reject`, `soft_downgrade`, `calibrated`) and repeat-run records

Matching policies are reported separately. True negatives, specificity, and false-positive rate are omitted because the dataset has no labeled negative-control population.

### Strict `line_window ±2` (defect and risk findings, 1-to-1 matching)

| Configuration | Nature | Completed | TP | FP | FN | Precision | Recall | F1 | Malformed JSON |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Static AST Baseline (`p14-A`) | deterministic | 26 / 26 | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | 0 |
| Scope & `%`-Format AST (`p15-A`) | deterministic | 26 / 26 | 1 | 24 | 51 | `0.0400` | `0.0192` | `0.0259` | 0 |
| Gemini Only (`p14-B`) | live | 24 / 26 | 4 | 39 | 46 | `0.0930` | `0.0800` | `0.0860` | 2 |
| Gemini + `responseSchema` (`p15-B`) | live | 26 / 26 | 4 | 31 | 48 | `0.1143` | `0.0769` | `0.0919` | 0 |
| Multi-Agent + Hard Reject (`p16-A-hard`) | live | 26 / 26 | 7 | 30 | 45 | `0.1892` | `0.1346` | `0.1573` | 0 |
| Multi-Agent + Soft Downgrade (`p16-B-soft`) | live | 26 / 26 | 7 | 61 | 45 | `0.1029` | `0.1346` | `0.1166` | 0 |
| Multi-Agent + Calibrated (`p16-C-cal`) | live | 26 / 26 | 8 | 62 | 44 | `0.1143` | `0.1538` | `0.1311` | 0 |

### Separate Policy: `function_level` (78 / 78 runs completed)

| Configuration | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `hard_reject` (`p16-A-hard`) | 9 | 27 | 48 | `0.2500` | `0.1579` | `0.1936` |
| `soft_downgrade` (`p16-B-soft`) | 11 | 53 | 46 | `0.1719` | `0.1930` | `0.1818` |
| `calibrated` (`p16-C-cal`) | 17 | 51 | 40 | `0.2500` | `0.2982` | `0.2720` |

**Evaluation limitations:** Real-world precision and recall remain modest; structured output removed malformed JSON failures (`2/26` → `0/26`), and verification calibration traded precision against recall rather than achieving both simultaneously. A second repeat run completed `6 / 26` bugs before hitting Gemini's daily HTTP 429 quota limit, and a third planned repeat was not executed.

Methodology & dataset documentation: [docs/RESEARCH_DESIGN.md](docs/RESEARCH_DESIGN.md) · [docs/REAL_WORLD_DATASETS.md](docs/REAL_WORLD_DATASETS.md).

---

## Local Setup

### Windows PowerShell

```powershell
# 1. Configure environment (leave GEMINI_API_KEY empty for deterministic demo mode)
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
| `DATABASE_URL` | Backend | Defaults to local SQLite; accepts `postgres://` / `postgresql://` (normalized to `postgresql+psycopg://`) |
| `CORS_ORIGINS` | Backend | Comma-separated exact allowed frontend origins (trailing slashes normalized) |
| `GEMINI_API_KEY` | Backend | Optional Google Gemini API key (backend-only, never sent to the browser) |
| `LLM_MODEL` | Backend | Default: `gemini-3.5-flash-lite` |
| `ENABLE_PUBLIC_LIVE_LLM` | Backend | Keep `false` on public deployments to protect Gemini quota; deterministic mode remains open |
| `PUBLIC_API_KEY` | Backend | Optional shared secret checked via `X-ReviewX-Key` when `ENABLE_PUBLIC_LIVE_LLM=false` |
| `RATE_LIMIT_PER_MINUTE` / `LLM_RATE_LIMIT_PER_MINUTE` | Backend | In-memory per-IP sliding-window request limits |
| `VITE_API_BASE_URL` | Frontend | Backend origin (e.g. `https://reviewx-ai-backend.onrender.com`, no trailing `/api`) |

---

## Usage: Deterministic Demo vs. Live Gemini

- **Deterministic Demo (no API key required):** Open **Showcase** or **Dashboard** and run the sample review (`POST /api/reviews/sample?use_llm=false`). Executes Python AST analysis only on the 7-module `sample_project/app/`.
- **Live Gemini Review:** Set `GEMINI_API_KEY` on the backend and submit reviews with AI enabled (`use_llm=true`). On the public deployment, anonymous live requests return `HTTP 403` to protect API quota.

Walkthrough: [docs/DEMO.md](docs/DEMO.md) · Local setup details: [docs/SETUP.md](docs/SETUP.md).

---

## Testing & CI

```bash
# Backend deterministic unit & integration tests (no API key required)
python -m pytest backend/tests -q --tb=short

# Frontend strict TypeScript validation + production Vite build
frontend/node_modules/.bin/tsc -p frontend/tsconfig.json --noEmit --noUnusedLocals --noUnusedParameters
npm run build --prefix frontend
```

- **Automated CI:** [.github/workflows/ci.yml](.github/workflows/ci.yml) runs backend pytest, `npm ci`, strict TypeScript checks, and production Vite build on every push and pull request.
- **Manual live Gemini probe:** [.github/workflows/live-gemini-check.yml](.github/workflows/live-gemini-check.yml) checks live readiness when triggered manually with a `GEMINI_API_KEY` secret.

---

## Deployment

- **Backend (Render, Docker):** Configured via [render.yaml](render.yaml) and [backend/Dockerfile](backend/Dockerfile) with `healthCheckPath: /api/health` and readiness endpoint `/api/ready`.
- **Frontend (Vercel):** Configured via [frontend/vercel.json](frontend/vercel.json) with `Root Directory: frontend`, build command `npm run build`, output directory `dist`, and `VITE_API_BASE_URL=https://reviewx-ai-backend.onrender.com`.
- **Local PostgreSQL stack:** `docker compose up --build -d` (see [docker-compose.yml](docker-compose.yml)).

Deployment guide: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## Security & Limitations

- **No code execution:** Submitted and uploaded Python code is parsed strictly with `ast.parse()` and is never imported or executed. Generated test scaffolds always record `executed=False`.
- **Data protection:** Apparent secrets are redacted via regex before outbound Gemini requests; ZIP uploads enforce path-traversal, symlink, binary, file-count, and size limits.
- **Known limitations:**
  - Deep AST analysis and repository intelligence currently support **Python only**.
  - AI-generated findings can include false positives and miss real defects; verification improves calibration but does not guarantee correctness.
  - The hosted Render service currently runs on **ephemeral SQLite** until managed PostgreSQL (`DATABASE_URL`) is attached, so stored reviews may reset on restarts or redeploys.
  - Single-workspace tool without multi-tenant authentication or RBAC; in-memory rate limiting resets on restart.
  - Gemini free-tier daily quota restricts live inference volume and repeated benchmark runs.

Security model: [docs/SECURITY.md](docs/SECURITY.md).

---

## Documentation

| Guide | Description |
| --- | --- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System diagram, module map, and security boundaries |
| [docs/SETUP.md](docs/SETUP.md) | Local development setup and troubleshooting |
| [docs/DEMO.md](docs/DEMO.md) | Guided walkthrough of deterministic and repository-aware reviews |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Render, Vercel, and Docker deployment steps |
| [docs/SECURITY.md](docs/SECURITY.md) | Controls, threat boundaries, and security limitations |
| [docs/RESEARCH_DESIGN.md](docs/RESEARCH_DESIGN.md) | Benchmark design, metrics, and matching rules |
| [docs/REAL_WORLD_DATASETS.md](docs/REAL_WORLD_DATASETS.md) | BugsInPy dataset provenance and acquisition protocol |
| [docs/README.md](docs/README.md) | Full documentation and evaluation archive index |

---

## License

Licensed under the [MIT License](LICENSE) — Copyright (c) 2026 Hemanth Diddi.
