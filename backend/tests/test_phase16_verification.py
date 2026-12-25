"""Phase 16 tests: hard_reject, soft_downgrade, calibrated verification, audit telemetry, and stability."""

import json
import statistics

from app.agents.base_agent import AgentContextBundle
from app.agents.consolidator import consolidate_findings
from app.agents.schemas import (
    AgentFindingStatus,
    AgentSeverity,
    CandidateAgentFinding,
    VerificationDecisionRecord,
    VerificationDecisionType,
)
from app.agents.verification_agent import VerificationAgent, _apply_verification_mode
from app.benchmarking.schemas import PredictedFindingRecord
from app.services.llm_service import ProviderCallResult, VERIFICATION_RESPONSE_SCHEMA


def _cand(**kw) -> CandidateAgentFinding:
    base = dict(
        finding_id="SEC-001",
        agent_name="security_reviewer",
        category="Security Vulnerability",
        title="Unvalidated redirect target",
        description="User parameter drives redirect URL.",
        file_path="app/views.py",
        line_start=5,
        line_end=5,
        severity=AgentSeverity.HIGH,
        confidence=0.82,
        evidence="return redirect(request.args.get('next'))",
    )
    base.update(kw)
    return CandidateAgentFinding(**base)


def test_verification_schema_is_reason_first():
    req = VERIFICATION_RESPONSE_SCHEMA["properties"]["decisions"]["items"]["required"]
    props = list(VERIFICATION_RESPONSE_SCHEMA["properties"]["decisions"]["items"]["properties"].keys())
    assert req.index("reason") < req.index("decision")
    assert props.index("reason") < props.index("decision")


def test_three_verification_modes_behavior():
    cand = _cand()
    plausible_reject = "Needs runtime threat-model context to confirm exploitability."
    hallucination_reject = "Hallucination: the variable does not exist in source."
    contradiction_reject = "Passing start to tqdm_class is incorrect. Thus LOG-001 is actually Verified."
    concrete_disproof = "The variable is always initialized before the return statement."

    # Mode A: hard_reject preserves rejection
    dec_a, _ = _apply_verification_mode(VerificationDecisionType.REJECTED, plausible_reject, cand, "hard_reject")
    assert dec_a == VerificationDecisionType.REJECTED

    # Mode B: soft_downgrade routes plausible unproven finding to Needs Human Review, keeps hallucination rejected
    dec_b, msg_b = _apply_verification_mode(VerificationDecisionType.REJECTED, plausible_reject, cand, "soft_downgrade")
    assert dec_b == VerificationDecisionType.NEEDS_HUMAN_REVIEW
    assert msg_b.startswith("[Soft-downgraded")
    dec_bh, _ = _apply_verification_mode(VerificationDecisionType.REJECTED, hallucination_reject, cand, "soft_downgrade")
    assert dec_bh == VerificationDecisionType.REJECTED

    # Mode C: calibrated catches self-contradiction, keeps concrete disproof rejected, downgrades unproven risk
    dec_cc, msg_cc = _apply_verification_mode(VerificationDecisionType.REJECTED, contradiction_reject, cand, "calibrated")
    assert dec_cc == VerificationDecisionType.NEEDS_HUMAN_REVIEW
    assert "contradicted rejection" in msg_cc
    dec_cd, _ = _apply_verification_mode(VerificationDecisionType.REJECTED, concrete_disproof, cand, "calibrated")
    assert dec_cd == VerificationDecisionType.REJECTED
    dec_cu, _ = _apply_verification_mode(VerificationDecisionType.REJECTED, plausible_reject, cand, "calibrated")
    assert dec_cu == VerificationDecisionType.NEEDS_HUMAN_REVIEW

    # Code-quality complexity & style stay Rejected even in soft_downgrade / calibrated
    comp = _cand(rule_id="AST-COMPLEXITY", title="High cyclomatic complexity", category="Code Quality")
    for m in ("hard_reject", "soft_downgrade", "calibrated"):
        d, _ = _apply_verification_mode(VerificationDecisionType.REJECTED, plausible_reject, comp, m)
        assert d == VerificationDecisionType.REJECTED


def test_consolidator_tracks_downgrade_and_never_promotes_to_confirmed():
    cand = _cand()
    dec = VerificationDecisionRecord(
        candidate_id="SEC-001",
        agent_name="security_reviewer",
        decision=VerificationDecisionType.NEEDS_HUMAN_REVIEW,
        reason="[Soft-downgraded from Rejected] Unproven runtime risk.",
        severity_before="High",
        severity_after="High",
        confidence_before=0.82,
        confidence_after=0.55,
        verified_by="verification_agent",
    )
    res = consolidate_findings([cand], [dec], verification_mode="soft_downgrade")
    assert len(res.consolidated) == 1
    assert len(res.rejected) == 0
    item = res.consolidated[0]
    assert item.was_downgraded is True
    assert item.verification_mode == "soft_downgrade"
    assert str(item.status) == AgentFindingStatus.NEEDS_HUMAN_REVIEW.value
    assert res.confirmed_count == 0


def test_verification_agent_end_to_end_soft_downgrade_with_spy(test_settings):
    class _Spy:
        provider_name = "gemini"
        model_name = "gemini-3.5-flash-lite"
        is_configured = True

        def generate_json_with_metadata(self, prompt, system_instruction=None, response_schema=None):
            return ProviderCallResult(
                text=json.dumps(
                    {
                        "summary": "Challenged candidate.",
                        "decisions": [
                            {
                                "candidate_id": "SEC-001",
                                "reason": "Unclear whether caller sanitizes input.",
                                "decision": "Rejected",
                                "adjusted_confidence": 0.2,
                            }
                        ],
                    }
                ),
                usage_is_actual=True,
                total_tokens=40,
            )

    bundle = AgentContextBundle(
        source_map={"app/views.py": "def f(x):\n    pass\n    return redirect(x)\n" * 2},
        context_text="",
        static_findings_summary="",
        symbol_summary="",
        call_graph_summary="",
        dependency_summary="",
    )
    out = VerificationAgent(test_settings, provider_override=_Spy()).run(
        bundle, [_cand()], use_llm=True, verification_mode="soft_downgrade"
    )
    assert str(out.decisions[0].decision) == "Needs human review"
    assert out.decisions[0].confidence_after <= 0.55


def test_historical_predicted_finding_record_compatibility():
    # Historical Phase 14/15 records lack Phase 16 audit fields and must deserialize cleanly
    legacy = PredictedFindingRecord(
        finding_id="MA-001",
        file_path="a.py",
        line_start=1,
        line_end=1,
        category="Logic Error",
        severity="High",
        title="Legacy record",
    )
    assert legacy.verification_reason == ""
    assert legacy.was_downgraded is False
    assert legacy.verification_mode == "hard_reject"


def test_repeat_stability_math_sanity():
    f1s = [0.0741, 0.1177, 0.0959]
    assert round(statistics.mean(f1s), 4) == 0.0959
    assert round(statistics.stdev(f1s), 4) > 0.0
    assert min(f1s) == 0.0741 and max(f1s) == 0.1177
