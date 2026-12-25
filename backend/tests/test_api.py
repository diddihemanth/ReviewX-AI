"""End-to-end API route tests covering submissions, history, dashboard, and health."""

import io
import zipfile


def test_health_and_settings_never_leak_keys(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["llm_configured"] is False

    settings = client.get("/api/settings/status")
    assert settings.status_code == 200
    payload = settings.json()
    assert "gemini_api_key" not in payload
    assert "openai_api_key" not in payload
    assert "anthropic_api_key" not in payload
    assert payload["sample_project_available"] is True
    assert payload["sample_file_count"] == 7


def test_dashboard_empty_state(client):
    res = client.get("/api/dashboard/stats")
    assert res.status_code == 200
    data = res.json()
    assert data["total_reviews"] == 0
    assert data["total_issues_detected"] == 0
    assert data["recent_reviews"] == []


def test_review_code_upload_repository_and_history(client):
    # 1. Code snippet endpoint
    code_resp = client.post(
        "/api/reviews/code",
        json={
            "code": "def run(x):\n    return eval(x)\n",
            "filename": "runner.py",
            "project_name": "Eval Check",
            "use_llm": False,
        },
    )
    assert code_resp.status_code == 201
    r1 = code_resp.json()
    assert r1["severity_counts"]["Critical"] >= 1
    assert r1["findings"][0]["id"] == "RX-001"

    # 2. Single file upload endpoint
    up_resp = client.post(
        "/api/reviews/upload",
        files={"file": ("check.py", b"def f(a=[]):\n    return a\n", "text/x-python")},
        data={"project_name": "Upload Check", "use_llm": "false"},
    )
    assert up_resp.status_code == 201
    assert up_resp.json()["total_findings"] >= 1

    # Reject non-Python upload
    bad_up = client.post(
        "/api/reviews/upload",
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert bad_up.status_code == 400

    # 3. ZIP repository upload endpoint
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("repo/app.py", "def g(items):\n    return sum(items) / len(items)\n")
    zip_resp = client.post(
        "/api/reviews/repository",
        files={"file": ("repo.zip", buf.getvalue(), "application/zip")},
        data={"project_name": "Repo Check", "use_llm": "false"},
    )
    assert zip_resp.status_code == 201
    assert zip_resp.json()["files_analyzed"] == 1

    # Reject unsafe ZIP path traversal
    bad_buf = io.BytesIO()
    with zipfile.ZipFile(bad_buf, "w") as zf:
        zf.writestr("../escape.py", "x = 1\n")
    bad_zip = client.post(
        "/api/reviews/repository",
        files={"file": ("bad.zip", bad_buf.getvalue(), "application/zip")},
    )
    assert bad_zip.status_code == 400

    # 4. History & detail fetch & compare
    hist = client.get("/api/reviews/history")
    assert hist.status_code == 200
    assert hist.json()["total"] == 3

    detail = client.get(f"/api/reviews/{r1['review_id']}")
    assert detail.status_code == 200
    assert detail.json()["review_id"] == r1["review_id"]

    not_found = client.get("/api/reviews/rev-does-not-exist")
    assert not_found.status_code == 404

    ids = [i["review_id"] for i in hist.json()["items"]]
    comp = client.get(f"/api/reviews/compare?left={ids[0]}&right={ids[1]}")
    assert comp.status_code == 200

    # 5. Dashboard reflects real persisted stats
    stats = client.get("/api/dashboard/stats")
    assert stats.status_code == 200
    assert stats.json()["total_reviews"] == 3
    assert stats.json()["total_issues_detected"] >= 3
