# ReviewX AI

**Intelligent Code Review. Explainable Findings. Repository-Aware Verification.**

![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)
![Backend](https://img.shields.io/badge/Backend-FastAPI%20%7C%20SQLAlchemy-009688?logo=fastapi&logoColor=white)
![Frontend](https://img.shields.io/badge/Frontend-React%20%7C%20TypeScript%20%7C%20Vite-61DAFB?logo=react&logoColor=black)
![LLM](https://img.shields.io/badge/AI-Google%20Gemini%20(gemini--3.5--flash--lite)-4285F4?logo=google&logoColor=white)
![Demo](https://img.shields.io/badge/Demo-Deterministic%20(No%20API%20Key%20Needed)-22C55E)

---

## 1. Overview
ReviewX AI is a full-stack intelligent code review platform that combines **LEGB scope-aware Python static analysis**, **Google Gemini structured reasoning**, **repository-level context**, **multi-agent reason-first verification**, and **reproducible BugsInPy benchmarking** to identify and explain potential software defects.

## 2. Problem & Solution
- **Problem:** Deterministic static rules miss semantic bugs and flood developers with heuristic false positives; raw LLMs hallucinate file paths, emit malformed JSON on complex code, and lack verifiable precision/recall evidence.
- **Solution:** Pair static AST grounding with Gemini `responseSchema` structured output, function-scoped cross-file context, a reason-first Verification Agent (`hard_reject` | `soft_downgrade` | `calibrated`), and an isolated offline benchmarking engine.

## 3. Key Features
- **Portfolio Showcase & One-Click Demo:** Run a **deterministic sample project review with zero API key**, or toggle **Live Gemini** when `GEMINI_API_KEY` is configured.
- **LEGB Scope-Aware Static Analysis:** Python AST engine separating confirmed defects, potential risks, and code-quality observations (plus `%` string-formatting false-positive fix). Optional Semgrep support.
- **Gemini Structured Output:** `gemini-3.5-flash-lite` with `REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_RESPONSE_SCHEMA`, and reason-first `VERIFICATION_RESPONSE_SCHEMA` + bounded retries and honest token tracking (`0` malformed JSON across 130 Phase 15 runs).
- **Repository Intelligence:** Symbol extraction, import resolution, interactive React Flow dependency graph, call graph, semantic search, and target-function-scoped cross-file context with completeness warnings.
- **Multi-Agent Verification:** Logic, Security, Performance, Test Generation, and Verification agents supporting `hard_reject`, `soft_downgrade`, and `calibrated` policies.
- **Reproducible Benchmarking:** Strict ground-truth isolation, 1-to-1 matching (`line_window ±2` & `function_level`), resume-safe tracking, and SQLite CSV/JSON/Markdown exports.

## 4. Measured Real-World Results (26 Authentic BugsInPy Bugs)

> All scores come directly from persisted SQLite runs across `PySnooper`, `cookiecutter`, `httpie`, `sanic`, and `tqdm` (`gemini-3.5-flash-lite`, zero mock fallback). Strict `line_window ±2` and `function_level` policies are kept strictly separate. TN/Specificity/FPR are omitted (no negative-example population).

### Strict `line_window ±2` (defect + risk only, strict 1-to-1)
| Configuration | Nature | Completed | TP | FP | FN | Precision | Recall | F1 | Malformed JSON |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Static AST Baseline (`p14-A`) | deterministic | 26 / 26 | 1 | 28 | 51 | `0.0345` | `0.0192` | `0.0247` | 0 |
| Fixed `%` AST (`p15-A`) | deterministic | 26 / 26 | 1 | 24 | 51 | `0.0400` | `0.0192` | `0.0259` | 0 |
| Gemini Only (`p14-B`) | live | 24 / 26 | 4 | 39 | 46 | `0.0930` | `0.0800` | `0.0860` | 2 |
| Gemini + `responseSchema` (`p15-B`) | live | 26 / 26 | 4 | 31 | 48 | `0.1143` | `0.0769` | `0.0919` | **0** |
| Multi-Agent + Hard Reject (`p16-A-hard`) | live | 26 / 26 | 7 | **30** | 45 | **`0.1892`** | `0.1346` | **`0.1573`** | **0** |
| Multi-Agent + Soft Downgrade (`p16-B-soft`) | live | 26 / 26 | 7 | 61 | 45 | `0.1029` | `0.1346` | `0.1166` | **0** |
| Multi-Agent + Calibrated (`p16-C-cal`) | live | 26 / 26 | **8** | 62 | **44** | `0.1143` | **`0.1538`** | `0.1311` | **0** |

### Separate Policy: `function_level` (`p16_r1`, 78 / 78 Completed)
| Configuration | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `p16-A-hard` (`hard_reject`) | 9 | **27** | 48 | **`0.2500`** | `0.1579` | `0.1936` |
| `p16-B-soft` (`soft_downgrade`) | 11 | 53 | 46 | `0.1719` | `0.1930` | `0.1818` |
| `p16-C-cal` (`calibrated`) | **17** | 51 | **40** | **`0.2500`** | **`0.2982`** | **`0.2720`** |

*(Repeat stability note: `p16_r2` completed 6/26 bugs before hitting Gemini's daily HTTP 429 `quota_exceeded` limit; `p16_r3` remains pending quota reset.)*

## 5. Screenshots
Real UI captures from the running application are stored in [`docs/screenshots/phase17/`](docs/screenshots/phase17/).

## 6. Architecture
See [docs/PHASE17_SYSTEM_ARCHITECTURE.md](docs/PHASE17_SYSTEM_ARCHITECTURE.md) for the full Mermaid diagram, API flows, and security boundaries.

## 7. Quick Start (Local)
```bash
# 1. Configure environment (leave GEMINI_API_KEY blank for deterministic demo mode)
cp .env.example .env

# 2. Backend (FastAPI on :8000)
python -m pip install -r backend/requirements.txt
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000

# 3. Frontend (Vite on :5173 — use npm.cmd on Windows PowerShell if needed)
cd frontend && npm install && npm run dev
```
- Liveness: `http://127.0.0.1:8000/api/health` · DB Readiness: `http://127.0.0.1:8000/api/ready` · OpenAPI: `http://127.0.0.1:8000/docs`

## 8. Docker (Local PostgreSQL) & Deployment
- Local Postgres stack: `docker compose up --build -d` (see [docker-compose.yml](docker-compose.yml) and [.dockerignore](.dockerignore)).
- Cloud deployment configs prepared for **Render** ([render.yaml](render.yaml)) + **Vercel** ([frontend/vercel.json](frontend/vercel.json)) + managed PostgreSQL (`normalize_database_url()` auto-converts `postgres://` → `postgresql+psycopg://`).
- Step-by-step instructions: [docs/PHASE17_DEPLOYMENT_GUIDE.md](docs/PHASE17_DEPLOYMENT_GUIDE.md). *(No public hosted instance is deployed yet.)*

## 9. Testing
```bash
python -m pytest backend/tests -q --tb=short
npm run build --prefix frontend
```
CI runs deterministic backend pytest and frontend TypeScript/Vite build on every push/PR ([.github/workflows/ci.yml](.github/workflows/ci.yml))—no API key required.

## 10. Security Highlights
- Never executes submitted code (`ast.parse()` only; generated tests always have `executed=False`).
- ZIP path-traversal, symlink, binary, null-byte, file-count, and uncompressed-size guards.
- Regex secret redaction prior to Gemini calls + untrusted-data prompt delimiters.
- HTTP security headers middleware + wildcard CORS rejected in production (`APP_ENV=production`).
- Full audit: [docs/PHASE17_SECURITY_AUDIT.md](docs/PHASE17_SECURITY_AUDIT.md).

## 11. Documentation
- [Production Readiness Audit](docs/PHASE17_PRODUCTION_READINESS_AUDIT.md)
- [System Architecture](docs/PHASE17_SYSTEM_ARCHITECTURE.md)
- [Deployment Guide](docs/PHASE17_DEPLOYMENT_GUIDE.md)
- [Security Audit](docs/PHASE17_SECURITY_AUDIT.md)
- [UI Polish Report](docs/PHASE17_UI_POLISH_REPORT.md)
- [Portfolio Showcase Summary](docs/PHASE17_PORTFOLIO_SHOWCASE.md)
- [3–5 Min Demo Script](docs/PHASE17_DEMO_SCRIPT.md)
- [Resume Entry & 20 Interview Q&As](docs/PHASE17_RESUME_AND_INTERVIEW.md)
- Phase Reports: [Phase 14](docs/PHASE14_LIVE_GEMINI_BUGSINPY_REPORT.md) · [Phase 15](docs/PHASE15_REVIEW_ACCURACY_OPTIMIZATION_REPORT.md) · [Phase 16](docs/PHASE16_VERIFICATION_CALIBRATION_REPORT.md)

## 12. Limitations & Roadmap
- **Current Limitations:** Deep AST & repository intelligence support **Python** only; single-workspace tool (no multi-tenant auth/RBAC); no built-in HTTP rate limiting; live PostgreSQL untested locally; Gemini daily free-tier quota limits repeated multi-agent benchmarks.
- **Roadmap:** Complete `p16_r2`/`p16_r3` repeats after quota reset · Add negative-control dataset for true FPR/specificity · Hosted Render/Vercel/Postgres deployment with auth & edge rate limiting · Tree-sitter JS/TS support.
