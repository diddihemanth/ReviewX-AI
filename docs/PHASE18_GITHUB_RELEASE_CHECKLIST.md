# Phase 18 — GitHub Release Checklist

**Proposed Repository Name:** `ReviewX-AI`  
**Proposed Description:** *Full-stack Python code review platform combining LEGB AST static analysis, Google Gemini structured reasoning, repository context, multi-agent verification, and real-world BugsInPy benchmarking.*  
**Suggested Topics:** `code-review` · `fastapi` · `react` · `typescript` · `gemini` · `static-analysis` · `python-ast` · `multi-agent` · `benchmarking` · `bugsinpy` · `sqlalchemy` · `tailwindcss`

---

## Pre-Publish Verification
- [x] Zero hardcoded secrets found in project files (`0` hits)
- [x] `.env`, `backend/.env`, `*.env` excluded via `.gitignore` (keeping `*.example`)
- [x] `backend/reviewx.db` (`61.28 MB`) and `frontend/dist/` excluded via `.gitignore`
- [x] `20 / 20` local links in `README.md` verified valid
- [x] Historical benchmark reports preserved in `docs/`
- [x] Sample project and deterministic demo preserved (`sample_project/`)
- [ ] **User Decision Required — License:** Choose one before publishing:
  - **MIT License** (recommended for portfolio projects — simple, permissive, widely recognized)
  - **Apache 2.0 License** (permissive with explicit patent grant)
  - **All Rights Reserved / No License** (viewable portfolio only, no reuse rights granted)
  *(Note: Third-party benchmark datasets like BugsInPy retain their own upstream licenses and are excluded via `.gitignore`.)*
- [ ] **User Authorization Required — Git Init, Commit & Push:**
  ```powershell
  git init -b main
  git status   # confirm .env and *.db are NOT listed
  git add .
  git commit -m "Release ReviewX AI v1.0.0"
  git remote add origin https://github.com/<your-username>/ReviewX-AI.git
  git push -u origin main
  ```
- [ ] **Optional Tag (after approval):** `git tag -a v1.0.0 -m "ReviewX AI v1.0.0" && git push origin v1.0.0`
