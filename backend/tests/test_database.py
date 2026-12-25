"""Tests for SQLAlchemy persistence, review history, comparisons, and dashboard stats."""

from app.services.review_service import (
    compare_reviews,
    delete_review_by_id,
    execute_review_pipeline,
    get_dashboard_stats,
    get_review_by_id,
    list_review_history,
)
from app.utils.file_handler import ExtractedFile


def test_database_persistence_history_and_comparison(test_settings, db_session):
    bad_code = "def div(x):\n    return 1 / 0\n"
    clean_code = "def add(a, b):\n    return a + b\n"

    r1 = execute_review_pipeline(
        db=db_session,
        files=[ExtractedFile(path="a.py", content=bad_code, size_bytes=len(bad_code), line_count=2)],
        submission_type="code",
        project_name="Run One",
        settings=test_settings,
        use_llm=False,
    )
    r2 = execute_review_pipeline(
        db=db_session,
        files=[ExtractedFile(path="a.py", content=clean_code, size_bytes=len(clean_code), line_count=2)],
        submission_type="code",
        project_name="Run Two",
        settings=test_settings,
        use_llm=False,
    )

    fetched = get_review_by_id(db_session, r1.review_id)
    assert fetched is not None
    assert fetched.project_name == "Run One"
    assert fetched.total_findings >= 1

    items, total = list_review_history(db_session)
    assert total == 2
    assert items[0].review_id == r2.review_id  # newest first

    comp = compare_reviews(db_session, r1.review_id, r2.review_id)
    assert comp is not None
    assert comp.delta_total_findings < 0
    assert comp.delta_health_score > 0

    stats = get_dashboard_stats(db_session)
    assert stats.total_reviews == 2
    assert stats.total_issues_detected == r1.total_findings + r2.total_findings

    assert delete_review_by_id(db_session, r1.review_id) is True
    assert get_review_by_id(db_session, r1.review_id) is None
