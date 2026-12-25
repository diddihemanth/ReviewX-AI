# Phase 19 — Cleanup Baseline

**Date:** 2026-12-25  
**Project Root:** `C:\Users\diddi\OneDrive\Desktop\ReviewX-AI`  
**Git Initialized:** `False` (no `.git/` directory present yet)  
**External Backup Created:** `C:\Users\diddi\.gemini\antigravity\brain\124d2b94-58bb-4c8f-9c84-403806d93bdf\scratch\phase19_backup\`
- Database backup: `reviewx.db.bak` (`61.28 MB`)
- Source backup: `backend/app`, `backend/tests`, `backend/benchmarks`, `frontend/src`

## Baseline Metrics
- **Backend pytest:** `109 passed` (`107` + `2` fixed test fixture references in Phase 18)
- **Frontend production build:** `1631 modules`, `dist/assets/index-DV0Tfosq.js 488.77 kB`
- **Browser QA:** `9 / 9` pages PASS (`0` console errors, `0` HTTP >= 400)
- **Source files scanned:** `76` `backend/app/*.py`, `23` `backend/tests/*.py`, `5` `backend/benchmarks/*.py`, `28` `frontend/src/*` (`57` Markdown docs + `README.md`)
- **Database record counts (`backend/reviewx.db`):**
  - `datasets`: `27`
  - `experiments`: `321`
  - `experiment_runs`: `628`
  - `reviewer_scorecards`: `577`
  - `reviews`: `318`
  - `repositories`: `307`
- **Backend packages (`backend/requirements.txt`):** `11`
- **Frontend packages (`frontend/package.json`):** `4` dependencies, `8` devDependencies
- **Static analysis tools installed:** Python AST (`ast` stdlib), `pytest`, TypeScript `tsc 5.9.3` (`ruff`, `pyflakes`, `vulture`, `mypy` not installed locally).
