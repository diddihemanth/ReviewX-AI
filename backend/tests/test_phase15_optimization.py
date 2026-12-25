"""Phase 15 tests: Gemini structured output, % formatting AST fix, function-scoped context, verifier."""

import json
import httpx
import pytest

from app.agents.base_agent import AgentContextBundle
from app.agents.schemas import AgentSeverity, CandidateAgentFinding
from app.agents.verification_agent import VerificationAgent
from app.analyzers.ast_analyzer import analyze_file_ast
from app.repository_intelligence.intelligence_service import analyze_and_index_repository
from app.repository_intelligence.repository_context import build_repository_context
from app.schemas.finding import LLMFindingPayload
from app.services.finding_normalizer import normalize_llm_findings
from app.services.llm_service import (
    GeminiProvider,
    ProviderCallResult,
    REVIEW_RESPONSE_SCHEMA,
    extract_json_payload,
    invoke_structured_review,
    validate_llm_json,
)
from app.utils.file_handler import ExtractedFile


def _ef(path: str, code: str) -> ExtractedFile:
    return ExtractedFile(path=path, content=code, size_bytes=len(code), line_count=len(code.splitlines()))


def test_gemini_provider_sends_response_schema(test_settings, monkeypatch):
    cfg = test_settings.model_copy(update={"gemini_api_key": "AIzaSySCHEMA123456789"})
    prov = GeminiProvider(cfg)
    captured = {}

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["body"] = json
            req = httpx.Request("POST", url)
            return httpx.Response(
                200,
                request=req,
                json={
                    "candidates": [{"content": {"parts": [{"text": '{"summary":"ok","findings":[]}'}]}}],
                    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5, "totalTokenCount": 15},
                },
            )

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    res = prov.generate_json_with_metadata("Review this", response_schema=REVIEW_RESPONSE_SCHEMA)
    assert captured["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert captured["body"]["generationConfig"]["responseSchema"] == REVIEW_RESPONSE_SCHEMA
    assert res.usage_is_actual is True and res.total_tokens == 15


def test_structured_json_edge_cases():
    valid = json.dumps(
        {
            "summary": "Found bug",
            "findings": [
                {
                    "title": "Off by one",
                    "explanation": "Loop stops early.",
                    "severity": "High",
                    "category": "Logic Error",
                    "file_path": "a.py",
                    "line_start": 3,
                    "why_problematic": "Misses last item.",
                    "suggested_fix": "Use:\n```python\nfor i in range(n + 1):\n    pass\n```",
                    "confidence": 0.9,
                    "verification_status": "verified",
                }
            ],
        }
    )
    assert len(validate_llm_json(valid).findings) == 1
    assert len(validate_llm_json(f"```json\n{valid}\n```").findings) == 1
    assert "```python" in validate_llm_json(valid).findings[0].suggested_fix

    # Missing required fields / invalid confidence dropped safely during schema validation
    bad_entry = json.dumps(
        {
            "summary": "Bad entries",
            "findings": [
                {"title": "Incomplete"},
                {
                    "title": "Bad conf",
                    "explanation": "Confidence out of range.",
                    "severity": "High",
                    "category": "Logic Error",
                    "file_path": "a.py",
                    "line_start": 1,
                    "why_problematic": "Nope",
                    "suggested_fix": "Fix",
                    "confidence": 1.8,
                },
            ],
        }
    )
    assert validate_llm_json(bad_entry).findings == []

    # Empty & truncated JSON raise ValueError
    with pytest.raises(ValueError):
        extract_json_payload("")
    with pytest.raises(ValueError):
        extract_json_payload('{"summary": "trunc", "findings": [')


def test_normalizer_rejects_invalid_path_and_line():
    source_map = {"app/a.py": "x = 1\ny = 2\n"}
    payloads = [
        LLMFindingPayload(
            title="Ghost file", explanation="Missing path.", severity="High", category="Logic Error",
            file_path="app/nope.py", line_start=1, why_problematic="bad", suggested_fix="fix", confidence=0.8,
        ),
        LLMFindingPayload(
            title="Out of bounds", explanation="Line too large.", severity="High", category="Logic Error",
            file_path="app/a.py", line_start=99, why_problematic="bad", suggested_fix="fix", confidence=0.8,
        ),
    ]
    out, warns = normalize_llm_findings(payloads, source_map)
    assert out == []
    assert len(warns) == 2


def test_invoke_structured_review_retries_malformed_once_and_exhausts():
    class _Stub:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"

        def __init__(self, responses):
            self._responses = list(responses)
            self.calls = 0

        def generate_json_with_metadata(self, prompt, system_instruction=None, response_schema=None):
            self.calls += 1
            txt = self._responses.pop(0)
            return ProviderCallResult(text=txt, prompt_tokens=10, completion_tokens=5, total_tokens=15, usage_is_actual=True)

    # Recovers on 2nd call
    ok_stub = _Stub(['{"summary":"broken"', '{"summary":"ok","findings":[]}'])
    res, parsed = invoke_structured_review(ok_stub, "p", response_schema=REVIEW_RESPONSE_SCHEMA, max_json_retries=1)
    assert ok_stub.calls == 2
    assert res.retry_count == 1
    assert res.response_status == "recovered_after_retry"
    assert parsed.findings == []

    # Exhausts after 2 attempts (1 initial + 1 json retry)
    bad_stub = _Stub(['{"broken"', '{"still_broken"'])
    with pytest.raises(ValueError):
        invoke_structured_review(bad_stub, "p", response_schema=REVIEW_RESPONSE_SCHEMA, max_json_retries=1)
    assert bad_stub.calls == 2


def test_ast_percent_string_formatting_not_flagged_as_div_by_zero():
    code = (
        "def fmt(name, count):\n"
        "    a = 'hello %s' % name\n"
        "    b = b'val=%d' % count\n"
        "    return a, b\n"
        "def mod_num(x, y):\n"
        "    return x % y\n"
    )
    findings = analyze_file_ast(_ef("app/fmt.py", code)).findings
    div_findings = [f for f in findings if f.rule_id and f.rule_id.startswith("AST-DIV-BY-ZERO")]
    # Only the true numeric modulo `x % y` on line 6 should be flagged!
    assert len(div_findings) == 1
    assert div_findings[0].line_start == 6


def test_function_scoped_context_preserves_target_and_imports(db_session, test_settings):
    filler = "\n".join(f"def helper_{i}(x):\n    return x + {i}\n" for i in range(40))
    code = (
        "import os\n"
        "from pathlib import Path\n\n"
        f"{filler}\n"
        "def critical_target(val):\n"
        "    return Path(val) / os.getenv('SUB', 'x')\n"
    )
    repo = analyze_and_index_repository(
        db=db_session, files=[_ef("pkg/mod.py", code)], name="ctx-test", source_type="benchmark", settings=test_settings
    )
    built = build_repository_context(
        db=db_session,
        repository_id=repo.repository_id,
        settings=test_settings,
        target_files=["pkg/mod.py"],
        target_function="critical_target",
        max_context_chars=1200,
    )
    assert built.report.target_function == "critical_target"
    assert any(it.symbol_name == "critical_target" for it in built.report.items)
    assert "<<<IMPORTS file=\"pkg/mod.py\">>>" in built.prompt_context_text
    assert built.report.included_imports
    assert built.report.completeness_status == "partial"
    assert built.report.truncation_warning is not None


def test_verifier_short_circuits_ast_complexity_deterministically(test_settings):
    agent = VerificationAgent(test_settings)
    cand = CandidateAgentFinding(
        finding_id="ST-1",
        agent_name="static_analysis",
        category="Code Quality",
        title="High cyclomatic complexity",
        description="Function has complexity 15.",
        file_path="a.py",
        line_start=1,
        line_end=10,
        severity=AgentSeverity.MEDIUM,
        confidence=0.6,
        evidence="def f(): pass",
        rule_id="AST-COMPLEXITY",
    )
    bundle = AgentContextBundle(
        source_map={"a.py": "def f():\n    pass\n"},
        context_text="",
        static_findings_summary="",
        symbol_summary="",
        call_graph_summary="",
        dependency_summary="",
    )
    out = agent.run(bundle, [cand], use_llm=True)
    assert len(out.decisions) == 1
    assert out.decisions[0].verified_by == "deterministic_verifier"
    assert str(out.decisions[0].decision) == "Rejected"
    assert out.record.provider == "deterministic"


def test_agent_review_response_schema_matches_raw_agent_finding(test_settings):
    from app.agents.logic_reviewer import LogicReviewerAgent
    from app.agents.schemas import RawAgentFinding
    from app.services.llm_service import AGENT_REVIEW_RESPONSE_SCHEMA

    schema_fields = set(AGENT_REVIEW_RESPONSE_SCHEMA["properties"]["findings"]["items"]["properties"].keys())
    model_fields = set(RawAgentFinding.model_fields.keys())
    assert schema_fields == model_fields

    captured = {}

    class _SpyProvider:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"
        is_configured = True

        def generate_json_with_metadata(self, prompt, system_instruction=None, response_schema=None):
            captured["schema"] = response_schema
            payload = {
                "summary": "Found issue",
                "findings": [
                    {
                        "category": "Logic Error",
                        "title": "Off by one",
                        "description": "Stops one iteration early.",
                        "file_path": "a.py",
                        "line_start": 1,
                        "severity": "High",
                        "confidence": 0.9,
                        "status": "Confirmed Defect",
                        "evidence": "range(n - 1)",
                        "reasoning": "Skips last item.",
                        "suggested_fix": "Use range(n).",
                    }
                ],
            }
            return ProviderCallResult(text=json.dumps(payload), usage_is_actual=True, total_tokens=20)

    bundle = AgentContextBundle(
        source_map={"a.py": "for i in range(n - 1):\n    pass\n"},
        context_text="for i in range(n - 1):\n    pass\n",
        static_findings_summary="",
        symbol_summary="",
        call_graph_summary="",
        dependency_summary="",
    )
    out = LogicReviewerAgent(test_settings, provider_override=_SpyProvider()).run(bundle, use_llm=True)
    assert captured["schema"] == AGENT_REVIEW_RESPONSE_SCHEMA
    assert len(out.findings) == 1

