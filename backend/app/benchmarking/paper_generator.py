"""Research paper draft generator and exportable ZIP research package builder.

NEVER fabricates citations, live model results, or statistical significance claims.
Sections requiring human literature review or interpretation are explicitly marked [TODO].
"""

import io
import json
import zipfile

from app.benchmarking.report_generator import generate_csv_export, generate_json_export
from app.benchmarking.reproducibility import build_reproducibility_manifest
from app.benchmarking.schemas import (
    AgentContributionRow,
    DatasetInfo,
    ErrorAnalysisResponse,
    ExperimentDetailResponse,
    RejectedOutputRecord,
)


WORKING_TITLE = (
    "An Empirical Evaluation of Repository-Aware Multi-Agent AI Code Review: "
    "Defect Detection, False Positive Reduction, and Cost-Performance Tradeoffs"
)

THREATS_TO_VALIDITY = [
    ("Dataset size", "Small datasets produce wide confidence intervals and low statistical power."),
    ("Dataset representativeness", "Educational or compact repositories do not reflect large production monorepos."),
    ("Language limitations", "Deep AST and repository-intelligence support currently targets Python only."),
    ("Defect category coverage", "Concurrency, distributed-state, and infra defects may be underrepresented."),
    ("Ground-truth quality", "Real-world bug-fix commits can bundle unrelated changes or miss latent defects."),
    ("Matching uncertainty", "Line-window matching may occasionally produce ambiguous attributions."),
    ("Model nondeterminism", "Hosted LLM APIs can return variable outputs for identical inputs."),
    ("API version changes", "Model aliases may update silently across experiment dates."),
    ("Prompt sensitivity", "Minor wording revisions can shift precision/recall substantially."),
    ("Dataset contamination risk", "Publicly hosted bugs may appear in LLM pretraining corpora."),
    ("Training-data overlap", "Older open-source commits carry higher memorization risk than recent code."),
    ("Repository dependence", "Defects from the same repository are clustered rather than strictly i.i.d."),
    ("Statistical power", "Small n precludes confirmatory significance claims."),
    ("Cost measurement limitations", "Reference pricing tables approximate cost unless billing APIs report exact charges."),
    ("Human verification limitations", "Automated verification cannot substitute for expert manual triage on ambiguous cases."),
]


def generate_paper_draft(
    detail: ExperimentDetailResponse,
    dataset: DatasetInfo | None,
    errors: ErrorAnalysisResponse,
    agent_contributions: list[AgentContributionRow] | None = None,
    rejected_outputs: list[RejectedOutputRecord] | None = None,
) -> str:
    repro = build_reproducibility_manifest(detail)
    nature_label = detail.execution_nature.upper()
    is_synth = "synthetic / planted-defect" if (dataset and dataset.is_synthetic) else "real-world"

    table_rows = []
    for a in detail.aggregates:
        cost_txt = (
            f"${a.cost_latency.actual_cost_usd:.6f}"
            if a.cost_latency.actual_cost_usd is not None
            else (f"~${a.cost_latency.estimated_cost_usd:.6f} (est.)" if a.cost_latency.estimated_cost_usd is not None else "N/A")
        )
        table_rows.append(
            f"| {a.preset}: {a.label} | `{a.execution_nature}` | `{a.model}` | "
            f"{a.metrics.tp} | {a.metrics.fp} | {a.metrics.fn} | "
            f"{a.metrics.precision:.4f} | {a.metrics.recall:.4f} | {a.metrics.f1:.4f} | "
            f"{a.metrics.cross_file_recall:.4f} | {a.cost_latency.total_duration_ms} | {cost_txt} |"
        )

    threats_md = "\n".join(f"- **{k}:** {v}" for k, v in THREATS_TO_VALIDITY)
    paired_md = "\n".join(
        f"- `{p['left']}` → `{p['right']}`: ΔF1 = {p['delta_mean_f1']:+.4f}, "
        f"Cohen's d = {p.get('cohens_d')}, n = {p['sample_size']} — {p['note']}"
        for p in detail.paired_comparisons
    ) or "- Insufficient runs for paired comparison."

    agent_rows = [
        f"| `{r.agent_name}` | {r.candidate_findings} | {r.true_positives} | {r.unique_true_positives} | "
        f"{r.false_positives} | {r.duplicates} | {r.verification_rejected} | {r.valid_defects_rejected} |"
        for r in (agent_contributions or [])
    ]
    agent_table_md = (
        "| Agent / Source | Candidates | TP | Unique TP | FP | Duplicates | Verif. Rejected | Valid Defects Rejected |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |\n"
        + "\n".join(agent_rows)
        if agent_rows
        else "- No per-agent contribution records stored for this experiment."
    )
    rej_count = len(rejected_outputs or [])

    return f"""# {WORKING_TITLE}

> **Evaluation Status Banner:** Execution nature = **`{nature_label}`** | Dataset type = **`{is_synth}`** | Experiment ID = `{detail.experiment_id}`.
> Any `mock` rows validate pipeline mechanics only and **must not** be cited as empirical LLM performance.

## Abstract (Draft)
We evaluate {detail.configurations_count} code review configurations on `{detail.dataset_name}` v{detail.dataset_version} ({dataset.total_defect_count if dataset else 'N/A'} labeled defects; {dataset.single_file_defect_count if dataset else 'N/A'} single-file, {dataset.cross_file_defect_count if dataset else 'N/A'} cross-file) over {detail.runs_completed}/{detail.runs_total} completed run(s). *[TODO: Researcher to summarize headline findings only after running live evaluations on authentic real-world datasets.]*

## 1. Introduction (Outline)
- *[TODO: Motivate automated code review challenges: false positives, cross-file blindness, hallucinated findings, and API cost/latency tradeoffs.]*
- *[TODO: State concrete empirical contributions based on measured live experiments.]*

## 2. Research Questions
- **RQ1:** Does a single LLM reviewer outperform deterministic static analysis on real-world defects?
- **RQ2:** Does repository intelligence improve cross-file defect detection over single-file review?
- **RQ3:** Does multi-agent review improve precision, recall, and F1 over a single LLM reviewer?
- **RQ4:** Does adversarial verification reduce false positives without significantly reducing recall?
- **RQ5:** Which defect categories benefit most from specialized reviewers?
- **RQ6:** What is the accuracy–latency–cost tradeoff across configurations?
- **RQ7:** How stable are reviewer results across repeated runs?

## 3. Related Work (Outline)
- *[TODO: Researcher-written literature review covering static analyzers, LLM-based code review, repository-level RAG, and multi-agent software engineering. No citations are auto-generated here to avoid hallucinated references.]*

## 4. Methodology & Experimental Design
- **Dataset Isolation:** Reviewer pipelines receive buggy source code exclusively via `load_reviewer_files()`. Ground-truth labels are loaded strictly post-review via `load_evaluator_defects()`.
- **Matching Rule:** `{detail.matching_config.rule_type}` (v`{detail.matching_config.rule_version}`, tolerance ±{detail.matching_config.line_tolerance} line(s)), strict 1-to-1 crediting.
- **Metrics:** `Precision = TP / (TP + FP)`, `Recall = TP / (TP + FN)`, `F1 = 2PR / (P + R)`. TN, Specificity, and FPR are omitted when no valid negative-example population exists.
- **Experiment Seed:** `{detail.random_seed}` | **Runs per Config:** {detail.run_count}

## 5. Dataset Description
- **Name:** {detail.dataset_name} (`{detail.dataset_id}`)
- **Version:** {detail.dataset_version} (Ground Truth v{detail.ground_truth_version})
- **Checksum (SHA-256):** `{detail.dataset_checksum}`
- **Provenance:** `{dataset.provenance if dataset else 'unknown'}`
- **Source URL:** `{dataset.source_url if (dataset and dataset.source_url) else 'N/A'}`
- **License:** `{dataset.license if dataset else 'unspecified'}`
- **Synthetic?:** `{dataset.is_synthetic if dataset else 'unknown'}`
- **Ambiguous Ground-Truth Defects:** `{dataset.ambiguous_defect_count if dataset else 0}`
- **Fixed Code Excluded from Reviewer Input:** `{dataset.fixed_code_excluded if dataset else True}`

## 6. Measured Results Table
| Configuration | Nature | Model | TP | FP | FN | Precision | Recall | F1 | Cross-File Recall | Latency (ms) | Cost |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(table_rows)}

## 7. Statistical Analysis
{paired_md}

## 8. Error Analysis
- Missed defects (FN): {len(errors.missed_defects)}
- False positives (FP): {len(errors.false_positives)}
- Duplicate findings: {len(errors.duplicate_findings)}
- Ambiguous matches: {len(errors.ambiguous_matches)}
- Hallucinated file paths: {len(errors.hallucinated_paths)}
- Invalid line references: {len(errors.invalid_lines)}
- Verification rejections: {len(errors.verification_rejections)}
- Cross-file misses: {len(errors.cross_file_misses)}
- Severity mismatches: {len(errors.severity_mismatches)}
- Category mismatches: {len(errors.category_mismatches)}
- Preserved rejected/invalid model outputs: {rej_count}

### 8.1 Multi-Agent Contribution Analysis
{agent_table_md}

## 9. Discussion
- *[TODO: Interpret measured findings without extrapolating beyond dataset scope. Explicitly note which hypotheses were supported vs. refuted.]*

## 10. Threats to Validity & Limitations
{threats_md}

## 11. Reproducibility Artifact Metadata
- **Config Checksum (SHA-256):** `{repro['config_checksum_sha256']}`
- **Result Checksum (SHA-256):** `{repro['result_checksum_sha256']}`
- **Prompt Bundle Checksum:** `{repro['prompt_bundle_checksum_sha256']}`
- **Evaluation Code Version:** `{repro['evaluation_code_version']}`
- **Note:** {repro['reproducibility_note']}

## 12. Conclusion
- *[TODO: Summarize verified conclusions strictly grounded in live, real-world experiments.]*

## References
- *[TODO: Add verified BibTeX/DOI references from researcher literature review. Zero citations are fabricated in this draft.]*
"""


def build_research_package_zip(
    detail: ExperimentDetailResponse,
    dataset: DatasetInfo | None,
    errors: ErrorAnalysisResponse,
    agent_contributions: list[AgentContributionRow] | None = None,
    rejected_outputs: list[RejectedOutputRecord] | None = None,
) -> bytes:
    """Bundle all reproducible research artifacts into an in-memory ZIP archive."""
    repro = build_reproducibility_manifest(detail)
    paper_md = generate_paper_draft(detail, dataset, errors, agent_contributions, rejected_outputs)
    results_csv = generate_csv_export(detail)
    results_json = generate_json_export(detail, errors)

    readme = f"""# Research Package: {detail.name} (`{detail.experiment_id}`)

Contents:
- `experiment_config.json` — Exact reviewer configurations, matching rule, seed, and reproducibility checksums.
- `dataset_manifest.json` — Dataset provenance, checksum, version, and defect counts (metadata only).
- `results.csv` — Tabular per-configuration metrics, latency, tokens, and costs.
- `results.json` — Full experiment payload + error analysis.
- `statistics.json` — Statistical summaries & paired comparisons.
- `error_analysis.json` — Categorized FN/FP/hallucination/rejection audit log.
- `paper_draft.md` — Draft Markdown manuscript with explicit [TODO] sections and zero fabricated citations.

Execution nature: `{detail.execution_nature}`.
Reproduce via ReviewX AI `/api/benchmark/experiments/{detail.experiment_id}/clone` and `/run`.
"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "experiment_config.json",
            json.dumps(
                {
                    "reproducibility": repro,
                    "matching_config": detail.matching_config.model_dump(mode="json"),
                    "configurations": [c.model_dump(mode="json") for c in detail.configurations],
                },
                indent=2,
            ),
        )
        zf.writestr(
            "dataset_manifest.json",
            json.dumps(dataset.model_dump(mode="json") if dataset else {"dataset_id": detail.dataset_id}, indent=2),
        )
        zf.writestr("results.csv", results_csv)
        zf.writestr("results.json", results_json)
        zf.writestr(
            "statistics.json",
            json.dumps(
                {
                    "paired_comparisons": detail.paired_comparisons,
                    "aggregates_stats": [
                        {
                            "preset": a.preset,
                            "f1": a.f1_stats.model_dump(mode="json"),
                            "precision": a.precision_stats.model_dump(mode="json"),
                            "recall": a.recall_stats.model_dump(mode="json"),
                            "latency": a.latency_stats.model_dump(mode="json"),
                            "consistency": a.run_consistency,
                        }
                        for a in detail.aggregates
                    ],
                },
                indent=2,
            ),
        )
        zf.writestr("error_analysis.json", json.dumps(errors.model_dump(mode="json"), indent=2))
        zf.writestr(
            "agent_contributions.json",
            json.dumps([r.model_dump(mode="json") for r in (agent_contributions or [])], indent=2),
        )
        zf.writestr(
            "rejected_outputs.json",
            json.dumps([r.model_dump(mode="json") for r in (rejected_outputs or [])], indent=2),
        )
        zf.writestr("paper_draft.md", paper_md)
        zf.writestr("REPRODUCIBILITY_README.md", readme)

    return buf.getvalue()
