"""REST API routes for AI Reviewer Benchmarking & Evaluation."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.benchmarking.bugfix_gt_adapter import extract_ground_truth_from_patch
from app.benchmarking.dataset_acquisition import import_bugsinpy_snapshot
from app.benchmarking.dataset_manager import (
    ensure_sample_dataset_registered,
    get_dataset_info,
    import_dataset,
    list_datasets,
    load_evaluator_defects,
)
from app.benchmarking.error_analysis import build_error_analysis
from app.benchmarking.experiment_runner import (
    cancel_experiment,
    compute_agent_contribution_stats,
    compute_prompt_ablation_report,
    create_experiment,
    default_benchmark_presets,
    empirical_benchmark_presets,
    get_experiment_detail,
    get_rejected_outputs,
    list_experiments,
    run_experiment,
)
from app.benchmarking.live_validator import validate_live_provider
from app.benchmarking.paper_generator import (
    build_research_package_zip,
    generate_paper_draft,
)
from app.benchmarking.prompt_registry import (
    compute_prompt_bundle_checksum,
    list_prompt_versions,
)
from app.benchmarking.report_generator import (
    generate_csv_export,
    generate_json_export,
    generate_markdown_report,
)
from app.benchmarking.reproducibility import (
    build_reproducibility_manifest,
    clone_experiment,
    compare_experiments,
)
from app.benchmarking.rule_analysis import analyze_experiment_rules
from app.benchmarking.result_aggregator import build_leaderboard, list_scorecards
from app.benchmarking.schemas import (
    AgentContributionRow,
    BenchmarkStatisticsResponse,
    BugsInPyImportRequest,
    DatasetImportRequest,
    DatasetInfo,
    ErrorAnalysisResponse,
    ExperimentCreateRequest,
    ExperimentDetailResponse,
    ExperimentSummary,
    LeaderboardResponse,
    PatchInspectRequest,
    PromptAblationRow,
    RejectedOutputRecord,
    ReviewerConfigSpec,
    ScorecardEntry,
)
from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.core.rate_limit import require_live_llm_access
from app.database.connection import get_db
from app.models.benchmark import Dataset, Experiment, ExperimentConfiguration, ExperimentRun, ReviewerScorecard

router = APIRouter(prefix="/benchmark", tags=["benchmarking"])


@router.get("/presets", response_model=list[ReviewerConfigSpec])
def get_presets() -> list[ReviewerConfigSpec]:
    return default_benchmark_presets()


@router.get("/presets/empirical", response_model=list[ReviewerConfigSpec])
def get_empirical_presets() -> list[ReviewerConfigSpec]:
    return empirical_benchmark_presets()


@router.get("/datasets/acquisition-guide")
def get_dataset_acquisition_guide():
    doc_path = PROJECT_ROOT / "docs" / "REAL_WORLD_DATASETS.md"
    if not doc_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Acquisition guide not found.")
    return PlainTextResponse(content=doc_path.read_text(encoding="utf-8"), media_type="text/markdown")


@router.post("/datasets/inspect-patch")
def inspect_patch_ground_truth(payload: PatchInspectRequest):
    extraction = extract_ground_truth_from_patch(
        payload.patch_text,
        defect_id_prefix=payload.defect_id_prefix,
        buggy_sources=payload.buggy_sources or None,
    )
    return {
        "modified_files": extraction.modified_files,
        "test_files_skipped": extraction.test_files_skipped,
        "ambiguous_count": extraction.ambiguous_count,
        "excluded_from_strict_count": extraction.excluded_from_strict_count,
        "warnings": extraction.warnings,
        "candidates": [c.model_dump(mode="json") for c in extraction.candidates],
    }


@router.post("/datasets/import-bugsinpy", status_code=status.HTTP_201_CREATED)
def import_bugsinpy_dataset(
    payload: BugsInPyImportRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    info, report = import_bugsinpy_snapshot(db, payload, settings)
    if not report.get("valid") or info is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "BugsInPy snapshot import failed validation.", "report": report},
        )
    return {"dataset": info, "report": report}


@router.get("/datasets", response_model=list[DatasetInfo])
def get_datasets(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[DatasetInfo]:
    return list_datasets(db, settings)


@router.get("/datasets/{dataset_id}", response_model=DatasetInfo)
def get_dataset(dataset_id: str, db: Session = Depends(get_db)) -> DatasetInfo:
    info = get_dataset_info(db, dataset_id)
    if info is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    return info


@router.post("/datasets/import", status_code=status.HTTP_201_CREATED)
def import_new_dataset(
    payload: DatasetImportRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    info, validation = import_dataset(db, payload, settings)
    if not validation.valid or info is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "Dataset manifest validation failed.", "validation": validation.model_dump()},
        )
    return {"dataset": info, "validation": validation}


@router.post("/experiments", response_model=ExperimentDetailResponse, status_code=status.HTTP_201_CREATED)
def create_new_experiment(
    payload: ExperimentCreateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExperimentDetailResponse:
    try:
        return create_experiment(db, payload, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/experiments", response_model=list[ExperimentSummary])
def get_experiments(db: Session = Depends(get_db)) -> list[ExperimentSummary]:
    return list_experiments(db)


# Static routes registered BEFORE /experiments/{experiment_id}
@router.get("/experiments/compare")
def compare_two_experiments(
    left: str = Query(..., min_length=1),
    right: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    res = compare_experiments(db, left, right)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both experiments not found.")
    return res


@router.get("/live-readiness")
def check_live_readiness(
    request: Request,
    provider: str | None = Query(default=None),
    model: str | None = Query(default=None),
    probe: bool = Query(default=False),
    settings: Settings = Depends(get_settings),
):
    require_live_llm_access(request, settings, probe)
    return validate_live_provider(settings, provider_name=provider, model_name=model, probe_connectivity=probe)


@router.get("/prompts")
def get_prompt_registry():
    return {
        "bundle_checksum_sha256": compute_prompt_bundle_checksum(),
        "prompts": list_prompt_versions(),
    }


@router.get("/research-design")
def get_research_design_doc():
    doc_path = PROJECT_ROOT / "docs" / "RESEARCH_DESIGN.md"
    if not doc_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research design document not found.")
    return PlainTextResponse(content=doc_path.read_text(encoding="utf-8"), media_type="text/markdown")


@router.get("/experiments/{experiment_id}", response_model=ExperimentDetailResponse)
def get_experiment(experiment_id: str, db: Session = Depends(get_db)) -> ExperimentDetailResponse:
    detail = get_experiment_detail(db, experiment_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return detail


@router.post("/experiments/{experiment_id}/run", response_model=ExperimentDetailResponse)
def execute_experiment(
    experiment_id: str,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExperimentDetailResponse:
    exp = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if exp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    configs = (
        db.query(ExperimentConfiguration)
        .filter(ExperimentConfiguration.experiment_id == experiment_id)
        .all()
    )
    uses_llm = any(bool((c.spec_json or {}).get("use_llm")) for c in configs)
    require_live_llm_access(request, settings, uses_llm)
    try:
        return run_experiment(db, experiment_id, settings)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/experiments/{experiment_id}/cancel")
def cancel_running_experiment(experiment_id: str, db: Session = Depends(get_db)):
    ok = cancel_experiment(db, experiment_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return {"experiment_id": experiment_id, "cancel_requested": True}


@router.post("/experiments/{experiment_id}/clone", response_model=ExperimentDetailResponse, status_code=status.HTTP_201_CREATED)
def clone_existing_experiment(
    experiment_id: str,
    name: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ExperimentDetailResponse:
    cloned = clone_experiment(db, experiment_id, new_name=name)
    if cloned is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return cloned


@router.get("/experiments/{experiment_id}/reproducibility")
def get_experiment_reproducibility(experiment_id: str, db: Session = Depends(get_db)):
    detail = get_experiment_detail(db, experiment_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return build_reproducibility_manifest(detail)


@router.get("/datasets/{dataset_id}/defects-report")
def get_dataset_defects_report(dataset_id: str, db: Session = Depends(get_db)):
    """Evaluator-only metadata report summarizing GT defect locations and ambiguity flags."""
    info = get_dataset_info(db, dataset_id)
    if info is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    defects = load_evaluator_defects(db, dataset_id)
    return {
        "dataset_id": info.dataset_id,
        "name": info.name,
        "version": info.version,
        "is_synthetic": info.is_synthetic,
        "validation_status": info.validation_status,
        "buggy_revision": info.buggy_revision,
        "fixed_revision": info.fixed_revision,
        "buggy_checksum": info.buggy_checksum,
        "fixed_checksum": info.fixed_checksum,
        "fixed_code_excluded": info.fixed_code_excluded,
        "total_defects": len(defects),
        "ambiguous_count": sum(1 for d in defects if d.ambiguous),
        "excluded_from_strict_count": sum(1 for d in defects if d.exclude_from_strict),
        "defects": [
            {
                "defect_id": d.defect_id,
                "file_path": d.file_path,
                "line_start": d.line_start,
                "line_end": d.line_end,
                "severity": d.severity,
                "category": d.category,
                "is_cross_file": d.is_cross_file,
                "modified_function": d.modified_function,
                "ambiguous": d.ambiguous,
                "exclude_from_strict": d.exclude_from_strict,
                "mapping_confidence": d.mapping_confidence,
                "ambiguity_reason": d.ambiguity_reason,
            }
            for d in defects
        ],
    }


@router.get("/prompt-ablation", response_model=list[PromptAblationRow])
def get_prompt_ablation(
    dataset_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[PromptAblationRow]:
    return compute_prompt_ablation_report(db, dataset_id=dataset_id)


@router.get("/experiments/{experiment_id}/rejected-outputs", response_model=list[RejectedOutputRecord])
def get_experiment_rejected_outputs(
    experiment_id: str, db: Session = Depends(get_db)
) -> list[RejectedOutputRecord]:
    detail = get_experiment_detail(db, experiment_id)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return get_rejected_outputs(db, experiment_id)


@router.get("/experiments/{experiment_id}/agent-contributions", response_model=list[AgentContributionRow])
def get_experiment_agent_contributions(
    experiment_id: str, db: Session = Depends(get_db)
) -> list[AgentContributionRow]:
    res = compute_agent_contribution_stats(db, experiment_id)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return res


@router.get("/experiments/{experiment_id}/rule-analysis")
def get_experiment_rule_analysis(experiment_id: str, db: Session = Depends(get_db)):
    res = analyze_experiment_rules(db, experiment_id)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return res


@router.get("/experiments/{experiment_id}/paper")
def get_experiment_paper_draft(experiment_id: str, db: Session = Depends(get_db)):
    detail = get_experiment_detail(db, experiment_id)
    errors = build_error_analysis(db, experiment_id)
    if detail is None or errors is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    ds = get_dataset_info(db, detail.dataset_id)
    agent_contrib = compute_agent_contribution_stats(db, experiment_id) or []
    rej_outputs = get_rejected_outputs(db, experiment_id)
    md = generate_paper_draft(detail, ds, errors, agent_contrib, rej_outputs)
    return PlainTextResponse(
        content=md,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{experiment_id}_paper_draft.md"'},
    )


@router.get("/experiments/{experiment_id}/package")
def download_research_package(experiment_id: str, db: Session = Depends(get_db)):
    detail = get_experiment_detail(db, experiment_id)
    errors = build_error_analysis(db, experiment_id)
    if detail is None or errors is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    ds = get_dataset_info(db, detail.dataset_id)
    agent_contrib = compute_agent_contribution_stats(db, experiment_id) or []
    rej_outputs = get_rejected_outputs(db, experiment_id)
    zip_bytes = build_research_package_zip(detail, ds, errors, agent_contrib, rej_outputs)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{experiment_id}_research_package.zip"'},
    )


@router.get("/experiments/{experiment_id}/results", response_model=ExperimentDetailResponse)
def get_experiment_results(experiment_id: str, db: Session = Depends(get_db)) -> ExperimentDetailResponse:
    return get_experiment(experiment_id, db)


@router.get("/experiments/{experiment_id}/metrics")
def get_experiment_metrics(experiment_id: str, db: Session = Depends(get_db)):
    detail = get_experiment(experiment_id, db)
    return {
        "experiment_id": experiment_id,
        "dataset_id": detail.dataset_id,
        "execution_nature": detail.execution_nature,
        "aggregates": [a.model_dump(mode="json") for a in detail.aggregates],
        "paired_comparisons": detail.paired_comparisons,
    }


@router.get("/experiments/{experiment_id}/error-analysis", response_model=ErrorAnalysisResponse)
def get_experiment_error_analysis(
    experiment_id: str, db: Session = Depends(get_db)
) -> ErrorAnalysisResponse:
    res = build_error_analysis(db, experiment_id)
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")
    return res


@router.get("/experiments/{experiment_id}/report")
def export_experiment_report(
    experiment_id: str,
    format: str = Query(default="markdown"),
    db: Session = Depends(get_db),
):
    detail = get_experiment_detail(db, experiment_id)
    errors = build_error_analysis(db, experiment_id)
    if detail is None or errors is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Experiment not found.")

    fmt = format.strip().lower()
    if fmt == "csv":
        return PlainTextResponse(
            content=generate_csv_export(detail),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.csv"'},
        )
    if fmt == "json":
        return PlainTextResponse(
            content=generate_json_export(detail, errors),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{experiment_id}.json"'},
        )
    return PlainTextResponse(
        content=generate_markdown_report(detail, errors),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{experiment_id}.md"'},
    )


@router.get("/scorecards", response_model=list[ScorecardEntry])
def get_scorecards(
    dataset_id: str | None = Query(default=None),
    execution_nature: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ScorecardEntry]:
    return list_scorecards(db, dataset_id=dataset_id, execution_nature=execution_nature)


@router.get("/leaderboard", response_model=LeaderboardResponse)
def get_leaderboard(
    dataset_id: str = Query(default="ds-sample-v1"),
    dataset_version: str = Query(default="1.0.0"),
    execution_nature: str = Query(default="live"),
    sort_by: str = Query(default="f1"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LeaderboardResponse:
    ensure_sample_dataset_registered(db, settings)
    return build_leaderboard(
        db,
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        execution_nature=execution_nature,
        sort_by=sort_by,
    )


@router.get("/statistics", response_model=BenchmarkStatisticsResponse)
def get_benchmark_statistics(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BenchmarkStatisticsResponse:
    ensure_sample_dataset_registered(db, settings)
    return BenchmarkStatisticsResponse(
        total_datasets=db.query(Dataset).count(),
        total_experiments=db.query(Experiment).count(),
        completed_experiments=db.query(Experiment).filter(Experiment.status == "completed").count(),
        total_runs=db.query(ExperimentRun).count(),
        total_scorecards=db.query(ReviewerScorecard).count(),
        live_scorecards=db.query(ReviewerScorecard).filter(ReviewerScorecard.execution_nature == "live").count(),
        mock_scorecards=db.query(ReviewerScorecard).filter(ReviewerScorecard.execution_nature == "mock").count(),
        deterministic_scorecards=db.query(ReviewerScorecard).filter(ReviewerScorecard.execution_nature == "deterministic").count(),
    )
