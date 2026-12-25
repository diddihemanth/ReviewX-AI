"""Verification Agent challenging candidate findings against real source evidence."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from app.agents.base_agent import (
    AgentContextBundle,
    BaseAgent,
    normalize_agent_severity,
    resolve_valid_path,
)
from app.agents.schemas import (
    AgentExecutionRecord,
    AgentStatus,
    CandidateAgentFinding,
    RawVerificationOutput,
    VerificationDecisionRecord,
    VerificationDecisionType,
)
from app.services.llm_service import VERIFICATION_RESPONSE_SCHEMA, extract_json_payload
from app.utils.file_handler import extract_snippet


_STYLE_ONLY_MARKERS = (
    "naming convention",
    "variable name could be clearer",
    "add a docstring",
    "missing docstring",
    "line too long",
    "whitespace",
    "pep 8",
    "pep8",
)


def _normalize_decision(raw: str) -> VerificationDecisionType:
    v = (raw or "").strip().lower()
    if "reject" in v or "false positive" in v:
        return VerificationDecisionType.REJECTED
    if "dup" in v:
        return VerificationDecisionType.DUPLICATE
    if "insufficient" in v:
        return VerificationDecisionType.INSUFFICIENT_EVIDENCE
    if "human" in v or "uncertain" in v or "needs" in v:
        return VerificationDecisionType.NEEDS_HUMAN_REVIEW
    return VerificationDecisionType.VERIFIED


def _deterministic_challenge(
    candidate: CandidateAgentFinding,
    source_map: Dict[str, str],
) -> Optional[VerificationDecisionRecord]:
    """Run hard source-grounding checks before (or without) LLM verification."""
    resolved = resolve_valid_path(candidate.file_path, source_map)
    if resolved is None:
        return VerificationDecisionRecord(
            candidate_id=candidate.finding_id,
            agent_name=candidate.agent_name,
            decision=VerificationDecisionType.REJECTED,
            reason=f"Referenced file '{candidate.file_path}' does not exist in the repository.",
            severity_before=str(candidate.severity),
            severity_after=str(candidate.severity),
            confidence_before=candidate.confidence,
            confidence_after=0.0,
            verified_by="deterministic_verifier",
        )

    src = source_map[resolved]
    max_line = max(1, len(src.splitlines()))
    if candidate.line_start < 1 or candidate.line_start > max_line:
        return VerificationDecisionRecord(
            candidate_id=candidate.finding_id,
            agent_name=candidate.agent_name,
            decision=VerificationDecisionType.REJECTED,
            reason=f"Line {candidate.line_start} is outside file bounds (1-{max_line}).",
            severity_before=str(candidate.severity),
            severity_after=str(candidate.severity),
            confidence_before=candidate.confidence,
            confidence_after=0.0,
            verified_by="deterministic_verifier",
        )

    if candidate.rule_id in ("AST-COMPLEXITY", "AST-MUTABLE-DEFAULT") and candidate.rule_id == "AST-COMPLEXITY":
        return VerificationDecisionRecord(
            candidate_id=candidate.finding_id,
            agent_name=candidate.agent_name,
            decision=VerificationDecisionType.REJECTED,
            reason="Cyclomatic complexity is a code-quality maintainability metric, not a functional defect.",
            severity_before=str(candidate.severity),
            severity_after="Low",
            confidence_before=candidate.confidence,
            confidence_after=0.25,
            verified_by="deterministic_verifier",
        )

    lower_combo = f"{candidate.title} {candidate.description}".lower()
    if any(marker in lower_combo for marker in _STYLE_ONLY_MARKERS) and candidate.rule_id is None:
        return VerificationDecisionRecord(
            candidate_id=candidate.finding_id,
            agent_name=candidate.agent_name,
            decision=VerificationDecisionType.REJECTED,
            reason="Flagged item reflects a style preference rather than a concrete defect or risk.",
            severity_before=str(candidate.severity),
            severity_after=str(candidate.severity),
            confidence_before=candidate.confidence,
            confidence_after=0.2,
            verified_by="deterministic_verifier",
        )

    if candidate.confidence < 0.35 and candidate.rule_id is None:
        return VerificationDecisionRecord(
            candidate_id=candidate.finding_id,
            agent_name=candidate.agent_name,
            decision=VerificationDecisionType.INSUFFICIENT_EVIDENCE,
            reason="Candidate confidence is below verification threshold (< 0.35) without static corroboration.",
            severity_before=str(candidate.severity),
            severity_after=str(candidate.severity),
            confidence_before=candidate.confidence,
            confidence_after=candidate.confidence,
            verified_by="deterministic_verifier",
        )

    if not candidate.evidence.strip():
        snippet = extract_snippet(src, candidate.line_start, candidate.line_end, context=0)
        if not snippet.strip():
            return VerificationDecisionRecord(
                candidate_id=candidate.finding_id,
                agent_name=candidate.agent_name,
                decision=VerificationDecisionType.INSUFFICIENT_EVIDENCE,
                reason="No supporting source evidence found at the cited lines.",
                severity_before=str(candidate.severity),
                severity_after=str(candidate.severity),
                confidence_before=candidate.confidence,
                confidence_after=min(candidate.confidence, 0.3),
                verified_by="deterministic_verifier",
            )

    return None


@dataclass
class VerificationOutcome:
    record: AgentExecutionRecord
    decisions: List[VerificationDecisionRecord] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


_HARD_DISPROOF_MARKERS = (
    "hallucination",
    "does not exist",
    "cannot happen",
    "impossible",
    "always initialized",
    "never none",
    "string formatting",
    "incorrectly claims",
    "falsely claimed",
    "directly inside the for loop",
    "misread",
)

_SELF_VERIFIED_CONTRADICTION_MARKERS = (
    "is actually verified",
    "should be verified",
    "is indeed incorrect",
    "is a valid bug",
    "is a real bug",
)


def _apply_verification_mode(
    decision: VerificationDecisionType,
    reason: str,
    candidate: CandidateAgentFinding,
    mode: str,
) -> tuple[VerificationDecisionType, str]:
    """Apply Phase 16 verification policy (hard_reject | soft_downgrade | calibrated).

    Never allows unverified findings to become Verified; keeps hallucinated/invalid/complexity/
    style-only findings strictly Rejected by deterministic rules before this stage.
    """
    norm_mode = (mode or "hard_reject").strip().lower()
    if norm_mode == "hard_reject":
        return decision, reason

    if decision != VerificationDecisionType.REJECTED:
        return decision, reason

    # Deterministic complexity/style/path/bounds findings stay strictly Rejected
    if candidate.rule_id == "AST-COMPLEXITY":
        return decision, reason
    low_cand = f"{candidate.title} {candidate.description}".lower()
    if any(m in low_cand for m in _STYLE_ONLY_MARKERS) and candidate.rule_id is None:
        return decision, reason

    low_reason = (reason or "").lower()
    if norm_mode == "soft_downgrade":
        # Preserve plausible/uncertain non-hallucinated findings as Needs Human Review
        if any(m in low_reason for m in ("hallucination", "does not exist", "string formatting")):
            return decision, reason
        return (
            VerificationDecisionType.NEEDS_HUMAN_REVIEW,
            f"[Soft-downgraded from Rejected] {reason}",
        )

    # Calibrated mode: check concrete disproof vs self-contradiction vs unproven plausible risk
    if any(m in low_reason for m in _SELF_VERIFIED_CONTRADICTION_MARKERS):
        return (
            VerificationDecisionType.NEEDS_HUMAN_REVIEW,
            f"[Calibrated: reasoning contradicted rejection; routed to human review] {reason}",
        )
    if any(m in low_reason for m in _HARD_DISPROOF_MARKERS):
        return decision, reason
    # Plausible source-grounded defect/risk without concrete disproof -> Needs Human Review
    return (
        VerificationDecisionType.NEEDS_HUMAN_REVIEW,
        f"[Calibrated: no concrete disproof; routed to human review] {reason}",
    )


class VerificationAgent(BaseAgent):
    agent_name = "verification_agent"
    prompt_file = "verification.txt"
    prompt_version = "verification-v1.1"

    def run(
        self,
        bundle: AgentContextBundle,
        candidates: List[CandidateAgentFinding],
        use_llm: bool = True,
        verification_mode: str = "hard_reject",
    ) -> VerificationOutcome:
        decisions: List[VerificationDecisionRecord] = []
        eligible_for_llm: List[CandidateAgentFinding] = []

        # Step 1: Deterministic grounding checks catch hallucinated paths, bounds, and style noise
        for cand in candidates:
            hard_decision = _deterministic_challenge(cand, bundle.source_map)
            if hard_decision is not None:
                decisions.append(hard_decision)
            else:
                eligible_for_llm.append(cand)

        if not eligible_for_llm:
            rec = AgentExecutionRecord(
                agent_name=self.agent_name,
                status=AgentStatus.COMPLETED,
                provider="deterministic",
                model="grounding-rules-v1",
                prompt_version=self.prompt_version,
                findings_count=len(decisions),
                summary="All candidates evaluated by deterministic source-grounding rules.",
            )
            return VerificationOutcome(record=rec, decisions=decisions)

        # Step 2: Build verification prompt pairing each candidate with its exact source evidence
        candidate_blocks = []
        for cand in eligible_for_llm[:30]:
            snippet = extract_snippet(
                bundle.source_map.get(cand.file_path, ""),
                cand.line_start,
                cand.line_end,
                context=3,
            )
            candidate_blocks.append(
                f"CANDIDATE {cand.finding_id} (agent={cand.agent_name}, sev={cand.severity}, conf={cand.confidence}):\n"
                f"  Title: {cand.title}\n"
                f"  Location: {cand.file_path}:L{cand.line_start}-{cand.line_end}\n"
                f"  Claim: {cand.description}\n"
                f"  Related: {', '.join(cand.related_files)}\n"
                f"  Source lines:\n{snippet}"
            )

        wrapped, _ = self._wrap_untrusted(
            "\n\n".join(candidate_blocks) + "\n\n" + bundle.call_graph_summary
        )
        user_prompt = (
            "Challenge EVERY candidate finding below against the actual source lines. "
            "IMPORTANT: Write your step-by-step source-grounded 'reason' FIRST, and ONLY THEN choose 'decision' "
            "consistent with your reasoning. "
            "Reject hallucinated, concretely disproved, duplicate, or style-only items. "
            "Use 'Needs Human Review' when a risk is plausible from the source but lacks definitive proof or disproof. "
            "Do NOT reject a genuine defect merely because wording differs from an ideal fix. "
            "Return strict JSON with a 'decisions' list.\n\n"
            + wrapped
        )

        record, call_res, warnings = self.invoke_provider(
            user_prompt,
            use_llm=use_llm,
            response_schema=VERIFICATION_RESPONSE_SCHEMA,
        )
        llm_decision_map: Dict[str, VerificationDecisionRecord] = {}

        if call_res is not None:
            try:
                payload = extract_json_payload(call_res.text)
                parsed = RawVerificationOutput.model_validate(payload)
                cand_by_id = {c.finding_id: c for c in eligible_for_llm}
                for d in parsed.decisions:
                    cand = cand_by_id.get(d.candidate_id)
                    if cand is None:
                        continue
                    dec_type = _normalize_decision(d.decision)
                    dec_type, reason_text = _apply_verification_mode(
                        dec_type,
                        d.reason.strip(),
                        cand,
                        verification_mode,
                    )
                    sev_after = (
                        str(normalize_agent_severity(d.adjusted_severity))
                        if d.adjusted_severity
                        else str(cand.severity)
                    )
                    conf_after = (
                        round(min(max(float(d.adjusted_confidence), 0.0), 1.0), 2)
                        if d.adjusted_confidence is not None
                        else cand.confidence
                    )
                    if dec_type == VerificationDecisionType.REJECTED:
                        conf_after = min(conf_after, 0.25)
                    elif dec_type == VerificationDecisionType.NEEDS_HUMAN_REVIEW:
                        conf_after = min(conf_after, 0.55)
                    llm_decision_map[cand.finding_id] = VerificationDecisionRecord(
                        candidate_id=cand.finding_id,
                        agent_name=cand.agent_name,
                        decision=dec_type,
                        reason=reason_text,
                        severity_before=str(cand.severity),
                        severity_after=sev_after,
                        confidence_before=cand.confidence,
                        confidence_after=conf_after,
                        verified_by="verification_agent",
                        duplicate_of=d.duplicate_of,
                    )
                record.summary = parsed.summary or f"Verified/challenged {len(llm_decision_map)} candidate finding(s)."
            except Exception as exc:
                record.status = AgentStatus.FAILED
                record.error_message = f"Malformed output: {exc}"
                warnings.append(f"{self.agent_name} returned invalid structured JSON: {exc}")

        # Step 3: Fill deterministic verification status for any remaining candidates
        for cand in eligible_for_llm:
            if cand.finding_id in llm_decision_map:
                decisions.append(llm_decision_map[cand.finding_id])
            elif cand.rule_id is not None:
                # Deterministic AST / cross-file findings are backed directly by AST proof
                decisions.append(
                    VerificationDecisionRecord(
                        candidate_id=cand.finding_id,
                        agent_name=cand.agent_name,
                        decision=VerificationDecisionType.VERIFIED,
                        reason=f"Source-grounded deterministic rule `{cand.rule_id}` confirmed at {cand.file_path}:L{cand.line_start}-{cand.line_end}.",
                        severity_before=str(cand.severity),
                        severity_after=str(cand.severity),
                        confidence_before=cand.confidence,
                        confidence_after=cand.confidence,
                        verified_by="deterministic_verifier",
                    )
                )
            else:
                decisions.append(
                    VerificationDecisionRecord(
                        candidate_id=cand.finding_id,
                        agent_name=cand.agent_name,
                        decision=VerificationDecisionType.NEEDS_HUMAN_REVIEW,
                        reason="LLM verification unavailable; source path and lines are valid but require human review.",
                        severity_before=str(cand.severity),
                        severity_after=str(cand.severity),
                        confidence_before=cand.confidence,
                        confidence_after=round(max(0.3, cand.confidence - 0.05), 2),
                        verified_by="deterministic_verifier",
                    )
                )

        if record.status == AgentStatus.SKIPPED:
            record.status = AgentStatus.COMPLETED
            record.provider = "deterministic"
            record.model = "grounding-rules-v1"
            record.summary = f"Completed deterministic source-grounding verification on {len(decisions)} finding(s)."
        record.findings_count = len(decisions)
        return VerificationOutcome(record=record, decisions=decisions, warnings=warnings)
