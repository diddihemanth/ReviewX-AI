"""Central finding consolidator preserving attribution, disagreements, and verification decisions."""

from dataclasses import dataclass, field
import re
from typing import Dict, List, Set

from app.agents.schemas import (
    AGENT_SEVERITY_RANK,
    AgentFindingStatus,
    AgentSeverity,
    CandidateAgentFinding,
    ConsolidatedFinding,
    VerificationDecisionRecord,
    VerificationDecisionType,
)


_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "into", "when",
    "code", "line", "file", "potential", "possible", "issue", "detected",
    "using", "use", "via", "can", "may", "not", "without", "value", "function",
    "error", "risk", "check", "missing",
}


def _tokens(text: str) -> Set[str]:
    return {t for t in re.findall(r"[a-z0-9_]{3,}", (text or "").lower()) if t not in _STOP}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _lines_overlap(a: CandidateAgentFinding, b: CandidateAgentFinding, tol: int = 2) -> bool:
    return not (a.line_end + tol < b.line_start or b.line_end + tol < a.line_start)


def are_candidates_duplicate(a: CandidateAgentFinding, b: CandidateAgentFinding) -> bool:
    """Return True only when two candidate findings refer to the same underlying defect."""
    if a.file_path != b.file_path:
        return False
    if not _lines_overlap(a, b, tol=2):
        return False
    if a.rule_id and b.rule_id and a.rule_id == b.rule_id:
        return True

    sim = _jaccard(_tokens(a.title), _tokens(b.title))
    if sim >= 0.45:
        return True

    if _lines_overlap(a, b, tol=1):
        ca = f"{a.title} {a.description}".lower()
        cb = f"{b.title} {b.description}".lower()
        synonym_groups = [
            ("sql injection", "parameterized", "sqli"),
            ("command injection", "shell=true", "os command", "subprocess"),
            ("eval(", "exec(", "arbitrary code execution"),
            ("md5", "sha1", "weak hash", "weak cryptographic"),
            ("division by zero", "zerodivision"),
            ("bare except", "bare 'except"),
            ("silently swallowed", "silent exception", "except exception: pass"),
            ("mutable default",),
            ("unreachable", "dead code"),
            ("unboundlocal", "uninitialized"),
            ("shadowed", "always-truthy", "truthy literal"),
            ("tautolog", "always true"),
            ("nested loop", "quadratic", "o(n"),
            ("unchecked none", "returns none"),
            ("signature mismatch", "too many positional", "missing required argument"),
            ("masked as success", "returns {'status': 'ok'}"),
        ]
        for group in synonym_groups:
            if any(k in ca for k in group) and any(k in cb for k in group):
                return True

    return False


@dataclass
class ConsolidationResult:
    consolidated: List[ConsolidatedFinding] = field(default_factory=list)
    rejected: List[ConsolidatedFinding] = field(default_factory=list)
    duplicate_count: int = 0
    disagreement_count: int = 0
    confirmed_count: int = 0
    potential_risk_count: int = 0
    verification_coverage: float = 0.0


def consolidate_findings(
    candidates: List[CandidateAgentFinding],
    decisions: List[VerificationDecisionRecord],
    verification_mode: str = "hard_reject",
) -> ConsolidationResult:
    """Group duplicates, apply verification verdicts, record disagreements, and assign IDs."""
    decision_by_id: Dict[str, VerificationDecisionRecord] = {d.candidate_id: d for d in decisions}

    # Group candidate findings into clusters representing unique defects
    clusters: List[List[CandidateAgentFinding]] = []
    duplicate_count = 0

    for cand in candidates:
        dec = decision_by_id.get(cand.finding_id)
        if dec and dec.decision == VerificationDecisionType.DUPLICATE:
            duplicate_count += 1
            continue

        matched_cluster = None
        for cluster in clusters:
            if any(are_candidates_duplicate(existing, cand) for existing in cluster):
                matched_cluster = cluster
                break
        if matched_cluster is not None:
            matched_cluster.append(cand)
            duplicate_count += 1
        else:
            clusters.append([cand])

    active_items: List[ConsolidatedFinding] = []
    rejected_items: List[ConsolidatedFinding] = []
    disagreement_count = 0

    for cluster in clusters:
        # Pick richest description as primary while preserving every agent's view
        primary = max(cluster, key=lambda c: (c.rule_id is not None, len(c.description), c.confidence))
        detected_by = sorted({c.agent_name for c in cluster})
        agent_explanations = {c.agent_name: c.description for c in cluster}

        # Check disagreements across agents (severity diff or status diff)
        severities = {AgentSeverity(c.severity) for c in cluster}
        statuses = {str(c.status) for c in cluster}
        disagreements: List[str] = []
        if len(severities) > 1:
            detail = ", ".join(f"{c.agent_name}={c.severity}" for c in cluster)
            disagreements.append(f"Severity disagreement ({detail})")
        if len(statuses) > 1:
            detail = ", ".join(f"{c.agent_name}={c.status}" for c in cluster)
            disagreements.append(f"Status disagreement ({detail})")

        # Gather verification decisions for cluster members
        cluster_decisions = [decision_by_id[c.finding_id] for c in cluster if c.finding_id in decision_by_id]
        conf_before = round(max(c.confidence for c in cluster), 2)

        winner_sev = max(severities, key=lambda s: AGENT_SEVERITY_RANK[s])
        final_status = AgentFindingStatus(primary.status)
        ver_status = "unverified"
        ver_reason = "No verification decision recorded."
        verified_by = None
        rejected = False
        was_downgraded = False
        conf_after = conf_before

        if cluster_decisions:
            ver_types = {VerificationDecisionType(d.decision) for d in cluster_decisions}
            primary_dec = cluster_decisions[0]
            verified_by = primary_dec.verified_by

            if len(ver_types) > 1:
                disagreements.append(
                    "Verification verdict split: "
                    + ", ".join(f"{d.candidate_id}={d.decision}" for d in cluster_decisions)
                )

            if VerificationDecisionType.VERIFIED in ver_types:
                best_ver = next(d for d in cluster_decisions if d.decision == VerificationDecisionType.VERIFIED)
                ver_status = "Verified"
                ver_reason = best_ver.reason
                conf_after = round(min(0.99, max(best_ver.confidence_after, conf_before) + (0.04 if len(detected_by) > 1 else 0.0)), 2)
                if best_ver.severity_after in [s.value for s in AgentSeverity]:
                    winner_sev = AgentSeverity(best_ver.severity_after)
                if final_status != AgentFindingStatus.ARCHITECTURAL_OBSERVATION:
                    final_status = AgentFindingStatus.CONFIRMED_DEFECT
            elif ver_types == {VerificationDecisionType.REJECTED}:
                ver_status = "Rejected"
                ver_reason = primary_dec.reason
                conf_after = round(min(primary_dec.confidence_after, 0.25), 2)
                rejected = True
            elif VerificationDecisionType.INSUFFICIENT_EVIDENCE in ver_types:
                ver_status = "Insufficient evidence"
                ver_reason = primary_dec.reason
                conf_after = round(min(primary_dec.confidence_after, 0.45), 2)
                final_status = AgentFindingStatus.NEEDS_HUMAN_REVIEW
            else:
                ver_status = "Needs human review"
                ver_reason = primary_dec.reason
                conf_after = round(primary_dec.confidence_after, 2)
                final_status = AgentFindingStatus.NEEDS_HUMAN_REVIEW
                if ver_reason.startswith("[Soft-downgraded") or ver_reason.startswith("[Calibrated:"):
                    was_downgraded = True

        has_disagreement = len(disagreements) > 0
        if has_disagreement:
            disagreement_count += 1

        merged_evidence = max((c.evidence for c in cluster), key=len, default="")
        merged_reasoning = max((c.reasoning for c in cluster), key=len, default="")
        merged_fix = max((c.suggested_fix for c in cluster), key=len, default="")
        related_files = sorted({rf for c in cluster for rf in (c.related_files or [c.file_path])})
        related_symbols = sorted({rs for c in cluster for rs in c.related_symbols})

        item = ConsolidatedFinding(
            finding_id="MA-TMP",
            category=primary.category,
            title=primary.title,
            description=primary.description,
            file_path=primary.file_path,
            line_start=min(c.line_start for c in cluster),
            line_end=max(c.line_end for c in cluster),
            severity=winner_sev,
            confidence_before_verification=conf_before,
            confidence_after_verification=conf_after,
            status=final_status,
            evidence=merged_evidence,
            reasoning=merged_reasoning,
            suggested_fix=merged_fix,
            related_files=related_files,
            related_symbols=related_symbols,
            is_cross_file=any(c.is_cross_file for c in cluster) or len(related_files) > 1,
            detected_by=detected_by,
            agent_explanations=agent_explanations,
            verified_by=verified_by,
            verification_status=ver_status,
            verification_reason=ver_reason,
            rejected_by_verification=rejected,
            was_downgraded=was_downgraded,
            verification_mode=str(verification_mode),
            has_disagreement=has_disagreement,
            disagreement_details="; ".join(disagreements) if disagreements else None,
            rule_id=next((c.rule_id for c in cluster if c.rule_id), None),
        )

        if rejected:
            rejected_items.append(item)
        else:
            active_items.append(item)

    # Sort deterministically: severity desc, confidence desc, file path asc, line asc
    active_items.sort(
        key=lambda f: (
            -AGENT_SEVERITY_RANK[AgentSeverity(f.severity)],
            -f.confidence_after_verification,
            f.file_path,
            f.line_start,
        )
    )
    for idx, item in enumerate(active_items, start=1):
        item.finding_id = f"MA-{idx:03d}"

    for idx, item in enumerate(rejected_items, start=1):
        item.finding_id = f"REJ-{idx:03d}"

    confirmed_count = sum(1 for f in active_items if str(f.status) == AgentFindingStatus.CONFIRMED_DEFECT.value)
    potential_count = sum(
        1
        for f in active_items
        if str(f.status) in (AgentFindingStatus.POTENTIAL_RISK.value, AgentFindingStatus.NEEDS_HUMAN_REVIEW.value)
    )
    coverage = round(len(decision_by_id) / len(candidates), 3) if candidates else 1.0

    return ConsolidationResult(
        consolidated=active_items,
        rejected=rejected_items,
        duplicate_count=duplicate_count,
        disagreement_count=disagreement_count,
        confirmed_count=confirmed_count,
        potential_risk_count=potential_count,
        verification_coverage=coverage,
    )
