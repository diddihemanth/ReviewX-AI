# ReviewX AI — System Architecture (Phase 17)

```mermaid
flowchart TD
    User["Developer / Recruiter"] --> FE["React 18 + TypeScript + Vite Frontend<br/>Showcase · Dashboard · New Review · Repo Intel · Multi-Agent · Benchmarking · Results · History · Settings"]
    FE --> API["FastAPI Backend + Security Headers Middleware<br/>/api/reviews · /api/repositories · /api/multi-agent · /api/benchmark · /api/health · /api/ready"]
    API --> Guard["Ingestion & Security Layer<br/>Path/Symlink/ZIP-Bomb Guards · Secret Redaction · Prompt-Injection Framing"]
    Guard --> Orch["Review Orchestrator"]
    Orch --> AST["Static Analyzer<br/>LEGB Python AST (%-format & closure fixes) · Optional Semgrep"]
    Orch --> RI["Repository Context Builder<br/>Symbols · Imports · Call/Dep Graphs · Target-Function Scope"]
    Orch --> Gem["Gemini Provider (gemini-3.5-flash-lite)<br/>responseSchema · Bounded Retries · Honest Token Telemetry"]
    AST --> Ver["Reason-First Verification Agent<br/>hard_reject · soft_downgrade · calibrated"]
    RI --> Gem
    Gem --> Ver
    Ver --> Cons["Finding Consolidation & Deduplication<br/>Attribution · Confirmed vs Needs Human Review vs Rejected"]
    Cons --> DB[("SQLAlchemy 2.x<br/>SQLite (dev) / PostgreSQL psycopg3 (prod)")]

    subgraph BM["Separate Offline Benchmarking Workflow (Zero GT Leakage)"]
        DS["BugsInPy Snapshots (Buggy Source Only)"] --> Runner["Experiment Runner (Resume-Safe, No Mock Fallback)"]
        Runner --> Preds["Persisted Predictions & Audit Telemetry"]
        GT["Evaluator-Only Ground Truth"] --> Matcher["1-to-1 Matcher (line_window ±2 | function_level)"]
        Preds --> Matcher
        Matcher --> Metrics["Metrics, Stability, CSV/JSON/MD Exports"]
    end
    Metrics --> DB
```

## Key Data & Security Boundaries
1. **API & Ingestion (`backend/app/utils/file_handler.py`):** Validates `.py` / `.zip` strictly in memory; never executes uploaded code.
2. **LLM Boundary (`backend/app/services/llm_service.py`):** Redacts secrets before egress, wraps source as untrusted data, validates every response against Pydantic schemas (`REVIEW_RESPONSE_SCHEMA`, `AGENT_REVIEW_RESPONSE_SCHEMA`, reason-first `VERIFICATION_RESPONSE_SCHEMA`).
3. **Database Layer (`backend/app/database/connection.py`):** Normalizes `postgres://` / `postgresql://` → `postgresql+psycopg://`, uses `pool_pre_ping=True`, and runs safe additive migrations without deleting historical data.
4. **Benchmark Isolation (`backend/app/benchmarking/`):** Reviewers only access `load_reviewer_files()`. Ground truth is read exclusively offline by `load_evaluator_defects()` after review execution completes.
