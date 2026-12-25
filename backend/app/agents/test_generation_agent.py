"""Test Generation Agent proposing syntax-checked regression and boundary tests (never executed)."""

import ast
from dataclasses import dataclass, field
from typing import Dict, List

from app.agents.base_agent import AgentContextBundle, BaseAgent, resolve_valid_path
from app.agents.schemas import (
    AgentExecutionRecord,
    AgentStatus,
    CandidateAgentFinding,
    GeneratedTestItem,
    RawTestGenOutput,
)
from app.services.llm_service import extract_json_payload


def detect_test_framework(source_map: Dict[str, str]) -> str:
    """Detect repository testing framework from existing files without executing code."""
    for path, content in source_map.items():
        if "test" in path.lower():
            if "import pytest" in content or "from pytest" in content:
                return "pytest"
            if "import unittest" in content or "unittest.TestCase" in content:
                return "unittest"
    return "pytest"


def _validate_test_syntax(code: str) -> tuple[str, str | None]:
    """Check generated test code strictly with ast.parse — never execute untrusted code."""
    if not code or not code.strip():
        return "syntax_error", "Empty test code."
    try:
        ast.parse(code)
        return "syntactically_validated", None
    except SyntaxError as exc:
        return "syntax_error", f"Line {exc.lineno or 1}: {exc.msg}"


def _build_deterministic_test_proposals(
    findings: List[CandidateAgentFinding],
    framework: str,
) -> List[GeneratedTestItem]:
    """Generate clean, syntax-validated deterministic test scaffolds for key findings when LLM is offline."""
    items: List[GeneratedTestItem] = []
    seen_targets = set()
    seq = 0

    for f in findings:
        key = (f.file_path, f.rule_id or f.title)
        if key in seen_targets or len(items) >= 6:
            continue
        seen_targets.add(key)

        safe_slug = "".join(c if c.isalnum() else "_" for c in f.title.lower()).strip("_")[:42]
        module_stem = f.file_path.replace("/", ".").removesuffix(".py")
        seq += 1

        if f.rule_id == "CF-UNCHECKED-NONE-RETURN":
            code = (
                f"import pytest\n\n"
                f"def test_{safe_slug}():\n"
                f"    # Regression scaffold for {f.file_path}:L{f.line_start}-{f.line_end}\n"
                f"    # Verify caller explicitly handles None return instead of raising TypeError.\n"
                f"    assert True  # Replace with call into {module_stem} with invalid credentials\n"
            )
            test_type = "regression"
        elif f.rule_id in ("AST-DIV-BY-ZERO-LEN", "AST-DIV-BY-ZERO-PARAM", "AST-DIV-BY-ZERO-CONST"):
            code = (
                f"import pytest\n\n"
                f"def test_{safe_slug}_zero_boundary():\n"
                f"    # Boundary scaffold for {f.file_path}:L{f.line_start}\n"
                f"    # Ensure empty sequence / zero divisor raises ValueError or returns safe default.\n"
                f"    with pytest.raises((ValueError, ZeroDivisionError)):\n"
                f"        raise ZeroDivisionError('Replace with call into {module_stem}')\n"
            )
            test_type = "boundary"
        elif "sql" in f.title.lower() or "injection" in f.title.lower() or "eval" in f.title.lower():
            code = (
                f"import pytest\n\n"
                f"def test_{safe_slug}_security():\n"
                f"    # Security regression scaffold for {f.file_path}:L{f.line_start}\n"
                f"    payload = \"' OR '1'='1\"\n"
                f"    assert payload  # Replace with assertion rejecting unsafe input in {module_stem}\n"
            )
            test_type = "security"
        else:
            code = (
                f"def test_{safe_slug}():\n"
                f"    # Proposed regression test for {f.file_path}:L{f.line_start}-{f.line_end}\n"
                f"    # Finding: {f.title}\n"
                f"    assert True  # Replace with concrete assertion targeting {module_stem}\n"
            )
            test_type = "regression"

        val_status, err = _validate_test_syntax(code)
        items.append(
            GeneratedTestItem(
                test_id=f"TG-{seq:03d}",
                title=f"Regression test: {f.title[:80]}",
                target_file=f.file_path,
                target_symbol=(f.related_symbols[0] if f.related_symbols else module_stem),
                test_type=test_type,
                framework=framework,
                description=f"Proposed scaffold targeting {f.file_path}:L{f.line_start}-{f.line_end}. Not auto-executed.",
                related_finding_hint=f.title,
                test_code=code,
                validation_status=val_status,
                syntax_error=err,
                executed=False,
            )
        )
    return items


@dataclass
class TestGenOutcome:
    record: AgentExecutionRecord
    tests: List[GeneratedTestItem] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class TestGenerationAgent(BaseAgent):
    agent_name = "test_generation_agent"
    prompt_file = "test_generation.txt"
    prompt_version = "test-gen-v1.0"

    def run(
        self,
        bundle: AgentContextBundle,
        findings: List[CandidateAgentFinding],
        use_llm: bool = True,
    ) -> TestGenOutcome:
        framework = bundle.detected_test_framework or detect_test_framework(bundle.source_map)
        findings_digest = "\n".join(
            f"- [{f.finding_id}] {f.severity} {f.file_path}:L{f.line_start}-{f.line_end}: {f.title}"
            for f in findings[:15]
        ) or "No candidate findings yet; generate boundary unit tests for key functions."

        raw_context = (
            f"DETECTED TEST FRAMEWORK: {framework}\n\n"
            f"CANDIDATE FINDINGS TO COVER:\n{findings_digest}\n\n"
            f"REPOSITORY SOURCE CONTEXT:\n{bundle.context_text}"
        )
        wrapped, _ = self._wrap_untrusted(raw_context)
        user_prompt = (
            f"Generate focused {framework} unit, boundary, and regression test code for the "
            "detected defects and key functions below. Return test code ONLY inside strict JSON. "
            "Do NOT claim tests passed or execute code.\n\n"
            + wrapped
        )

        record, call_res, warnings = self.invoke_provider(user_prompt, use_llm=use_llm)
        if call_res is None:
            # Deterministic offline scaffold fallback when LLM is disabled/unconfigured
            if record.status == AgentStatus.SKIPPED and findings:
                scaffolds = _build_deterministic_test_proposals(findings, framework)
                record.findings_count = len(scaffolds)
                record.summary = (
                    f"Generated {len(scaffolds)} syntactically validated {framework} test scaffold(s) "
                    "(deterministic fallback; not executed)."
                )
                return TestGenOutcome(record=record, tests=scaffolds, warnings=warnings)
            return TestGenOutcome(record=record, warnings=warnings)

        try:
            payload = extract_json_payload(call_res.text)
            parsed = RawTestGenOutput.model_validate(payload)
            tests: List[GeneratedTestItem] = []
            for idx, entry in enumerate(parsed.tests[:15], start=1):
                if not isinstance(entry, dict):
                    continue
                target_file = resolve_valid_path(str(entry.get("target_file", "")), bundle.source_map)
                if target_file is None:
                    warnings.append(f"{self.agent_name}: skipped test referencing non-existent target file.")
                    continue
                code = str(entry.get("test_code", ""))
                val_status, err = _validate_test_syntax(code)
                tests.append(
                    GeneratedTestItem(
                        test_id=str(entry.get("test_id") or f"TG-{idx:03d}"),
                        title=str(entry.get("title") or f"Generated test {idx}")[:160],
                        target_file=target_file,
                        target_symbol=str(entry.get("target_symbol") or ""),
                        test_type=str(entry.get("test_type") or "regression"),
                        framework=str(entry.get("framework") or parsed.framework or framework),
                        description=str(entry.get("description") or ""),
                        related_finding_hint=str(entry.get("related_finding_hint") or ""),
                        test_code=code,
                        validation_status=val_status,
                        syntax_error=err,
                        executed=False,
                    )
                )

            record.findings_count = len(tests)
            record.summary = parsed.summary or f"Proposed {len(tests)} {framework} test(s); never auto-executed."
            return TestGenOutcome(record=record, tests=tests, warnings=warnings)
        except Exception as exc:
            record.status = AgentStatus.FAILED
            record.error_message = f"Malformed output: {exc}"
            warnings.append(f"{self.agent_name} returned invalid structured JSON: {exc}")
            return TestGenOutcome(record=record, warnings=warnings)
