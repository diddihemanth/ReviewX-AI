# ReviewX AI — Documentation Index

This folder contains both active engineering documentation and preserved historical phase reports from the iterative development of ReviewX AI.

## Core Engineering Docs
- [System Architecture](PHASE17_SYSTEM_ARCHITECTURE.md) — Current verified Mermaid diagram, request pipeline, rate limiting, and benchmark isolation boundaries.
- [Deployment Guide](PHASE17_DEPLOYMENT_GUIDE.md) — Render (Docker + PostgreSQL), Vercel (`frontend/`), and local Docker Compose setup.
- [Security Audit](PHASE17_SECURITY_AUDIT.md) — Upload/ZIP traversal guards, secret redaction, AST-only execution, CORS, and quota protection.
- [Setup Guide](SETUP.md) — Local development instructions.
- [Demo Walkthrough](DEMO.md) — Deterministic sample demo vs. live Gemini review steps.

## Benchmark Evidence (Published Real-World Results)
All published metrics in `README.md` and the Showcase page come from persisted SQLite runs against **26 authentic BugsInPy bugs** (`PySnooper`, `cookiecutter`, `httpie`, `sanic`, `tqdm`), exported under:
- `phase14_results/` — Baseline static AST + first live Gemini runs (`p14-A` through `p14-E`).
- `phase15_results/` — Gemini `responseSchema` structured output + `%`-formatting AST fix + function-scoped context (`p15-A` through `p15-E`).
- `phase16_results/` — Reason-first verification calibration (`hard_reject`, `soft_downgrade`, `calibrated`) and incomplete repeat tracking (`p16_r1`, partial `p16_r2`).
- Reports: [Phase 14](PHASE14_LIVE_GEMINI_BUGSINPY_REPORT.md) · [Phase 15](PHASE15_REVIEW_ACCURACY_OPTIMIZATION_REPORT.md) · [Phase 16](PHASE16_VERIFICATION_CALIBRATION_REPORT.md)

## Portfolio & Interview Notes
- [Showcase Summary](PHASE17_PORTFOLIO_SHOWCASE.md) · [Demo Script](PHASE17_DEMO_SCRIPT.md) · [Resume & Interview Notes](PHASE17_RESUME_AND_INTERVIEW.md)

## Preserved Historical Phase Reports
Reports under `PHASE7_*`–`PHASE10_*`, `PHASE12_*`–`PHASE13_*`, `PHASE17_*`–`PHASE19_*`, and `GEMINI_*` are kept for auditability and traceability of design decisions (including failed runs, precision bottlenecks, and the Phase 13 transition to Gemini-only). They are historical logs rather than current setup instructions; prefer the Core Engineering Docs above and the root `README.md` for current behavior.
