# ReviewX AI — System Architecture

ReviewX AI is a modular full-stack platform combining deterministic Python static analysis, repository-level code intelligence, multi-agent AI review, adversarial verification, and reproducible benchmarking.

```mermaid
flowchart TD
    UI["React 18 + TypeScript + Vite + Tailwind<br/>Dashboard · New Review · Results · Repo Intel · Multi-Agent · Benchmarking · History · Settings"]
    API["FastAPI REST API<br/>/api/reviews · /api/repositories · /api/multi-agent · /api/benchmark"]
    SEC["Security Layer<br/>ZIP Path/Symlink/Bomb Guards · Secret Redaction · Prompt-Injection Framing"]
    AST["Static Analysis<br/>LEGB Scope-Aware Python AST · Optional Semgrep"]
    RI["Repository Intelligence<br/>Symbols · Imports · Call Graph · Dep Graph · Semantic Chunks · Context Builder"]
    MA["Multi-Agent Orchestrator<br/>Logic · Security · Performance · Test Gen · Verification · Consolidator"]
    LLM["Google Gemini Provider<br/>gemini-3.5-flash-lite (Structured JSON)"]
    BM["Benchmarking & Research Engine<br/>BugsInPy Adapter · Strict GT Isolation · 1-to-1 Matcher · Stats · Paper & ZIP Export"]
    DB[("SQLAlchemy 2.x<br/>SQLite (dev) / PostgreSQL (prod)")]

    UI --> API
    API --> SEC --> AST
    SEC --> RI --> MA --> LLM
    API --> BM
    AST --> DB
    RI --> DB
    MA --> DB
    BM --> DB
```

## Module Map

| Layer | Directory | Responsibility |
| --- | --- | --- |
| Frontend Pages | `frontend/src/pages/` | Dashboard, New Review, Review Results, Repository Intelligence, Multi-Agent, Benchmarking, History, Settings |
| Frontend Components | `frontend/src/components/` | `CodeViewer`, `FindingCard`, `DependencyGraphView` (React Flow), `DistributionChart`, `ErrorBoundary`, `Layout`, `Toast` |
| API Routes | `backend/app/api/routes/` | `dashboard`, `history`, `review`, `repository`, `multi_agent`, `benchmark` |
| Static Analysis | `backend/app/analyzers/` | LEGB scope-aware `ast_analyzer.py` + optional Semgrep wrapper `static_analyzer.py` |
| Repository Intelligence | `backend/app/repository_intelligence/` | Parser, indexer, symbol extractor, import resolver, call/dependency graphs, chunker, embeddings, retriever, context builder, cross-file analyzer |
| Multi-Agent Review | `backend/app/agents/` | Logic, Security, Performance, Test Generation, Verification agents + sequential/parallel orchestrator + versioned prompts |
| Benchmarking | `backend/app/benchmarking/` | Dataset manager, BugsInPy importer, unified-diff GT adapter, 1-to-1 matcher, metrics, cost/latency, stats, rule-level FP analysis, error analysis, prompt registry, paper & ZIP exporter |
| Persistence | `backend/app/models/`, `backend/app/database/` | SQLAlchemy ORM (SQLite default, PostgreSQL-ready) with safe additive schema migrations |
