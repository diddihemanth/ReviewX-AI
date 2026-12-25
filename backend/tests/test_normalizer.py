"""Tests for finding normalization, deduplication, merging, and health scoring."""

from app.schemas.finding import (
    Finding,
    FindingCategory,
    FindingSource,
    LLMFindingPayload,
    Severity,
    VerificationStatus,
)
from app.services.finding_normalizer import (
    compute_counts,
    compute_health_score,
    merge_and_deduplicate_findings,
    normalize_llm_findings,
)


def _ast_sqli() -> Finding:
    return Finding(
        id="AST-0001",
        title="Potential SQL injection via dynamic query string",
        explanation="Dynamic SQL string executed directly.",
        severity=Severity.CRITICAL,
        category=FindingCategory.SECURITY_VULNERABILITY,
        file_path="app/auth.py",
        line_start=18,
        line_end=19,
        code_snippet="cursor.execute(query)",
        why_problematic="Attackers can alter SQL queries.",
        suggested_fix="Use parameterized queries.",
        confidence=0.90,
        verification_status=VerificationStatus.VERIFIED,
        source=FindingSource.AST,
        sources=["ast"],
        rule_id="AST-SQLI",
    )


def test_normalize_llm_findings_validates_paths_lines_and_normalizes_enums():
    source_map = {"app/auth.py": "line1\nline2\nline3\n"}
    raw = [
        LLMFindingPayload(
            title="SQL Injection vulnerability",
            explanation="User input concatenated into SQL statement.",
            severity="P0",
            category="injection",
            file_path="auth.py",
            line_start=2,
            line_end=12,
            why_problematic="Data breach risk.",
            suggested_fix="Use bound parameters.",
            confidence=0.88,
            verification_status="confirmed",
        ),
        LLMFindingPayload(
            title="Hallucinated file issue",
            explanation="Points to a file that does not exist in submission.",
            severity="High",
            category="Security Vulnerability",
            file_path="app/missing.py",
            line_start=1,
            why_problematic="Invalid reference.",
            suggested_fix="Ignore.",
            confidence=0.90,
        ),
        LLMFindingPayload(
            title="Out of bounds line issue",
            explanation="Points to line 99 in a 3-line file.",
            severity="Medium",
            category="Logic Error",
            file_path="app/auth.py",
            line_start=99,
            why_problematic="Invalid line number.",
            suggested_fix="Ignore.",
            confidence=0.85,
        ),
        LLMFindingPayload(
            title="Unsupported speculative low-confidence note",
            explanation="Speculative guess with very low confidence.",
            severity="Low",
            category="Code Quality",
            file_path="app/auth.py",
            line_start=1,
            why_problematic="Unlikely.",
            suggested_fix="Probably nothing.",
            confidence=0.15,
        ),
    ]
    normalized, warnings = normalize_llm_findings(raw, source_map)
    assert len(normalized) == 1
    item = normalized[0]
    assert item.file_path == "app/auth.py"
    assert item.severity == Severity.CRITICAL
    assert item.category == FindingCategory.SECURITY_VULNERABILITY
    assert item.verification_status == VerificationStatus.VERIFIED
    assert item.line_start == 2
    assert item.line_end == 3  # Valid line_start kept; line_end capped to EOF
    assert any("non-existent file path" in w for w in warnings)
    assert any("out-of-bounds line number" in w for w in warnings)
    assert any("low-confidence" in w for w in warnings)


def test_cross_category_synonym_deduplication():
    ast_eval = Finding(
        id="AST-0001",
        title="Dangerous use of eval() enables arbitrary code execution",
        explanation="Calling eval() executes dynamic code.",
        severity=Severity.CRITICAL,
        category=FindingCategory.UNSAFE_INPUT_HANDLING,
        file_path="app/auth.py",
        line_start=48,
        line_end=48,
        code_snippet="return eval(raw_payload)",
        why_problematic="RCE.",
        suggested_fix="Use json.loads.",
        confidence=0.98,
        verification_status=VerificationStatus.VERIFIED,
        source=FindingSource.AST,
        sources=["ast"],
        rule_id="AST-DANGEROUS-EVAL",
    )
    llm_eval = Finding(
        id="LLM-0001",
        title="Remote code execution via unsafe eval",
        explanation="Arbitrary code execution possible through eval(raw_payload).",
        severity=Severity.CRITICAL,
        category=FindingCategory.SECURITY_VULNERABILITY,
        file_path="app/auth.py",
        line_start=48,
        line_end=48,
        code_snippet="return eval(raw_payload)",
        why_problematic="Attackers can run shell commands.",
        suggested_fix="Use ast.literal_eval or json.loads.",
        confidence=0.94,
        verification_status=VerificationStatus.VERIFIED,
        source=FindingSource.LLM,
        sources=["llm"],
    )
    merged = merge_and_deduplicate_findings([ast_eval], [llm_eval])
    assert len(merged) == 1
    assert merged[0].source == FindingSource.MERGED
    assert set(merged[0].sources) == {"ast", "llm"}


def test_merge_deduplicates_matching_ast_and_llm_findings():
    ast_finding = _ast_sqli()
    llm_dup = Finding(
        id="LLM-0001",
        title="SQL injection vulnerability in execute call",
        explanation="Username is interpolated into the SQL query string before calling execute, allowing injection.",
        severity=Severity.HIGH,
        category=FindingCategory.SECURITY_VULNERABILITY,
        file_path="app/auth.py",
        line_start=18,
        line_end=19,
        code_snippet="cursor.execute(query)",
        why_problematic="Remote attackers can bypass authentication or dump data.",
        suggested_fix="Pass (username, password_hash) as query parameters.",
        confidence=0.86,
        verification_status=VerificationStatus.POTENTIAL_RISK,
        source=FindingSource.LLM,
        sources=["llm"],
    )
    llm_unique = Finding(
        id="LLM-0002",
        title="Authorization bypass using or instead of and",
        explanation="Any active user gets admin access due to boolean operator error.",
        severity=Severity.CRITICAL,
        category=FindingCategory.INCORRECT_CONDITIONAL,
        file_path="app/auth.py",
        line_start=31,
        line_end=31,
        code_snippet="if role == 'admin' or is_active:",
        why_problematic="Privilege escalation for non-admin users.",
        suggested_fix="Change `or` to `and`.",
        confidence=0.95,
        verification_status=VerificationStatus.VERIFIED,
        source=FindingSource.LLM,
        sources=["llm"],
    )

    merged = merge_and_deduplicate_findings([ast_finding], [llm_dup, llm_unique])
    assert len(merged) == 2
    ids = [f.id for f in merged]
    assert ids == ["RX-001", "RX-002"]

    sqli = next(f for f in merged if f.line_start == 18)
    assert sqli.source == FindingSource.MERGED
    assert set(sqli.sources) == {"ast", "llm"}
    assert sqli.severity == Severity.CRITICAL
    assert sqli.verification_status == VerificationStatus.VERIFIED
    assert sqli.confidence > 0.90


def test_counts_and_health_score():
    findings = [_ast_sqli()]
    sev, cats, files = compute_counts(findings)
    assert sev == {"Critical": 1, "High": 0, "Medium": 0, "Low": 0}
    assert cats["Security Vulnerability"] == 1
    assert files["app/auth.py"] == 1
    score = compute_health_score(sev, files_analyzed=1)
    assert 0 <= score < 100
