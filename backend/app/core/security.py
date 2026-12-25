"""Security utilities: secret redaction and safe prompt-boundary helpers."""

import re
from typing import List, Tuple


_SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    (
        "generic_assignment",
        re.compile(
            r"(?i)\b(api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token)\s*=\s*(['\"])([^'\"]{8,})\2"
        ),
    ),
]


def redact_secrets(source: str) -> Tuple[str, int]:
    """Redact apparent hardcoded secrets before sending code to external LLMs.

    Returns (redacted_source, count_of_redactions).
    """
    redacted = source
    total_redactions = 0

    for name, pattern in _SECRET_PATTERNS:
        if name == "generic_assignment":
            def _replace_assign(match: re.Match[str]) -> str:
                nonlocal total_redactions
                value = match.group(3)
                if "REDACTED" in value or value.startswith("$"):
                    return match.group(0)
                total_redactions += 1
                return f"{match.group(1)} = {match.group(2)}<REDACTED_SECRET>{match.group(2)}"

            redacted = pattern.sub(_replace_assign, redacted)
        else:
            redacted, count = pattern.subn(f"<REDACTED_{name.upper()}>", redacted)
            total_redactions += count

    return redacted, total_redactions


def sanitize_identifier(value: str, fallback: str = "untitled") -> str:
    """Restrict user-supplied project names to safe printable characters."""
    cleaned = re.sub(r"[^A-Za-z0-9._\-\s]", "", value or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:100] if cleaned else fallback
