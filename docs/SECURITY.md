# Security Model & Known Limitations

> ReviewX AI implements practical application-security controls for untrusted source uploads and LLM interactions. This document does not constitute a formal security certification.

## Controls Implemented
1. **Never executes uploaded code:** AST parsing (`ast.parse`), repository indexing, unified-diff parsing, and BugsInPy snapshot importing are strictly static. Scripts such as `setup.sh` or `run_test.sh` are never run.
2. **Upload & ZIP hardening (`backend/app/utils/file_handler.py`):**
   - Rejects non-`.py`, empty, binary, and oversized files (`MAX_UPLOAD_SIZE_MB=10`).
   - Blocks ZIP path traversal (`..`, absolute paths), symlinks, and excessive uncompressed size (`MAX_ZIP_FILES=100`, `MAX_ZIP_UNCOMPRESSED_MB=25`).
   - Automatically strips `ground_truth.json` from reviewer ingestion.
3. **Secret protection (`backend/app/core/security.py`):**
   - Redacts API keys/token literals from source snippets before transmitting prompts to external LLM providers.
   - Never returns raw `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY` values via `/api/settings/status`, `/api/health`, `/api/benchmark/live-readiness`, or logs.
4. **Prompt-injection boundaries:**
   - System instructions explicitly frame all source code, comments, and docstrings as untrusted data.
   - Output is validated strictly against Pydantic schemas and actual source file paths/line bounds before acceptance.
5. **Ground-truth isolation:**
   - Reviewer pipelines read strictly from `load_reviewer_files()`. Evaluator ground truth (`load_evaluator_defects()`) is loaded only post-review.
6. **Database & API safety:**
   - Parameterized SQLAlchemy ORM queries throughout.
   - Global exception handler masks internal stack traces in HTTP 500 JSON responses.
   - Production `Dockerfile` runs as non-root `appuser`.

## Known Limitations
- Python-only deep AST and repository intelligence.
- Automated regex secret redaction can miss custom/obfuscated secret formats.
- No multi-tenant user authentication or RBAC yet (single-workspace developer tool).
- Live LLM outputs remain subject to provider-side nondeterminism and data-retention policies; review your provider's terms before submitting proprietary code.
