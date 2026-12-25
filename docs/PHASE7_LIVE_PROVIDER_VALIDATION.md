# Phase 7 — Live Provider Validation Record

**Timestamp (local):** `2026-12-22T12:45+05:30`  
**Endpoint Checked:** `GET /api/benchmark/live-readiness?provider=gemini`  
**Environment File (`.env`):** `NOT PRESENT`

---

## 1. Credential & Endpoint Audit

| Provider | Env Var / Setting | Present / Reachable | Status | Notes |
| --- | --- | --- | --- | --- |
| **Gemini** (preferred) | `GEMINI_API_KEY` | `False` | `missing_credentials` | Default model `gemini-2.5-flash` configured in `backend/app/core/config.py`. |
| **OpenAI** | `OPENAI_API_KEY` | `False` | `missing_credentials` | Supported via existing adapter; key unset. |
| **Anthropic** | `ANTHROPIC_API_KEY` | `False` | `missing_credentials` | Supported via existing adapter; key unset. |
| **Local OpenAI-compatible** | `LOCAL_LLM_BASE_URL` / port `11434` | `False` (env unset, port closed) | `unreachable` | No Ollama / vLLM server listening on `127.0.0.1:11434`. |

### Exact `GET /api/benchmark/live-readiness?provider=gemini` Response

```json
{
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "credentials_present": false,
  "connectivity_checked": false,
  "reachable": false,
  "ready_for_live": false,
  "status": "missing_credentials",
  "message": "Credentials for provider 'gemini' are not configured in .env. Live experiments require valid credentials and will NOT silently fall back to mock."
}
```

## 2. Live Inference Execution Policy

- **Secrets leaked:** None (`0` keys present or logged).
- **Mock fallback:** **Strictly disabled** (`use_mock_when_unconfigured=False`).
- **Live configurations (B–F):** **STOPPED / BLOCKED** until valid credentials are supplied in `.env`.
- **Connectivity probe:** Not executed because credentials are missing.
- **How to unblock immediately:**
  1. Create `.env` from `.env.example` and set `GEMINI_API_KEY=<your_key>` (or `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`, or start a local Ollama/vLLM server at `http://localhost:11434/v1`).
  2. Call `GET /api/benchmark/live-readiness?provider=gemini&probe=true` and confirm `"status": "ready"`.
  3. Re-run the pilot (5 bugs) and main experiment (all clean-anchor BugsInPy bugs) with `use_mock_when_unconfigured=False`.
