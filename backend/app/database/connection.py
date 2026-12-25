"""SQLAlchemy engine and session factory (SQLite default, PostgreSQL-ready)."""

from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


def normalize_database_url(database_url: str) -> str:
    """Normalize managed-hosting PostgreSQL URLs to SQLAlchemy psycopg3 dialect."""
    raw = (database_url or "").strip()
    if raw.startswith("postgres://"):
        return "postgresql+psycopg://" + raw[len("postgres://") :]
    if raw.startswith("postgresql://") and "+psycopg" not in raw and "+asyncpg" not in raw:
        return "postgresql+psycopg://" + raw[len("postgresql://") :]
    return raw


def _build_engine(database_url: str):
    normalized_url = normalize_database_url(database_url)
    is_sqlite = normalized_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(
        normalized_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
    )
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


settings = get_settings()
engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def _run_safe_migrations(target_engine) -> None:
    """Apply additive, non-destructive schema updates across Phases 1-6."""
    inspector = inspect(target_engine)
    table_names = set(inspector.get_table_names())
    statements: list[str] = []

    if "reviews" in table_names:
        existing_cols = {col["name"] for col in inspector.get_columns("reviews")}
        if "repository_id" not in existing_cols:
            statements.append("ALTER TABLE reviews ADD COLUMN repository_id VARCHAR(64)")

    if "datasets" in table_names:
        ds_cols = {col["name"] for col in inspector.get_columns("datasets")}
        ds_additions = [
            ("source_url", "VARCHAR(320) DEFAULT ''"),
            ("buggy_revision", "VARCHAR(80) DEFAULT ''"),
            ("fixed_revision", "VARCHAR(80) DEFAULT ''"),
            ("buggy_checksum", "VARCHAR(64) DEFAULT ''"),
            ("fixed_checksum", "VARCHAR(64) DEFAULT ''"),
            ("validation_status", "VARCHAR(32) DEFAULT 'validated'"),
            ("acquisition_timestamp", "VARCHAR(64) DEFAULT ''"),
            ("ambiguous_defect_count", "INTEGER DEFAULT 0"),
            ("fixed_code_excluded", "INTEGER DEFAULT 1"),
        ]
        for col_name, col_def in ds_additions:
            if col_name not in ds_cols:
                statements.append(f"ALTER TABLE datasets ADD COLUMN {col_name} {col_def}")

    if "dataset_defects" in table_names:
        dd_cols = {col["name"] for col in inspector.get_columns("dataset_defects")}
        dd_additions = [
            ("ambiguous", "INTEGER DEFAULT 0"),
            ("mapping_confidence", "FLOAT DEFAULT 1.0"),
            ("modified_function", "VARCHAR(160)"),
            ("exclude_from_strict", "INTEGER DEFAULT 0"),
            ("ambiguity_reason", "TEXT DEFAULT ''"),
        ]
        for col_name, col_def in dd_additions:
            if col_name not in dd_cols:
                statements.append(f"ALTER TABLE dataset_defects ADD COLUMN {col_name} {col_def}")

    if statements:
        with target_engine.begin() as conn:
            for stmt in statements:
                conn.execute(text(stmt))


def init_db() -> None:
    """Create database tables if they do not exist and apply safe additive migrations."""
    from app.models import benchmark as _benchmark_models  # noqa: F401
    from app.models import multi_agent as _multi_agent_models  # noqa: F401
    from app.models import repository as _repository_models  # noqa: F401
    from app.models import review as _review_models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _run_safe_migrations(engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
