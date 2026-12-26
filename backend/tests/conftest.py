"""Shared pytest fixtures providing isolated SQLite test databases and client."""

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings, get_settings
from app.database.connection import Base, get_db
from app.main import create_app


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_reviewx.db"
    sample_dir = BACKEND_ROOT.parent / "sample_project" / "app"
    return Settings(
        app_name="ReviewX AI Test",
        app_env="test",
        database_url=f"sqlite:///{db_file.as_posix()}",
        gemini_api_key="",
        enable_public_live_llm=True,
        enable_semgrep=False,
        sample_project_dir=sample_dir,
        max_upload_size_mb=1,
        max_zip_files=20,
        max_zip_uncompressed_mb=2,
    )


@pytest.fixture
def db_session(test_settings: Settings):
    engine = create_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(test_settings: Settings, db_session):
    app = create_app()

    def _override_db():
        yield db_session

    def _override_settings():
        return test_settings

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings

    with TestClient(app) as test_client:
        yield test_client
