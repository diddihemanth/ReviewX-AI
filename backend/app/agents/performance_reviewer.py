"""Performance Reviewer Agent focusing on algorithmic complexity and scalability bottlenecks."""

from app.agents.base_agent import AgentCallOutcome, AgentContextBundle, BaseAgent
from app.services.llm_service import AGENT_REVIEW_RESPONSE_SCHEMA
from app.agents.schemas import AgentStatus


class PerformanceReviewerAgent(BaseAgent):
    agent_name = "performance_reviewer"
    prompt_file = "performance_review.txt"
    prompt_version = "performance-v1.0"

    def run(self, bundle: AgentContextBundle, use_llm: bool = True) -> AgentCallOutcome:
        raw_context = (
            f"SYMBOLS & CALL GRAPH:\n{bundle.symbol_summary}\n\n{bundle.call_graph_summary}\n\n"
            f"REPOSITORY SOURCE CONTEXT:\n{bundle.context_text}"
        )
        wrapped, _ = self._wrap_untrusted(raw_context)
        user_prompt = (
            "Review the untrusted repository context below specifically for PERFORMANCE AND SCALABILITY issues: "
            "nested loops, O(n^2)/O(n^3) scans, N+1 query patterns, repeated expensive work in loops, "
            "blocking I/O in async code, and inefficient data structures. Avoid trivial micro-nitpicks. "
            "Return strict JSON.\n\n"
            + wrapped
        )

        record, call_res, warnings = self.invoke_provider(
            user_prompt, use_llm=use_llm, response_schema=AGENT_REVIEW_RESPONSE_SCHEMA
        )
        if call_res is None:
            return AgentCallOutcome(record=record, warnings=warnings)

        try:
            summary, findings, parse_warnings = self.parse_findings_output(
                call_res.text, bundle.source_map, id_prefix="PERF"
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
