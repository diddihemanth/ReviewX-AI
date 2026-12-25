"""Tests for LLM JSON response validation, provider fallback, and pipeline integration."""

from app.services.llm_service import (
    LLMProvider,
    format_files_for_prompt,
    get_llm_provider,
    run_llm_review,
    validate_llm_json,
)
from app.services.review_service import execute_review_pipeline
from app.utils.file_handler import ExtractedFile
import pytest


class _StubProvider(LLMProvider):
    provider_name = "stub"

    def __init__(self, settings, response_text: str = "", should_fail: bool = False):
        super().__init__(settings)
        self._response_text = response_text
        self._should_fail = should_fail

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def model_name(self) -> str:
        return "stub-model"

    def generate_review_json(self, prompt: str) -> str:
        if self._should_fail:
            raise ValueError("Provider failure simulation")
        return self._response_text


def test_validate_llm_json_strips_fences_and_skips_bad_item():
    raw = """```json
{
  "summary": "Found one critical logic defect.",
  "findings": [
    {
      "title": "Off-by-one loop bound",
      "explanation": "Loop skips the last valid sliding window.",
      "severity": "Medium",
      "category": "Logic Error",
      "file_path": "app/data_processor.py",
      "line_start": 17,
      "line_end": 17,
      "why_problematic": "Final window sum is missing.",
      "suggested_fix": "Use range(len(values) - window_size + 1).",
      "confidence": 0.91,
      "verification_status": "verified"
    },
    {"title": "bad"}
  ]
}
```"""
    parsed = validate_llm_json(raw)
    assert parsed.summary == "Found one critical logic defect."
    assert len(parsed.findings) == 1
    assert parsed.findings[0].title == "Off-by-one loop bound"


def test_validate_llm_json_rejects_non_json():
    with pytest.raises(ValueError):
        validate_llm_json("Sorry, I cannot comply with that request.")


def test_provider_factory_returns_gemini_and_rejects_removed_providers(test_settings):
    provider = get_llm_provider(test_settings.model_copy(update={"llm_provider": "gemini"}))
    assert provider.provider_name == "gemini"
    for removed in ("openai", "anthropic", "local"):
        with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
            get_llm_provider(test_settings.model_copy(update={"llm_provider": removed}))


def test_llm_review_gracefully_falls_back_when_unconfigured(test_settings):
    f = ExtractedFile(path="a.py", content="x = 1\n", size_bytes=6, line_count=1)
    resp, used, provider, _model, warnings, _redactions = run_llm_review([f], test_settings)
    assert resp is None
    assert used is False
    assert provider == "gemini"
    assert any("not configured" in w for w in warnings)


def test_llm_review_handles_malformed_response_gracefully(test_settings):
    f = ExtractedFile(path="a.py", content="x = 1\n", size_bytes=6, line_count=1)
    stub = _StubProvider(test_settings, response_text="not valid json at all")
    resp, used, _provider, _model, warnings, _redactions = run_llm_review(
        [f], test_settings, provider_override=stub
    )
    assert resp is None
    assert used is False
    assert any("failed" in w for w in warnings)


def test_pipeline_merges_ast_and_stub_llm_findings(test_settings, db_session):
    code = "def f(a):\n    return eval(a)\n"
    f = ExtractedFile(path="demo.py", content=code, size_bytes=len(code), line_count=2)
    stub_json = """{
      "summary": "Critical eval usage and missing validation.",
      "findings": [
        {
          "title": "Unsafe eval execution",
          "explanation": "eval executes arbitrary code passed via parameter a.",
          "severity": "Critical",
          "category": "Unsafe Input Handling",
          "file_path": "demo.py",
          "line_start": 2,
          "line_end": 2,
          "why_problematic": "Remote code execution.",
          "suggested_fix": "Use ast.literal_eval or json.loads.",
          "confidence": 0.96,
          "verification_status": "verified"
        }
      ]
    }"""
    report = execute_review_pipeline(
        db=db_session,
        files=[f],
        submission_type="code",
        project_name="Stub Merge Test",
        settings=test_settings,
        provider_override=_StubProvider(test_settings, response_text=stub_json),
    )
    assert report.llm_used is True
    assert report.total_findings >= 1
    assert report.metrics["pipeline_breakdown"]["deduplicated_count"] >= 1


def test_prompt_redacts_secrets():
    f = ExtractedFile(
        path="cfg.py",
        content='api_key = "my-secret-token-value-123"\n',
        size_bytes=38,
        line_count=1,
    )
    prompt, redactions, warnings = format_files_for_prompt([f])
    assert redactions == 1
    assert "my-secret-token-value-123" not in prompt
    assert any("Redacted 1" in w for w in warnings)
