# Two-Minute Demo Walkthrough

This guide walks a recruiter or engineer through ReviewX AI's key capabilities in ~2 minutes.

## 1. Launch Locally
Start the FastAPI backend (`:8000`) and Vite frontend (`:5173`) per [docs/SETUP.md](SETUP.md). Open `http://127.0.0.1:5173`.

## 2. Run the Sample Buggy Project (Dashboard)
1. Click **Review Sample Project** on the Dashboard.
2. The backend statically analyzes the 7-module Python sample project (excluding `ground_truth.json` from the reviewer input) and opens **Review Results**.

## 3. Inspect Review Results
- Show **Health Score**, **Severity Distribution**, and **Finding Cards** with source evidence, why it is problematic, and suggested fixes.
- Filter by severity, category, file, or **Cross-file only**.
- Click any finding to jump to the highlighted line inside the **CodeViewer** (with one-click **Copy**).

## 4. Explore Repository Intelligence
1. Open **Repository Intelligence** and index the sample project.
2. Inspect the interactive **Dependency Graph** (React Flow), **Call Graph Explorer** (callers/callees), and **Semantic Code Search**.
3. Run a cross-file review to see how `payment_service.py` ↔ `auth.py` contract defects are caught.

## 5. Multi-Agent Review & Benchmarking
1. Open **Multi-Agent Review** to inspect Logic, Security, Performance, Test Generation, and Verification agent roles and sequential/parallel execution.
2. Open **Benchmarking & Research**:
   - Inspect **Live Provider Readiness** (honestly shows `missing_credentials` without fake mock fallback).
   - Compare immutable **Phase 7** vs. **Phase 8** BugsInPy experiments (`AST-UNDEFINED-NAME` dropped from `95` FPs → `0` FPs via pure Python LEGB scope analysis).
   - Preview a unified diff in **Datasets & Prompts → Patch GT Previewer** to see automatic `ambiguous` flagging on pure-addition hunks.
   - Download a reproducible **Research Package (`.zip`)** containing CSV/JSON results, error analysis, agent contributions, and an honest draft paper.
