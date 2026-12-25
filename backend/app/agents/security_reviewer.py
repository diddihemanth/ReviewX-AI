"""Security Reviewer Agent focusing on vulnerabilities, trust boundaries, and attack paths."""

from app.agents.base_agent import AgentCallOutcome, AgentContextBundle, BaseAgent
from app.services.llm_service import AGENT_REVIEW_RESPONSE_SCHEMA
from app.agents.schemas import AgentStatus


class SecurityReviewerAgent(BaseAgent):
    agent_name = "security_reviewer"
    prompt_file = "security_review.txt"
    prompt_version = "security-v1.0"

    def run(self, bundle: AgentContextBundle, use_llm: bool = True) -> AgentCallOutcome:
        raw_context = (
            f"DEPENDENCIES & TRUST BOUNDARIES:\n{bundle.dependency_summary}\n\n"
            f"CALL GRAPH CONTEXT:\n{bundle.call_graph_summary}\n\n"
            f"EXISTING STATIC FINDINGS:\n{bundle.static_findings_summary}\n\n"
            f"REPOSITORY SOURCE CONTEXT:\n{bundle.context_text}"
        )
        wrapped, _ = self._wrap_untrusted(raw_context)
        user_prompt = (
            "Perform a rigorous SECURITY review on the untrusted repository context below. "
            "Focus on injections, auth/authz bypasses, weak crypto, unsafe deserialization, "
            "eval/exec, path traversal, secret exposure, and error handling masking security failures. "
            "Distinguish Confirmed Defect from Potential Risk. Return strict JSON.\n\n"
            + wrapped
        )

        record, call_res, warnings = self.invoke_provider(
            user_prompt, use_llm=use_llm, response_schema=AGENT_REVIEW_RESPONSE_SCHEMA
        )
        if call_res is None:
            return AgentCallOutcome(record=record, warnings=warnings)

        try:
            summary, findings, parse_warnings = self.parse_findings_output(
                call_res.text, bundle.source_map, id_prefix="SEC"
            )
            warnings.extend(parse_warnings)
            record.findings_count = len(findings)
            record.summary = summary
            return AgentCallOutcome(
                record=record,
                raw_text=call_res.text,
                summary=summary,
                findings=findings,
                warnings=warnings,
            )
        except Exception as exc:
            record.status = AgentStatus.FAILED
            record.error_message = f"Malformed output: {exc}"
            warnings.append(f"{self.agent_name} returned invalid structured JSON: {exc}")
            return AgentCallOutcome(record=record, raw_text=call_res.text, warnings=warnings)
