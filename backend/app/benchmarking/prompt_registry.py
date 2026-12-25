"""Versioned prompt registry with SHA-256 checksums for controlled prompt ablation studies."""

import hashlib
from pathlib import Path
from typing import Dict, List


PROMPTS_DIR = Path(__file__).resolve().parents[1] / "agents" / "prompts"

PROMPT_METADATA: Dict[str, Dict[str, str]] = {
    "logic_review.txt": {
        "agent": "logic_reviewer",
        "version": "logic-v1.0",
        "purpose": "Specialized logic, branching, boundary, and contract review.",
    },
    "security_review.txt": {
        "agent": "security_reviewer",
        "version": "security-v1.0",
        "purpose": "Vulnerability, injection, auth/authz, and trust-boundary review.",
    },
    "performance_review.txt": {
        "agent": "performance_reviewer",
        "version": "performance-v1.0",
        "purpose": "Algorithmic complexity and scalability bottleneck review.",
    },
    "test_generation.txt": {
        "agent": "test_generation_agent",
        "version": "test-gen-v1.0",
        "purpose": "Syntax-checked regression and boundary test scaffold generation.",
    },
    "verification.txt": {
        "agent": "verification_agent",
        "version": "verification-v1.0",
        "purpose": "Adversarial challenge verifying candidate findings against source evidence.",
    },
}


def list_prompt_versions() -> List[Dict[str, object]]:
    """Return every versioned prompt with its deterministic SHA-256 checksum."""
    items: List[Dict[str, object]] = []
    if not PROMPTS_DIR.exists():
        return items

    for path in sorted(PROMPTS_DIR.glob("*.txt")):
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        meta = PROMPT_METADATA.get(path.name, {})
        items.append(
            {
                "filename": path.name,
                "agent": meta.get("agent", path.stem),
                "version": meta.get("version", f"{path.stem}-v1.0"),
                "purpose": meta.get("purpose", ""),
                "checksum_sha256": hashlib.sha256(raw).hexdigest(),
                "char_count": len(text),
                "estimated_tokens": max(1, len(text) // 4),
            }
        )
    return items


def compute_prompt_bundle_checksum() -> str:
    """Compute aggregate checksum over all versioned prompts for reproducibility."""
    h = hashlib.sha256()
    for item in list_prompt_versions():
        h.update(str(item["filename"]).encode("utf-8"))
        h.update(b":")
        h.update(str(item["checksum_sha256"]).encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()
