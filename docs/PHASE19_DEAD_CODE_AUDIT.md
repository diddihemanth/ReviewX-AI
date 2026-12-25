# Phase 19 — Dead Code Audit

**Method:** Python AST inspection across `104` project Python files (`76` app, `23` tests, `5` benchmarks) + strict TypeScript compiler check (`tsc --noEmit --noUnusedLocals --noUnusedParameters`) + regex cross-reference check across `28` frontend source files.

## 1. Backend Findings (`backend/app/`)

| File | Item | Classification | Evidence & Action |
| --- | --- | --- | --- |
| `backend/app/agents/base_agent.py:25` | `AGENT_REVIEW_RESPONSE_SCHEMA` import | **SAFE TO REMOVE** | Unused after schema passed explicitly by subclasses — **Removed** |
| `backend/app/benchmarking/dataset_acquisition.py:5` | `json` import | **SAFE TO REMOVE** | Never referenced in module AST — **Removed** |
| `backend/app/benchmarking/latency_tracker.py:3` | `Dict` import | **SAFE TO REMOVE** | Never referenced in module AST — **Removed** |
| `backend/app/benchmarking/live_validator.py:5` | `httpx` import | **SAFE TO REMOVE** | Never referenced in module AST — **Removed** |
| `backend/app/benchmarking/statistical_analysis.py:3` | `math` import | **SAFE TO REMOVE** | Never referenced in module AST — **Removed** |
| `backend/app/core/config.py:6` | `Dict` import | **SAFE TO REMOVE** | Never referenced in module AST — **Removed** |
| `backend/app/repository_intelligence/repository_context.py:10` | `CodeChunk` import | **SAFE TO REMOVE** | Never referenced in module AST — **Removed** |
| `backend/app/services/llm_service.py:73` | `LLMAnalysisResult` dataclass + `field`, `Finding` imports | **SAFE TO REMOVE** | Single-occurrence Phase 1 leftover dataclass — **Removed** |
| `backend/app/benchmarking/schemas.py:37` | `ExecutionNature` enum | **KEEP — ACTIVE FEATURE** | Public schema enum documenting `live` / `mock` / `deterministic` |
| `backend/app/core/config.py:165` | `reload_settings()` | **KEEP — ACTIVE FEATURE** | Supported runtime settings reload helper |
| `backend/app/models/benchmark.py:223` | `ExperimentReport` ORM model | **KEEP — ACTIVE FEATURE** | SQLAlchemy table registered in `Base.metadata` (do not drop) |
| `backend/app/` debug `print()` calls | `0` found | — | Already clean |

## 2. Backend Tests & Benchmarks (`backend/tests/`, `backend/benchmarks/`)
Removed `19` AST-verified unused imports across `8` files:
- `test_gemini_config.py` (`Path`)
- `test_phase14_benchmark.py` (`pytest`)
- `test_phase15_optimization.py` (`Settings`)
- `test_phase18_release.py` (`app`)
- `test_phase6_empirical.py` (`Path`, `BenchmarkMatch`, `Dataset`, `Experiment`, `ExperimentConfiguration`)
- `test_repository_intelligence.py` (`get_repository_call_graph`, `get_repository_dependencies`)
- `run_phase14_live.py` (`build_error_analysis`, `get_experiment_detail`)
- `run_phase15_live.py` (`load_evaluator_defects`, `match_predictions_to_ground_truth`, `PredictedFindingRecord`, `BenchmarkMatch`, `BenchmarkPrediction`, `BenchmarkRejectedOutput`)

## 3. Frontend Audit (`frontend/src/`)
- **`tsc --noEmit --noUnusedLocals --noUnusedParameters`:** **0 errors / 0 warnings** (already spotless).
- **Unused React pages / components / modules:** **0 found** (all `28` source files actively referenced).
