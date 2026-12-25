"""Phase 13 regression tests verifying Gemini-only cleanup and historical data readability."""

from datetime import datetime, timezone
import json

import pytest

from app.models.review import Review
from app.services.llm_service import build_provider_for_agent


def test_removed_providers_are_rejected(test_settings):
    for removed in ("openai", "gpt", "anthropic", "local"):
        with pytest.raises(ValueError):
            build_provider_for_agent(test_settings, provider_name=removed)


def test_settings_status_exposes_gemini_only_without_keys(client):
    res = client.get("/api/settings/status")
    assert res.status_code == 200
    body = res.json()
    ids = [p["id"] for p in body["providers"]]
    assert ids == ["gemini"]
    assert "gemini_api_key" not in body
    assert "openai_api_key" not in body


def test_extract_json_payload_preserves_embedded_code_fences():
    from app.services.llm_service import extract_json_payload, validate_llm_json

    raw = json.dumps(
        {
            "summary": "Potential ZeroDivisionError",
            "findings": [
                {
                    "title": "Division by zero on empty list",
                    "explanation": "len(nums) is 0 when nums is empty.",
                    "severity": "High",
                    "category": "Runtime Exception",
                    "file_path": "phase13_check.py",
                    "line_start": 2,
                    "line_end": 2,
                    "code_snippet": "return sum(nums) / len(nums)",
                    "why_problematic": "Raises ZeroDivisionError on empty input.",
                    "suggested_fix": "Guard empty input:\n```python\nif not nums:\n    return 0.0\n```",
                    "confidence": 0.95,
                    "verification_status": "verified",
                }
            ],
        }
    )
    assert extract_json_payload(raw)["summary"] == "Potential ZeroDivisionError"
    validated = validate_llm_json(raw)
    assert len(validated.findings) == 1
    assert "```python" in validated.findings[0].suggested_fix

    # Outer ```json ... ``` fence containing embedded ```python ... ``` should also work
    fenced = f"```json\n{raw}\n```"
    assert len(validate_llm_json(fenced).findings) == 1


def test_historical_dual_provider_review_remains_readable(client, db_session):
    """Historical reviews with metrics.provider_comparison must load cleanly without crash."""
    db_session.add(
        Review(
            id="rev-legacy-dual",
            submission_type="code",
            project_name="Legacy Dual Provider Review",
            created_at=datetime.now(timezone.utc),
            source_code_hash="abc123",
            status="completed",
            duration_ms=2500,
            total_findings=1,
            critical_count=0,
            high_count=1,
            medium_count=0,
            low_count=0,
            health_score=80.0,
            files_analyzed=1,
            lines_analyzed=10,
            llm_provider="gemini",
            llm_model="gemini-3.5-flash-lite",
            llm_used=1,
            semgrep_used=0,
            summary_text="Historical review with legacy provider_comparison metadata.",
            findings_json=[
                {
                    "id": "RX-001",
                    "title": "Legacy finding",
                    "explanation": "Preserved from dual-provider run.",
                    "severity": "High",
                    "category": "Runtime Exception",
                    "file_path": "app.py",
                    "line_start": 1,
                    "line_end": 1,
                    "code_snippet": "x = 1 / 0",
                    "why_problematic": "Division by zero.",
                    "suggested_fix": "Fix divisor.",
                    "confidence": 0.9,
                    "verification_status": "verified",
                    "source": "merged",
                    "sources": ["gemini", "openai"],
                }
            ],
            metrics_json={
                "complexity_metrics": [],
                "category_counts": {"Runtime Exception": 1},
                "file_counts": {"app.py": 1},
                "provider_comparison": {
                    "selected_providers": ["gemini", "openai"],
                    "succeeded_count": 1,
                    "failed_count": 1,
                    "provider_runs": [],
                },
            },
            source_files_json=[{"path": "app.py", "content": "x = 1 / 0\n", "line_count": 1}],
            warnings_json=["Legacy warning preserved."],
        )
    )
    db_session.commit()

    resp = client.get("/api/reviews/rev-legacy-dual")
    assert resp.status_code == 200
    data = resp.json()
    assert data["review_id"] == "rev-legacy-dual"
    assert data["metrics"]["provider_comparison"]["selected_providers"] == ["gemini", "openai"]
    assert data["findings"][0]["sources"] == ["gemini", "openai"]
