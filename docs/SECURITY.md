# Security Model & Known Limitations

> ReviewX AI implements practical application-security controls for untrusted source uploads and LLM interactions. This document is an engineering self-assessment, **not** a formal penetration test or security certification.

## Controls Implemented
1. **Never executes submitted code:** AST parsing (`ast.parse()`), repository indexing, unified-diff parsing, and benchmark snapshot loading are strictly static. Generated test scaffolds always record `executed=False`.
2. **Upload & ZIP hardening (`backend/app/utils/file_handler.py`):**
   - Rejects non-`.py`, empty, binary, null-byte, and oversized files (`MAX_UPLOAD_SIZE_MB=10`).
   - Blocks ZIP path traversal (`..`, absolute paths, drive letters), symlinks, and oversized archives (`MAX_ZIP_FILES=100`, `MAX_ZIP_UNCOMPRESSED_MB=25`).
   - Strips `ground_truth.json` from reviewer ingestion automatically.
3. **Secret protection (`backend/app/core/security.py`):**
   - Redacts API keys, tokens, private-key blocks, and generic secret assignments from snippets before outbound Gemini requests.
   - Never returns raw `GEMINI_API_KEY` or `PUBLIC_API_KEY` values through API responses, logs, or frontend bundles.
4. **Prompt-injection boundaries:**
   - Frames source code, comments, and docstrings strictly as untrusted data.
   - Validates LLM output strictly against Pydantic schemas (`responseSchema`) and real source paths/line bounds.
5. **Access & abuse controls (`backend/app/core/rate_limit.py`, `backend/app/main.py`):**
   - In-memory per-IP sliding-window rate limiting (`RATE_LIMIT_PER_MINUTE`, `LLM_RATE_LIMIT_PER_MINUTE`; exempts `/`, `/api/health`, `/api/ready`).
   - `ENABLE_PUBLIC_LIVE_LLM=false` denies anonymous live Gemini calls with `HTTP 403` unless a matching `X-ReviewX-Key` header is supplied.
   - Wildcard `CORS_ORIGINS='*'` is rejected at startup when `APP_ENV=production`; origins are normalized to strip trailing slashes and duplicates.
   - HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`).
6. **Database & container safety:** Parameterized SQLAlchemy ORM queries, generic HTTP 500 handler masking stack traces, and non-root `appuser` in `backend/Dockerfile`.

## Known Limitations
- Deep AST and repository intelligence support **Python** only.
- Regex secret redaction can miss custom or obfuscated secret formats.
- Single-workspace tool with no multi-tenant authentication or RBAC (rate limiting is not authentication and resets on server restart).
- Review third-party provider data-retention policies before submitting proprietary code to Gemini.
