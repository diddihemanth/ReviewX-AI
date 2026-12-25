# Resume Project Entry — ReviewX AI

## Project Title
**ReviewX AI — Repository-Aware Multi-Agent Code Review & Benchmarking Platform**

## One-Line Summary
Full-stack Python code review platform combining LEGB scope-aware AST static analysis, repository dependency/call-graph intelligence, multi-agent LLM review with adversarial verification, and reproducible BugsInPy benchmarking.

## Tech Stack
React 18, TypeScript, Vite, Tailwind CSS, React Flow, Python, FastAPI, Pydantic, SQLAlchemy 2.x, SQLite / PostgreSQL, GitHub Actions CI, Docker

## Resume Bullets (Copy-Ready, Strictly Factual)
- Engineered a full-stack code review platform (**React/TypeScript**, **FastAPI**, **SQLAlchemy**) uniting deterministic Python AST analysis, repository intelligence (symbol extraction, import resolution, call/dependency graphs, semantic retrieval), and a pluggable multi-agent LLM pipeline (Logic, Security, Performance, Test Generation, and Verification agents).
- Built a Python **LEGB lexical scope-aware static analyzer** separating confirmed defects, potential risks, and code-quality observations; evaluated against **26 authentic open-source BugsInPy bugs** across 5 repositories, eliminating **100% of undefined-identifier false positives (95 → 0)** and cutting total false positives by **48.7% (195 → 100)** without identifier allowlists.
- Designed a **reproducible benchmarking & ground-truth isolation engine** featuring unified-diff bug-fix extraction with ambiguity flagging, strict 1-to-1 matching (`line_window` and `function_level`), rule-level FP analytics, rejected-output preservation, SHA-256 prompt/config/result checksums, and downloadable `.zip` research packages.
- Hardened ingestion and CI with ZIP path-traversal/symlink/bomb defenses, secret redaction, prompt-injection framing, zero untrusted code execution, non-root Docker config, **72 automated pytest tests**, and GitHub Actions CI.

## Interview Talking Points
- **Synthetic vs. real-world gap:** Explain why the AST baseline scored `100%` precision on a synthetic 21-defect suite vs. `2.01%` on authentic BugsInPy commits — and how error analysis pinpointed missing closure/scope tracking as the root cause.
- **No silent mock fallbacks:** Explain why live LLM benchmarks enforce explicit `LIVE` / `MOCK` / `DETERMINISTIC` separation and refuse to substitute mock outputs when credentials are missing.
- **Strict isolation:** Describe how reviewer inputs (`load_reviewer_files`) stay decoupled from evaluator ground truth (`load_evaluator_defects`), fixed code, and patch diffs.
