"""Lightweight, zero-dependency per-IP rate limiting and public live-LLM access guard."""

from collections import defaultdict, deque
import hmac
import threading
import time
from typing import Deque, Dict

from fastapi import HTTPException, Request, status

from app.core.config import Settings


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP + bucket."""

    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: float = 60.0) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def client_ip(request: Request) -> str:
    """Extract client IP safely (respecting first forwarded hop if present)."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def require_live_llm_access(request: Request, settings: Settings, use_llm: bool) -> None:
    """Protect live Gemini API quota on public deployments.

    - Deterministic requests (use_llm=False) are ALWAYS allowed without credentials.
    - When enable_public_live_llm=False (safe default), a valid X-ReviewX-Key matching
      PUBLIC_API_KEY is required; otherwise HTTP 403 is returned.
    - When enable_public_live_llm=True (explicit local dev opt-in), live calls proceed
      subject to per-IP rate limiting.
    """
    if not use_llm:
        return

    if not settings.enable_public_live_llm:
        configured_key = (settings.public_api_key or "").strip()
        provided_key = request.headers.get("x-reviewx-key", "").strip()
        if not configured_key or not hmac.compare_digest(provided_key, configured_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Live Gemini review is restricted on this public deployment to protect API quota. "
                    "Use the deterministic demo (use_llm=false) or supply a valid X-ReviewX-Key header."
                ),
            )

    ip = client_ip(request)
    if not rate_limiter.allow(f"llm:{ip}", settings.llm_rate_limit_per_minute):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Live AI review rate limit exceeded. Please wait a minute and retry.",
            headers={"Retry-After": "60"},
        )
