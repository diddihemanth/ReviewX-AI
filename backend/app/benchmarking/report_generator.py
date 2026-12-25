"""Reproducible research report generator outputting Markdown, JSON, and CSV from measured data only."""

import csv
import io
import json
from typing import Dict

from app.benchmarking.schemas import ErrorAnalysisResponse, ExperimentDetailResponse


def generate_markdown_report(
    detail: ExperimentDetailResponse,
    errors: ErrorAnalysisResponse,
) -> str:
    rows = []
    for a in detail.aggregates:
        cost_str = (
            f"${a.cost_latency.actual_cost_usd:.6f} (actual)"
            if a.cost_latency.actual_cost_usd is not None
            else (
                f"~${a.cost_latency.estimated_cost_usd:.6f} (est.)"
                if a.cost_latency.estimated_cost_usd is not None
                else "N/A"
            )
        )
        rows.append(
            f"| {a.preset}: {a.label} | {a.execution_nature} | {a.model} | "
            f"{a.metrics.tp} | {a.metrics.fp} | {a.metrics.fn} | "
            f"{a.metrics.precision:.4f} | {a.metrics.recall:.4f} | {a.metrics.f1:.4f} | "
            f"{a.metrics.cross_file_recall:.4f} | {a.cost_latency.total_duration_ms} ms | {cost_str} |"
        )

    paired_lines = [
        f"- **{p['left']} vs {p['right']}**: delta F1 = {p['delta_mean_f1']}, "
        f"Cohen's d = {p.get('cohens_d')}, n = {p['sample_size']} ({p['note']})"
        for p in detail.paired_comparisons
    ] or ["- No paired comparisons available."]

    cfg_lines = [
        f"- **{c.preset}: {c.label}** — provider=`{c.provider}`, model=`{c.model}`, "
        f"repo_context=`{c.use_repository_context}`, multi_agent=`{c.use_multi_agent}`, "
        f"verification=`{c.enable_verification}`, mode=`{c.execution_mode}`, prompt=`{c.prompt_version}`"
        for c in detail.configurations
    ]

    md = f"""# ReviewX AI Experiment Report: {detail.name}

## 1. Title
{detail.name} (`{detail.experiment_id}`)

## 2. Abstract
Evaluation of {detail.configurations_count} code review configuration(s) across {detail.runs_completed}/{detail.runs_total} completed run(s) on `{detail.dataset_name}` v{detail.dataset_version} (execution nature: **{detail.execution_nature}**).

## 3. Research Question
{detail.research_question}

## 4. Hypothesis
{detail.hypothesis}

## 5. Experimental Design
- **Experiment Status:** `{detail.status}`
- **Runs per Configuration:** {detail.run_count}
- **Random Seed:** `{detail.random_seed}`
- **Failed Runs:** {detail.runs_failed}

## 6. Dataset Description
- **Dataset:** {detail.dataset_name} (`{detail.dataset_id}`)
- **Version:** {detail.dataset_version} (GT v{detail.ground_truth_version})
- **Checksum (SHA-256):** `{detail.dataset_checksum}`

## 7. Dataset Version and Provenance
Ground truth is isolated from reviewer inputs via separate loader pathways (`load_reviewer_files` vs `load_evaluator_defects`).

## 8. Reviewer Configurations
{chr(10).join(cfg_lines)}

## 9. Model and Prompt Details
Prompt versions and provider/model identifiers are listed in Section 8. Any mock runs are explicitly marked `mock` and excluded from live-model leaderboards.

## 10. Methodology
Each configuration analyzed identical source files without access to ground-truth labels. Predictions were persisted before offline matching.

## 11. Ground-Truth Matching Method
- **Rule:** `{detail.matching_config.rule_type}` (version `{detail.matching_config.rule_version}`)
- **Line Tolerance:** ±{detail.matching_config.line_tolerance} line(s)
- **Strict 1-to-1 Matching:** Each ground-truth defect is credited at most once; duplicate predictions are logged separately.

## 12. Evaluation Metrics
`Precision = TP / (TP + FP)`, `Recall = TP / (TP + FN)`, `F1 = 2PR / (P + R)`.
Note: When no negative-example population is defined, TN, Specificity, and FPR are omitted (not fabricated).

## 13. Results Tables
| Configuration | Nature | Model | TP | FP | FN | Precision | Recall | F1 | Cross-File Recall | Latency | Cost |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(rows)}

## 14. Charts
Interactive Precision/Recall, F1, Latency vs F1, Cross-File Recall, and Verification Impact charts are rendered in the ReviewX AI Research Dashboard.

## 15. Statistical Analysis
{chr(10).join(paired_lines)}

## 16. Error Analysis Summary
- Missed defects (FN records): {len(errors.missed_defects)}
- False positives (FP records): {len(errors.false_positives)}
- Duplicate findings: {len(errors.duplicate_findings)}
- Ambiguous matches: {len(errors.ambiguous_matches)}
- Hallucinated paths: {len(errors.hallucinated_paths)}
- Invalid lines: {len(errors.invalid_lines)}
- Verification rejections: {len(errors.verification_rejections)}
- Severity mismatches: {len(errors.severity_mismatches)}
- Category mismatches: {len(errors.category_mismatches)}

## 17. False Positive Analysis
{len(errors.false_positives)} unmatched finding(s) recorded across all runs.

## 18. False Negative Analysis
{len(errors.missed_defects)} missed ground-truth defect record(s) across all runs.

## 19. Cross-File Detection Results
{len(errors.cross_file_misses)} cross-file miss record(s) across all runs. See Results Table column *Cross-File Recall*.

## 20. Latency and Cost Analysis
Measured wall-clock durations and token/cost annotations appear in Section 13. Unknown provider token usage is reported as `N/A` rather than estimated as actual billing.

## 21. Discussion
Compare deterministic static/repository-intelligence baselines against LLM-augmented configurations while separating mock ablations from live API evaluations.

## 22. Limitations
- Small planted datasets do not establish broad real-world generalization.
- Execution nature for this experiment: `{detail.execution_nature}`.
- {detail.notes or "No additional notes."}

## 23. Reproducibility Information
- Experiment ID: `{detail.experiment_id}`
- Dataset Checksum: `{detail.dataset_checksum}`
- Matcher Version: `{detail.matching_config.rule_version}`
- Random Seed: `{detail.random_seed}`

## 24. Conclusion
All figures above reflect measured experiment outputs stored in SQLAlchemy without post-hoc modification.
"""
    return md.strip() + "\n"


def generate_csv_export(detail: ExperimentDetailResponse) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "experiment_id",
            "dataset_id",
            "dataset_version",
            "preset",
            "label",
            "execution_nature",
            "provider",
            "model",
            "prompt_version",
            "runs_completed",
            "runs_failed",
            "tp",
            "fp",
            "fn",
            "precision",
            "recall",
            "f1",
            "single_file_recall",
            "cross_file_recall",
            "security_recall",
            "verification_rejection_rate",
            "duplicate_finding_rate",
            "hallucinated_path_rate",
            "total_duration_ms",
            "ai_only_duration_ms",
            "total_tokens",
            "token_usage_source",
            "estimated_cost_usd",
            "actual_cost_usd",
        ]
    )
    for a in detail.aggregates:
        writer.writerow(
            [
                detail.experiment_id,
                detail.dataset_id,
                detail.dataset_version,
                a.preset,
                a.label,
                a.execution_nature,
                a.provider,
                a.model,
                a.prompt_version,
                a.runs_completed,
                a.runs_failed,
                a.metrics.tp,
                a.metrics.fp,
                a.metrics.fn,
                a.metrics.precision,
                a.metrics.recall,
                a.metrics.f1,
                a.metrics.single_file_recall,
                a.metrics.cross_file_recall,
                a.metrics.security_recall if a.metrics.security_recall is not None else "",
                a.metrics.verification_rejection_rate,
                a.metrics.duplicate_finding_rate,
                a.metrics.hallucinated_path_rate,
                a.cost_latency.total_duration_ms,
                a.cost_latency.ai_only_duration_ms,
                a.cost_latency.total_tokens if a.cost_latency.total_tokens is not None else "",
                a.cost_latency.token_usage_source,
                a.cost_latency.estimated_cost_usd if a.cost_latency.estimated_cost_usd is not None else "",
                a.cost_latency.actual_cost_usd if a.cost_latency.actual_cost_usd is not None else "",
            ]
        )
    return buf.getvalue()


def generate_json_export(
    detail: ExperimentDetailResponse,
    errors: ErrorAnalysisResponse,
) -> str:
    payload: Dict[str, object] = {
        "experiment": detail.model_dump(mode="json"),
        "error_analysis": errors.model_dump(mode="json"),
    }
    return json.dumps(payload, indent=2)
