# ReviewX AI — System Architecture

```mermaid
flowchart TD
    User["Developer / Reviewer"] --> FE["React 18 + TypeScript + Vite Frontend<br/>frontend/src/api/client.ts (URL normalization + HTML/CORS error diagnostics)"]
    FE --> MW["FastAPI Middleware Stack<br/>CORS (normalized exact origins) · Per-IP Rate Limit · Security Headers"]
    MW --> API["FastAPI Routes (single /api prefix, 64 OpenAPI paths)<br/>/api/reviews · /api/repositories · /api/multi-agent · /api/benchmark · /api/dashboard/stats · /api/settings/* · /api/health · /api/ready"]
    API --> Guard["Access & Ingestion Guards<br/>ENABLE_PUBLIC_LIVE_LLM / X-ReviewX-Key · ZIP/Path/Symlink/Bomb Guards · Secret Redaction"]
    Guard --> Orch["Review Orchestrator"]
    Orch --> AST["Static Analyzer<br/>LEGB Python AST · Optional Semgrep"]
    Orch --> RI["Repository Context Builder<br/>Symbols · Imports · Call/Dep Graphs · Target-Function Scope"]
    Orch --> Gem["Gemini Provider (gemini-3.5-flash-lite)<br/>responseSchema · Bounded Retries · Token Telemetry"]
    AST --> Ver["Reason-First Verification Agent<br/>hard_reject · soft_downgrade · calibrated"]
    RI --> Gem
    Gem --> Ver
    Ver --> Cons["Finding Consolidation & Deduplication<br/>Confirmed vs Needs Human Review vs Rejected"]
    Cons --> DB[("SQLAlchemy 2.x<br/>SQLite (dev) / PostgreSQL psycopg3 (prod)")]

    subgraph BM["Offline Benchmarking Workflow (Zero Ground-Truth Leakage)"]
        DS["BugsInPy Snapshots (Buggy Source Only)"] --> Runner["Experiment Runner (Resume-Safe, No Mock Fallback)"]
        Runner --> Preds["Persisted Predictions & Audit Telemetry"]
        GT["Evaluator-Only Ground Truth"] --> Matcher["1-to-1 Matcher (line_window ±2 | function_level)"]
        Preds --> Matcher
        Matcher --> Metrics["Metrics, Stability, CSV/JSON/MD Exports"]
    end
    Metrics --> DB
```

## Module Map

| Layer | Path | Responsibility |
| --- | --- | --- |
| Frontend Pages | `frontend/src/pages/` | Showcase, Dashboard, New Review, Review Results, Repository Intelligence, Multi-Agent Review, Benchmarking, History, Settings |
| Frontend Components | `frontend/src/components/` | `CodeViewer`, `FindingCard`, `DependencyGraphView` (React Flow), `DistributionChart`, `ErrorBoundary`, `Layout`, `Toast` |
| API Routes | `backend/app/api/routes/` | `dashboard`, `history`, `review`, `repository`, `multi_agent`, `benchmark` |
| Static Analysis | `backend/app/analyzers/` | LEGB scope-aware `ast_analyzer.py` + optional Semgrep wrapper `static_analyzer.py` |
| Repository Intelligence | `backend/app/repository_intelligence/` | Parser, indexer, symbol extractor, import resolver, call/dependency graphs, chunker, embeddings, retriever, context builder, cross-file analyzer |
| Multi-Agent Review | `backend/app/agents/` | Logic, Security, Performance, Test Generation, reason-first Verification Agent + orchestrator + versioned prompts |
| Benchmarking | `backend/app/benchmarking/` | Dataset manager, BugsInPy importer, unified-diff GT adapter, 1-to-1 matcher, metrics, cost/latency, stats, rule analysis, error analysis, prompt registry, exporters |
| Persistence | `backend/app/models/`, `backend/app/database/` | SQLAlchemy 2.x ORM with PostgreSQL URL normalization and safe additive schema updates |

## Key Data & Security Boundaries
1. **Frontend API Client (`frontend/src/api/client.ts`):** Normalizes `VITE_API_BASE_URL` (strips trailing slashes and accidental `/api`), checks `Content-Type` so HTML error pages / SPA fallbacks never produce confusing JSON parse errors, and reports non-secret CORS/network diagnostics.
2. **Middleware & Rate Limiting (`backend/app/main.py`, `backend/app/core/rate_limit.py`):** Exact normalized `CORS_ORIGINS` (wildcard `*` rejected when `APP_ENV=production`), sliding-window per-IP rate limiting (exempts `/`, `/api/health`, `/api/ready`), security headers, and `require_live_llm_access()` protecting live Gemini quota when `ENABLE_PUBLIC_LIVE_LLM=false`.
3. **API & Ingestion (`backend/app/utils/file_handler.py`):** Validates `.py` / `.zip` strictly in memory; never executes uploaded code.
4. **LLM Boundary (`backend/app/services/llm_service.py`):** Redacts secrets before egress, frames source as untrusted data, validates every response against Pydantic schemas (`REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_RESPONSE_SCHEMA`, reason-first `VERIFICATION_RESPONSE_SCHEMA`).
5. **Benchmark Isolation (`backend/app/benchmarking/`):** Reviewers only read `load_reviewer_files()`. Evaluator ground truth (`load_evaluator_defects()`) is loaded strictly post-review.
