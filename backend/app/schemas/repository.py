"""Pydantic schemas for Phase 2 Repository Intelligence endpoints and internal contracts."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SymbolInfo(BaseModel):
    symbol_id: str
    symbol_type: str  # function | async_function | class | method | import | global
    file_path: str
    name: str
    parent_symbol: Optional[str] = None
    signature: str = ""
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    decorators: List[str] = Field(default_factory=list)
    docstring: Optional[str] = None
    dependencies: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DependencyEdgeInfo(BaseModel):
    source_file: str
    target_file: Optional[str] = None
    target_module: str
    imported_names: List[str] = Field(default_factory=list)
    relationship_type: str = "import"
    line_number: int = 1
    resolution_status: str  # resolved | external | unresolved


class CallEdgeInfo(BaseModel):
    caller_symbol: str
    callee_symbol: str
    callee_display: str
    source_file: str
    target_file: Optional[str] = None
    line_number: int = 1
    resolution_status: str  # resolved | inferred | unresolved
    is_recursive: bool = False
    arg_count: int = 0
    has_star_args: bool = False


class FileNodeSummary(BaseModel):
    path: str
    module_name: str
    language: str
    line_count: int
    size_bytes: int
    is_entry_point: bool
    parse_status: str
    parse_error: Optional[str] = None
    symbol_count: int = 0
    fan_in: int = 0
    fan_out: int = 0


class RepositorySummary(BaseModel):
    repository_id: str
    name: str
    source_type: str
    status: str
    created_at: datetime
    updated_at: datetime
    repo_hash: str
    indexing_duration_ms: int
    total_files: int
    python_files: int
    total_modules: int
    total_functions: int
    total_classes: int
    total_symbols: int
    total_dependencies: int
    total_call_edges: int
    total_chunks: int
    parsing_failures_count: int
    embedding_provider: str
    embedding_model: str
    entry_points: List[str] = Field(default_factory=list)
    circular_dependencies: List[List[str]] = Field(default_factory=list)
    parsing_failures: List[Dict[str, str]] = Field(default_factory=list)
    incremental_stats: Dict[str, Any] = Field(default_factory=dict)


class RepositoryDetailResponse(RepositorySummary):
    files: List[FileNodeSummary] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)


class RepositoryListResponse(BaseModel):
    items: List[RepositorySummary]
    total: int


class SymbolListResponse(BaseModel):
    repository_id: str
    items: List[SymbolInfo]
    total: int


class DependencyGraphResponse(BaseModel):
    repository_id: str
    nodes: List[FileNodeSummary]
    edges: List[DependencyEdgeInfo]
    circular_dependencies: List[List[str]] = Field(default_factory=list)
    highly_connected_modules: List[Dict[str, Any]] = Field(default_factory=list)
    isolated_modules: List[str] = Field(default_factory=list)
    dependency_chains: List[List[str]] = Field(default_factory=list)
    unresolved_imports: List[DependencyEdgeInfo] = Field(default_factory=list)
    external_imports: List[DependencyEdgeInfo] = Field(default_factory=list)


class CallGraphResponse(BaseModel):
    repository_id: str
    edges: List[CallEdgeInfo]
    total: int
    resolved_count: int
    inferred_count: int
    unresolved_count: int
    callers: List[CallEdgeInfo] = Field(default_factory=list)
    callees: List[CallEdgeInfo] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    mode: str = Field(default="hybrid")  # hybrid | semantic | keyword | symbol
    path_prefix: Optional[str] = None
    top_k: int = Field(default=8, ge=1, le=30)


class SearchResultItem(BaseModel):
    chunk_id: str
    file_path: str
    symbol_name: str
    symbol_type: str
    parent_symbol: Optional[str] = None
    start_line: int
    end_line: int
    score: float
    semantic_score: float = 0.0
    keyword_score: float = 0.0
    symbol_score: float = 0.0
    match_reason: str
    snippet: str
    related_symbols: List[str] = Field(default_factory=list)


class SearchResponse(BaseModel):
    repository_id: str
    query: str
    mode: str
    results: List[SearchResultItem]
    total: int


class RepositoryReviewRequest(BaseModel):
    query: Optional[str] = Field(default=None, max_length=500)
    target_files: List[str] = Field(default_factory=list)
    use_llm: bool = Field(default=True)
    max_context_chars: Optional[int] = Field(default=None, ge=2000, le=120_000)


class ContextSelectionItem(BaseModel):
    file_path: str
    symbol_name: str
    symbol_type: str
    start_line: int
    end_line: int
    score: float
    reason: str
    char_count: int
    included: bool = True


class RepositoryContextReport(BaseModel):
    repository_id: str
    query: str
    total_context_chars: int
    max_context_chars: int
    estimated_tokens: int
    selected_files: List[str]
    selected_symbols: List[str]
    items: List[ContextSelectionItem]
    excluded_items: List[ContextSelectionItem] = Field(default_factory=list)
    truncated: bool = False
    # Phase 15 function-scoped context completeness metadata (backward compatible defaults)
    target_function: Optional[str] = None
    target_file: Optional[str] = None
    included_imports: List[str] = Field(default_factory=list)
    callers_included: int = 0
    callees_included: int = 0
    completeness_status: str = "complete"
    truncation_warning: Optional[str] = None
