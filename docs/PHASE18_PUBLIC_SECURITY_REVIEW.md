# Phase 18 — Public Security Review

**Date:** 2026-12-25  
**Scope:** Security protections implemented prior to exposing ReviewX AI publicly.

---

## 1. Public-Exposure Protections Implemented in Phase 18
1. **Per-IP Sliding-Window Rate Limiter ([rate_limit.py](file:///c:/Users/diddi/OneDrive/Desktop/ReviewX-AI/backend/app/core/rate_limit.py)):**
   - Zero-dependency, thread-safe in-memory limiter (`RATE_LIMIT_PER_MINUTE=60` in prod, `120` dev; stricter `LLM_RATE_LIMIT_PER_MINUTE=10` in prod, `15` dev).
   - Returns clean `HTTP 429` with `Retry-After: 60`.
   - Health/readiness endpoints (`/api/health`, `/api/ready`, `/`) remain exempt so hosting health checks are never throttled.
2. **Public Live-LLM Quota Guard (`require_live_llm_access`):**
   - Controlled by `ENABLE_PUBLIC_LIVE_LLM` (defaults to **`false`** in `render.yaml` and `.env.production.example`!).
   - When disabled, anonymous live Gemini calls return **`HTTP 403`** unless the caller provides a matching `X-ReviewX-Key` header verified with constant-time `hmac.compare_digest()`.
   - **Deterministic sample demo (`use_llm=false`) ALWAYS remains open** with zero API key required.
3. **Previous Protections Confirmed Active:**
   - Zero code execution (`ast.parse()` only; generated tests `executed=False`).
   - ZIP path traversal, symlink, binary, null-byte, file-count, and uncompressed-size guards.
   - Regex secret redaction prior to Gemini egress + untrusted-data prompt delimiters.
   - Production startup guard rejecting `CORS_ORIGINS='*'` when `APP_ENV=production`.
   - HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`).
   - Sanitized HTTP 500 handler (no stack traces leaked).

## 2. Remaining Limitations (Documented Honestly)
- In-memory rate limiting resets on container restart and is per-process (add edge/CDN rate limiting such as Cloudflare/Render WAF for multi-worker deployments).
- No multi-tenant user accounts or RBAC (for a single-user/portfolio demo, keep `ENABLE_PUBLIC_LIVE_LLM=false` or share `PUBLIC_API_KEY` selectively with reviewers).
- Review history is shared across the workspace (do not submit private/proprietary code to a shared public demo instance).
- No independent third-party penetration test performed.
