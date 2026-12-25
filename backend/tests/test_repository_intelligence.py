"""Comprehensive automated tests for Phase 2 Repository Intelligence & Cross-File Analysis."""

import io
import json
from pathlib import Path
import zipfile

from sqlalchemy import create_engine, inspect, text

from app.analyzers.static_analyzer import run_static_analysis
from app.database.connection import Base, _run_safe_migrations
from app.repository_intelligence.call_graph import build_call_graph
from app.repository_intelligence.code_chunker import build_chunks_for_file
from app.repository_intelligence.dependency_graph import analyze_dependency_graph
from app.repository_intelligence.file_indexer import index_files
from app.repository_intelligence.import_resolver import resolve_imports
from app.repository_intelligence.intelligence_service import (
    analyze_and_index_repository,
    get_repository_symbols,
    run_repository_aware_review,
    search_repository,
)
from app.repository_intelligence.repository_context import build_repository_context
from app.repository_intelligence.repository_parser import parse_repository
from app.repository_intelligence.symbol_extractor import extract_symbols_for_module
from app.schemas.repository import FileNodeSummary
from app.services.llm_service import LLMProvider
from app.utils.file_handler import ExtractedFile, load_sample_project_files


def _ef(path: str, code: str) -> ExtractedFile:
    return ExtractedFile(
        path=path,
        content=code,
        size_bytes=len(code.encode("utf-8")),
        line_count=len(code.splitlines()),
    )


def _zip_of(files: list[tuple[str, str]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, content in files:
            zf.writestr(path, content)
    return buf.getvalue()


class _CrossFileStubLLM(LLMProvider):
    provider_name = "stub-cross"

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def model_name(self) -> str:
        return "stub-cross-v1"

    def generate_review_json(self, prompt: str) -> str:
        assert "CROSS-FILE CALL RELATIONSHIPS" in prompt
        return json.dumps(
            {
                "summary": "Detected cross-file defects and filtered invalid references.",
                "findings": [
                    {
                        "title": "Unchecked None return from authenticate_user",
                        "explanation": "authenticate_user returns None on bad token, causing TypeError in process_payment.",
                        "severity": "High",
                        "category": "Runtime Exception",
                        "file_path": "app/payment_service.py",
                        "line_start": 16,
                        "line_end": 17,
                        "why_problematic": "Subscripting None crashes payment flow.",
                        "suggested_fix": "Check `if user is None: raise PermissionError(...)`.",
                        "confidence": 0.94,
                        "verification_status": "verified",
                        "is_cross_file": True,
                        "related_files": ["app/payment_service.py", "app/user_service.py"],
                        "related_symbols": ["app.payment_service.process_payment", "app.user_service.authenticate_user"],
                        "evidence": ["authenticate_user returns None on line 16 of app/user_service.py"],
                    },
                    {
                        "title": "Fabricated path hallucination",
                        "explanation": "Points to a file not in repository.",
                        "severity": "Critical",
                        "category": "Security Vulnerability",
                        "file_path": "app/does_not_exist.py",
                        "line_start": 10,
                        "why_problematic": "Invalid.",
                        "suggested_fix": "Ignore.",
                        "confidence": 0.9,
                    },
                ],
            }
        )


def test_parser_handles_malformed_file_gracefully():
    files = index_files([_ef("app/ok.py", "def add(a, b):\n    return a + b\n"), _ef("app/bad.py", "def broken(:\n")])
    repo = parse_repository("test-repo", files)
    assert repo.modules["app/ok.py"].parse_status == "ok"
    assert repo.modules["app/bad.py"].parse_status == "syntax_error"
    assert len(repo.parsing_failures) == 1


def test_symbol_extraction_and_return_contracts():
    code = '''"""Service module."""
from typing import Optional

API_VERSION = "1.0"

class UserManager:
    """Manages users."""

    @staticmethod
    def find_user(user_id: int) -> Optional[dict]:
        """Lookup user."""
        if user_id <= 0:
            return None
        return {"id": user_id}

def compute_tax(amount: float, rate: float = 0.1) -> float:
    return amount * rate
'''
    parsed = parse_repository("sym-repo", index_files([_ef("app/svc.py", code)]))
    syms = extract_symbols_for_module(parsed.modules["app/svc.py"])
    by_id = {s.symbol_id: s for s in syms}

    assert "app.svc.UserManager" in by_id
    assert "app.svc.UserManager.find_user" in by_id
    assert "app.svc.compute_tax" in by_id
    assert "app.svc.API_VERSION" in by_id

    find_user = by_id["app.svc.UserManager.find_user"]
    assert find_user.decorators == ["@staticmethod"]
    assert find_user.docstring == "Lookup user."
    assert find_user.metadata["can_return_none"] is True

    tax = by_id["app.svc.compute_tax"]
    assert tax.metadata["min_args"] == 1
    assert tax.metadata["max_args"] == 2
    assert tax.metadata["can_return_none"] is False


def test_import_resolution_circular_deps_and_call_graph():
    files = index_files(
        [
            _ef("app/__init__.py", ""),
            _ef(
                "app/a.py",
                "import json\nfrom .b import helper_b\nfrom .missing_mod import nope\n\ndef entry():\n    return helper_b(1)\n\ndef fact(n):\n    return 1 if n <= 1 else n * fact(n - 1)\n",
            ),
            _ef(
                "app/b.py",
                "from app.a import entry\n\ndef helper_b(x):\n    return x + 1\n",
            ),
        ]
    )
    repo = parse_repository("graph-repo", files)
    edges, bindings = resolve_imports(repo)

    statuses = {(e.source_file, e.target_module): e.resolution_status for e in edges}
    assert statuses[("app/a.py", "json")] == "external"
    assert statuses[("app/a.py", "app.b")] == "resolved"
    assert statuses[("app/a.py", "app.missing_mod")] == "unresolved"
    assert statuses[("app/b.py", "app.a")] == "resolved"

    nodes = [
        FileNodeSummary(
            path=f.path,
            module_name=f.module_name,
            language=f.language,
            line_count=f.line_count,
            size_bytes=f.size_bytes,
            is_entry_point=f.is_entry_point,
            parse_status="ok",
        )
        for f in files
    ]
    analysis = analyze_dependency_graph(nodes, edges)
    assert len(analysis.circular_dependencies) == 1
    assert "app/a.py" in analysis.circular_dependencies[0]
    assert "app/b.py" in analysis.circular_dependencies[0]
    assert len(analysis.unresolved_imports) == 1

    symbols = []
    for m in repo.modules.values():
        symbols.extend(extract_symbols_for_module(m))
    call_edges = build_call_graph(repo, symbols, bindings)
    assert any(
        e.caller_symbol == "app.a.entry"
        and e.callee_symbol == "app.b.helper_b"
        and e.resolution_status == "resolved"
        for e in call_edges
    )
    assert any(e.caller_symbol == "app.a.fact" and e.is_recursive for e in call_edges)


def test_code_chunker_splits_oversized_symbol():
    body = "\n".join(f"    x_{i} = {i}" for i in range(180))
    code = f"def giant_function():\n{body}\n    return x_0\n"
    meta = index_files([_ef("app/big.py", code)])[0]
    parsed = parse_repository("chunk-repo", [meta])
    syms = extract_symbols_for_module(parsed.modules["app/big.py"])
    chunks = build_chunks_for_file(meta, syms, max_chunk_chars=500)
    assert len(chunks) > 2
    assert all(c.symbol_name == "giant_function" for c in chunks)
    assert chunks[0].start_line == 1
    assert chunks[-1].end_line == meta.line_count


def test_semantic_search_context_budget_and_incremental_indexing(test_settings, db_session):
    v1_files = [
        _ef(
            "app/auth.py",
            "def validate_permissions(user_role: str) -> bool:\n    '''Validate user permissions before billing.'''\n    return user_role == 'admin'\n",
        ),
        _ef(
            "app/billing.py",
            "from app.auth import validate_permissions\n\ndef update_billing_plan(role: str, amount: float) -> float:\n    '''Update customer billing plan.'''\n    if not validate_permissions(role):\n        raise PermissionError('denied')\n    return amount\n",
        ),
        _ef(
            "app/unrelated.py",
            "def format_banner(title: str) -> str:\n    return f'*** {title} ***'\n",
        ),
    ]
    detail1 = analyze_and_index_repository(
        db=db_session,
        files=v1_files,
        name="IncRepo",
        source_type="zip",
        settings=test_settings,
    )
    assert detail1.python_files == 3

    # Search test across modes + path filter
    res = search_repository(
        db=db_session,
        repository_id=detail1.repository_id,
        query="validate user permissions before billing",
        settings=test_settings,
        mode="hybrid",
        top_k=3,
    )
    assert res is not None and len(res.results) >= 1
    assert res.results[0].file_path in ("app/auth.py", "app/billing.py")

    filtered = search_repository(
        db=db_session,
        repository_id=detail1.repository_id,
        query="billing",
        settings=test_settings,
        mode="keyword",
        path_prefix="app/billing.py",
    )
    assert filtered is not None
    assert all(r.file_path == "app/billing.py" for r in filtered.results)

    # Strict context budget enforcement
    tight_ctx = build_repository_context(
        db=db_session,
        repository_id=detail1.repository_id,
        settings=test_settings,
        query="billing permissions",
        target_files=["app/billing.py"],
        max_context_chars=450,
    )
    assert tight_ctx.report.total_context_chars <= 450
    assert tight_ctx.report.truncated is True
    assert len(tight_ctx.report.excluded_items) >= 1

    # Incremental re-index: modify 1 file, keep 1 unchanged, remove 1, add 1
    v2_files = [
        v1_files[0],  # unchanged
        _ef("app/billing.py", v1_files[1].content + "\n# changed\n"),  # modified
        _ef("app/audit.py", "def record_event(name: str) -> str:\n    return name\n"),  # added
    ]
    detail2 = analyze_and_index_repository(
        db=db_session,
        files=v2_files,
        name="IncRepo",
        source_type="zip",
        settings=test_settings,
        existing_repository_id=detail1.repository_id,
    )
    assert detail2.repository_id == detail1.repository_id
    stats = detail2.incremental_stats
    assert stats["unchanged"] == 1
    assert stats["modified"] == 1
    assert stats["added"] == 1
    assert stats["removed"] == 1
    # Stale removed file symbols must be gone
    old_syms, _ = get_repository_symbols(db_session, detail2.repository_id, file_path="app/unrelated.py")
    assert old_syms == []


def test_cross_file_benchmark_improves_recall_over_single_file(test_settings, db_session):
    """Benchmark single-file AST vs repository-aware cross-file analysis on ground_truth.json."""
    gt_path = Path(__file__).resolve().parents[2] / "sample_project" / "ground_truth.json"
    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    expected_cf = gt["cross_file_defects"]
    assert len(expected_cf) == 3

    sample_files = load_sample_project_files(test_settings.sample_project_dir, test_settings)
    assert all("ground_truth" not in f.path for f in sample_files)

    # Baseline: Phase 1 single-file AST only
    single_file_findings, _, _, _ = run_static_analysis(sample_files, test_settings)
    single_cf_hits = [f for f in single_file_findings if f.rule_id and f.rule_id.startswith("CF-")]

    # Phase 2: Repository Intelligence + Cross-File Analysis
    repo = analyze_and_index_repository(
        db=db_session,
        files=sample_files,
        name="Sample Repo Benchmark",
        source_type="sample",
        settings=test_settings,
    )
    report = run_repository_aware_review(
        db=db_session,
        repository_id=repo.repository_id,
        settings=test_settings,
        use_llm=False,
    )
    assert report is not None
    assert report.repository_id == repo.repository_id
    assert report.repository_context is not None

    cf_rules = {f.rule_id for f in report.findings if f.is_cross_file}
    assert "CF-UNCHECKED-NONE-RETURN" in cf_rules
    assert "CF-SIGNATURE-MISMATCH" in cf_rules
    assert "CF-FALSE-SUCCESS-ON-ERROR" in cf_rules
    # Circular import is an observation, NOT reported as a defect finding
    assert len(repo.circular_dependencies) >= 1
    assert not any("circular" in f.title.lower() for f in report.findings)
    # Repository intelligence detected strictly more cross-file defects than single-file AST (3 vs 0)
    assert len(cf_rules) > len(single_cf_hits)


def test_cross_file_llm_validates_paths_and_merges(test_settings, db_session):
    sample_files = load_sample_project_files(test_settings.sample_project_dir, test_settings)
    repo = analyze_and_index_repository(
        db=db_session,
        files=sample_files,
        name="LLM Cross Test",
        source_type="sample",
        settings=test_settings,
    )
    report = run_repository_aware_review(
        db=db_session,
        repository_id=repo.repository_id,
        settings=test_settings,
        use_llm=True,
        provider_override=_CrossFileStubLLM(test_settings),
    )
    assert report is not None
    assert report.llm_used is True
    assert all(f.file_path != "app/does_not_exist.py" for f in report.findings)
    assert any("non-existent file path" in w for w in report.warnings)


def test_safe_non_destructive_migration_adds_repository_id(tmp_path: Path):
    """Ensure a Phase 1 SQLite DB without reviews.repository_id migrates safely without data loss."""
    db_file = tmp_path / "phase1_legacy.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE reviews (id VARCHAR(64) PRIMARY KEY, submission_type VARCHAR(32), "
                "project_name VARCHAR(120))"
            )
        )
        conn.execute(
            text("INSERT INTO reviews (id, submission_type, project_name) VALUES ('rev-1', 'code', 'Legacy')")
        )

    Base.metadata.create_all(bind=engine)
    _run_safe_migrations(engine)

    cols = {c["name"] for c in inspect(engine).get_columns("reviews")}
    assert "repository_id" in cols
    with engine.connect() as conn:
        row = conn.execute(text("SELECT id, project_name FROM reviews WHERE id='rev-1'")).fetchone()
        assert row is not None and row[1] == "Legacy"
    engine.dispose()


def test_repository_api_endpoints_and_security(client):
    # Reject non-ZIP upload
    bad = client.post(
        "/api/repositories/analyze",
        files={"file": ("notzip.py", b"x = 1", "text/plain")},
    )
    assert bad.status_code == 400

    # Reject ZIP path traversal
    evil_zip = _zip_of([("../escape.py", "x = 1\n")])
    traversal = client.post(
        "/api/repositories/analyze",
        files={"file": ("evil.zip", evil_zip, "application/zip")},
    )
    assert traversal.status_code == 400

    # Analyze sample repository via API
    created = client.post("/api/repositories/analyze-sample")
    assert created.status_code == 201
    repo = created.json()
    repo_id = repo["repository_id"]
    assert repo["python_files"] == 7

    # List & get detail
    listed = client.get("/api/repositories")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    detail = client.get(f"/api/repositories/{repo_id}")
    assert detail.status_code == 200

    # Symbols, dependencies, call graph
    syms = client.get(f"/api/repositories/{repo_id}/symbols?symbol_type=function")
    assert syms.status_code == 200
    assert syms.json()["total"] >= 10

    deps = client.get(f"/api/repositories/{repo_id}/dependencies")
    assert deps.status_code == 200
    assert len(deps.json()["circular_dependencies"]) >= 1

    cg = client.get(f"/api/repositories/{repo_id}/call-graph?symbol=authenticate_user")
    assert cg.status_code == 200
    assert len(cg.json()["callers"]) >= 1

    # Search
    search = client.post(
        f"/api/repositories/{repo_id}/search",
        json={"query": "payment authenticate user", "mode": "hybrid", "top_k": 5},
    )
    assert search.status_code == 200
    assert search.json()["total"] >= 1

    # Path traversal blocked on file content endpoint
    bad_file = client.get(f"/api/repositories/{repo_id}/files/content?path=../../etc/passwd")
    assert bad_file.status_code == 400

    # Cross-file review & context endpoint
    rev = client.post(f"/api/repositories/{repo_id}/review", json={"use_llm": False})
    assert rev.status_code == 201
    rev_body = rev.json()
    assert rev_body["repository_id"] == repo_id
    assert any(f["is_cross_file"] for f in rev_body["findings"])

    ctx = client.get(f"/api/repositories/{repo_id}/context")
    assert ctx.status_code == 200
    assert ctx.json()["total_context_chars"] > 0

    # Delete repository
    deleted = client.delete(f"/api/repositories/{repo_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/repositories/{repo_id}").status_code == 404
