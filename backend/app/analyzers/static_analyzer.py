"""Static analysis orchestrator combining AST rules and optional Semgrep scanning."""

import json
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import List, Tuple

from app.analyzers.ast_analyzer import analyze_file_ast
from app.core.config import Settings
from app.schemas.finding import (
    Finding,
    FindingCategory,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.schemas.review import ComplexityMetric
from app.utils.file_handler import ExtractedFile, build_source_map, extract_snippet

logger = logging.getLogger(__name__)


def is_semgrep_available() -> bool:
    """Return True if the semgrep CLI binary is available on PATH."""
    return shutil.which("semgrep") is not None


def _map_semgrep_severity(raw: str) -> Severity:
    val = (raw or "").upper()
    if val in ("ERROR", "CRITICAL"):
        return Severity.HIGH
    if val == "WARNING":
        return Severity.MEDIUM
    return Severity.LOW


def _map_semgrep_category(rule_id: str, message: str) -> FindingCategory:
    combined = f"{rule_id} {message}".lower()
    if any(k in combined for k in ("sql", "injection", "xss", "command", "security", "crypto", "md5", "sha1", "pickle")):
        return FindingCategory.SECURITY_VULNERABILITY
    if any(k in combined for k in ("eval", "exec", "input", "ssrf", "path-traversal")):
        return FindingCategory.UNSAFE_INPUT_HANDLING
    if any(k in combined for k in ("except", "error-handling", "swallow")):
        return FindingCategory.POOR_ERROR_HANDLING
    if any(k in combined for k in ("performance", "complexity")):
        return FindingCategory.INEFFICIENT_ALGORITHM
    return FindingCategory.CODE_QUALITY


def run_semgrep_scan(
    files: List[ExtractedFile], settings: Settings
) -> Tuple[List[Finding], bool, List[str]]:
    """Run Semgrep in an isolated temp directory without executing target code."""
    warnings: List[str] = []
    if not settings.enable_semgrep:
        return [], False, warnings

    binary = shutil.which("semgrep")
    if not binary:
        return [], False, warnings

    source_map = build_source_map(files)
    findings: List[Finding] = []

    try:
        with tempfile.TemporaryDirectory(prefix="reviewx_semgrep_") as tmpdir:
            root = Path(tmpdir)
            for f in files:
                dest = (root / f.path).resolve()
                # Strict containment check before writing temporary file
                dest.relative_to(root.resolve())
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(f.content, encoding="utf-8")

            cmd = [
                binary,
                "scan",
                "--config",
                "p/python",
                "--json",
                "--quiet",
                "--no-git-ignore",
                "--timeout",
                str(settings.semgrep_timeout_seconds),
                str(root),
            ]
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.semgrep_timeout_seconds + 15,
                check=False,
            )

            if not proc.stdout.strip():
                if proc.stderr.strip():
                    warnings.append("Semgrep returned no JSON output; continuing with AST analysis.")
                return [], False, warnings

            payload = json.loads(proc.stdout)
            results = payload.get("results", [])
            for idx, item in enumerate(results, start=1):
                abs_path = Path(item.get("path", ""))
                try:
                    rel_path = abs_path.resolve().relative_to(root.resolve()).as_posix()
                except ValueError:
                    continue

                extra = item.get("extra", {}) or {}
                start_line = int((item.get("start") or {}).get("line", 1))
                end_line = int((item.get("end") or {}).get("line", start_line))
                rule_id = str(item.get("check_id", "semgrep-rule"))
                message = str(extra.get("message", "Static rule match"))
                src = source_map.get(rel_path, "")

                findings.append(
                    Finding(
                        id=f"SG-{idx:04d}",
                        title=rule_id.split(".")[-1].replace("-", " ").title()[:180],
                        explanation=message,
                        severity=_map_semgrep_severity(str(extra.get("severity", "WARNING"))),
                        category=_map_semgrep_category(rule_id, message),
                        file_path=rel_path,
                        line_start=max(1, start_line),
                        line_end=max(start_line, end_line),
                        code_snippet=extract_snippet(src, start_line, end_line, context=1),
                        why_problematic=message,
                        suggested_fix="Review the flagged pattern and refactor according to the Semgrep rule guidance.",
                        confidence=0.85,
                        verification_status=VerificationStatus.POTENTIAL_RISK,
                        source=FindingSource.SEMGREP,
                        sources=["semgrep"],
                        rule_id=rule_id,
                    )
                )
            return findings, True, warnings
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError, ValueError) as exc:
        logger.warning("Semgrep scan skipped due to error: %s", exc)
        warnings.append(f"Semgrep scan unavailable ({type(exc).__name__}); AST analysis completed.")
        return [], False, warnings


def run_static_analysis(
    files: List[ExtractedFile], settings: Settings
) -> Tuple[List[Finding], List[ComplexityMetric], bool, List[str]]:
    """Run AST checks on every file plus optional Semgrep pass."""
    ast_findings: List[Finding] = []
    complexity_metrics: List[ComplexityMetric] = []

    for f in files:
        result = analyze_file_ast(f)
        ast_findings.extend(result.findings)
        complexity_metrics.append(result.complexity)

    semgrep_findings, semgrep_used, warnings = run_semgrep_scan(files, settings)
    return ast_findings + semgrep_findings, complexity_metrics, semgrep_used, warnings
