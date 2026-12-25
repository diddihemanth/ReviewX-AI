# Phase 17 — Security Audit

**Date:** 2026-12-25  
**Scope:** Application-level security review of ReviewX AI. *(Note: this is an engineering self-audit, **not** an independent professional penetration test.)*

---

## 1. Threat Model & Trust Boundaries
- **Untrusted Source Submissions:** Pasted code, uploaded `.py` files, and ZIP archives are treated purely as static data (parsed with `ast.parse`, **never** imported, exec'd, or executed).
- **Prompt-Injection Surface:** Source code comments/strings could contain adversarial directives targeting Gemini. Mitigated via untrusted-data framing and strict delimiter blocks (`<<<FILE ...>>>`, `<<<CONTEXT ...>>>`).
- **External Provider Boundary:** Gemini API calls redact apparent secrets (`AIza...`, `sk-...`, `AKIA...`, `ghp_...`, private keys, generic `password=`/`api_key=` assignments) prior to egress.
- **Browser / API Boundary:** No API keys or `.env` values are ever returned in HTTP responses, logs, diagnostics, or frontend bundles.

---

## 2. Vulnerabilities & Controls Checked

| Control Area | Status | Notes |
| --- | --- | --- |
| Code execution prevention | Verified | Uses `ast.parse()` only; generated tests always have `executed=False` |
| ZIP path traversal / Zip Slip | Verified | `normalize_relative_path()` blocks `..`, absolute paths, drive letters, null bytes |
| Symlinks & binary payloads | Verified | Symlink entries skipped; null bytes and invalid UTF-8 rejected |
| Upload & ZIP-bomb limits | Verified | Enforces `MAX_UPLOAD_SIZE_MB`, `MAX_ZIP_FILES`, `MAX_ZIP_UNCOMPRESSED_MB`, `MAX_FILE_CHARS` |
| SQLAlchemy query safety | Verified | Uses ORM parameterized queries; additive migrations use static allowlisted SQL strings |
| Secret redaction & key hygiene | Verified | `redact_secrets()`, `.gitignore` now blocks `backend/.env` and `*.env`, `.dockerignore` blocks `.env` & `*.db` |
| CORS hardening | Hardened (P17) | Startup validator rejects `CORS_ORIGINS='*'` when `APP_ENV=production` |
| HTTP security headers | Added (P17) | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` |
| Error response sanitization | Verified | Global exception handler logs internally and returns generic HTTP 500 JSON without stack traces |
| Non-root container | Verified | `backend/Dockerfile` runs as unprivileged `appuser` with health check |

---

## 3. Remaining Risks & Manual Deployment Requirements
1. **No Authentication / RBAC:** Designed as a single-workspace developer tool; place behind reverse-proxy auth / SSO / VPN before exposing to the public internet.
2. **No Built-In HTTP Rate Limiting:** Add platform/edge rate limiting (Cloudflare, Render WAF, nginx) to prevent abuse and protect Gemini API quota.
3. **Semgrep Optional:** When enabled in production, restrict Semgrep execution to isolated temp files with timeout (`SEMGREP_TIMEOUT_SECONDS`).
4. **TLS Termination:** Ensure HTTPS is enforced on both Render and Vercel origins.
5. **Regular Key Rotation:** Rotate `GEMINI_API_KEY` if ever exposed and monitor quota/spend in Google AI Studio.
