# ReviewX AI — Documentation Index

## Project Guides
- [System Architecture](ARCHITECTURE.md) — Mermaid diagram, module map, rate-limiting and access guards, and benchmark isolation boundaries.
- [Local Setup Guide](SETUP.md) — Environment configuration and local development commands (Windows, macOS, Linux).
- [Demo Walkthrough](DEMO.md) — Deterministic AST sample review vs. live Gemini review and repository exploration.
- [Deployment Guide](DEPLOYMENT.md) — Render (Docker + PostgreSQL), Vercel (`frontend/`), and local Docker Compose setup.
- [Security Model](SECURITY.md) — Upload/ZIP traversal guards, secret redaction, AST-only execution, CORS, and quota protection.

## Benchmark Methodology & Exports
- [Research Design](RESEARCH_DESIGN.md) — Evaluation questions, hypotheses, matching rules, and limitations.
- [Real-World Datasets](REAL_WORLD_DATASETS.md) — BugsInPy dataset provenance, licensing review, and acquisition workflow.
- Raw exported experiment records (26 authentic BugsInPy bugs across `PySnooper`, `cookiecutter`, `httpie`, `sanic`, and `tqdm`):
  - `evaluation/bugs_in_py/` — Baseline static analysis and initial live Gemini runs
  - `evaluation/baseline/` — Structured output (`responseSchema`), `%`-format AST fix, and function-scoped context runs
  - `evaluation/verification/` — Verification calibration (`hard_reject`, `soft_downgrade`, `calibrated`) and repeat-run records
