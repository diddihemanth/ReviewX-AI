"""SQLAlchemy ORM models for Phase 2 Repository Intelligence."""

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Repository(Base):
    """Top-level indexed repository metadata and analysis summary."""

    __tablename__ = "repositories"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="zip")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="indexed", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    repo_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    indexing_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    total_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    python_files: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_modules: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_functions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_classes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_symbols: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_dependencies: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_call_edges: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parsing_failures_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    embedding_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    embedding_model: Mapped[str] = mapped_column(String(80), nullable=False, default="tfidf-lsa-local-v1")

    summary_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    entry_points_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    circular_dependencies_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    parsing_failures_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    last_context_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    incremental_stats_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class RepositoryFile(Base):
    """Single source file stored once per repository (canonical source of truth)."""

    __tablename__ = "repository_files"
    __table_args__ = (
        UniqueConstraint("repository_id", "path", name="uq_repo_file_path"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    path: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    module_name: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="python")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_entry_point: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_status: Mapped[str] = mapped_column(String(24), nullable=False, default="ok")
    parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)


class CodeSymbol(Base):
    """Extracted function, class, method, import, or global symbol."""

    __tablename__ = "code_symbols"
    __table_args__ = (
        Index("ix_symbol_repo_file", "repository_id", "file_path"),
        Index("ix_symbol_repo_type", "repository_id", "symbol_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    symbol_id: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    symbol_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    file_path: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    parent_symbol: Mapped[str | None] = mapped_column(String(240), nullable=True)
    signature: Mapped[str] = mapped_column(Text, nullable=False, default="")
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    decorators_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    docstring: Mapped[str | None] = mapped_column(Text, nullable=True)
    dependencies_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class DependencyEdge(Base):
    """Directed file-level dependency or import edge."""

    __tablename__ = "dependency_edges"
    __table_args__ = (
        Index("ix_dep_repo_src", "repository_id", "source_file"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_file: Mapped[str] = mapped_column(String(320), nullable=False)
    target_file: Mapped[str | None] = mapped_column(String(320), nullable=True)
    target_module: Mapped[str] = mapped_column(String(240), nullable=False)
    imported_names_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    relationship_type: Mapped[str] = mapped_column(String(40), nullable=False, default="import")
    line_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    resolution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="resolved")


class CallGraphEdge(Base):
    """Directed caller -> callee call graph edge."""

    __tablename__ = "call_graph_edges"
    __table_args__ = (
        Index("ix_call_repo_caller", "repository_id", "caller_symbol"),
        Index("ix_call_repo_callee", "repository_id", "callee_symbol"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    caller_symbol: Mapped[str] = mapped_column(String(320), nullable=False)
    callee_symbol: Mapped[str] = mapped_column(String(320), nullable=False)
    callee_display: Mapped[str] = mapped_column(String(240), nullable=False)
    source_file: Mapped[str] = mapped_column(String(320), nullable=False)
    target_file: Mapped[str | None] = mapped_column(String(320), nullable=True)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    resolution_status: Mapped[str] = mapped_column(String(24), nullable=False, default="resolved")
    is_recursive: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    arg_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_star_args: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CodeChunk(Base):
    """Semantic code chunk referencing canonical source file lines plus embedding metadata."""

    __tablename__ = "code_chunks"
    __table_args__ = (
        UniqueConstraint("repository_id", "chunk_id", name="uq_repo_chunk_id"),
        Index("ix_chunk_repo_file", "repository_id", "file_path"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repository_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_id: Mapped[str] = mapped_column(String(160), nullable=False)
    file_path: Mapped[str] = mapped_column(String(320), nullable=False)
    parent_module: Mapped[str] = mapped_column(String(240), nullable=False)
    symbol_name: Mapped[str] = mapped_column(String(200), nullable=False)
    symbol_type: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_symbol: Mapped[str | None] = mapped_column(String(240), nullable=True)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    related_symbols_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    embedding_model: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
