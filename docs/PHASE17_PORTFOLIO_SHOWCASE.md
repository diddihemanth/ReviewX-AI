# Phase 17 — Portfolio Showcase Summary

**Tagline:** *ReviewX AI is a full-stack intelligent code review platform that combines static analysis, Gemini-powered reasoning, repository context, multi-agent verification, and reproducible benchmarking to identify and explain potential software defects.*

## Highlights
- **Real Full-Stack Engineering:** React 18 + TypeScript + Vite + Tailwind CSS frontend paired with FastAPI + Pydantic v2 + SQLAlchemy 2.x backend (SQLite dev, PostgreSQL ready).
- **Gemini Structured Output:** Uses Google Gemini (`gemini-3.5-flash-lite`) with strict `responseSchema` (eliminating malformed JSON: `4 → 0` on BugsInPy), bounded retries, and zero silent mock fallback.
- **Repository Intelligence:** AST symbol extraction, import resolution, interactive React Flow dependency graph, call graph, semantic search, and target-function-scoped cross-file context.
- **Multi-Agent Review & Reason-First Verification:** Logic, Security, Performance, Test Generation, and Verification agents supporting `hard_reject`, `soft_downgrade`, and `calibrated` policies—fixing an autoregressive contradiction where verdicts preceded reasoning.
- **Honest Empirical Benchmarking:** Evaluated on **26 authentic BugsInPy bugs** across 5 Python repositories with strict ground-truth isolation, 1-to-1 matching, and preserved history (`321` experiments, `577` scorecards).

## Measured BugsInPy Highlights (`p16_r1`, 78/78 Completed)
- **Strict `line_window ±2`:** Static AST `F1 = 0.0247` → Multi-Agent + Hard Reject **`F1 = 0.1573`** (`P = 0.1892`, `R = 0.1346`, **6.4× Static AST**); Calibrated **`R = 0.1538`** (`0` valid GT rejections).
- **Function-Level (`function_level`):** Multi-Agent + Calibrated **`F1 = 0.2720`** (`TP = 17`, `P = 0.2500`, `R = 0.2982`).

## Explicit Non-Claims
No enterprise adoption, no customer usage, no guaranteed bug detection, no autonomous remediation, Python-only deep AST analysis, and no public hosted URL yet (deployment configs prepared).
