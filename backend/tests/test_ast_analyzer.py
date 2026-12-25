"""Tests for AST static analyzer covering defects and complexity metrics."""

from app.analyzers.ast_analyzer import analyze_file_ast
from app.utils.file_handler import ExtractedFile


def _make_file(path: str, code: str) -> ExtractedFile:
    return ExtractedFile(
        path=path,
        content=code,
        size_bytes=len(code.encode("utf-8")),
        line_count=len(code.splitlines()),
    )


def test_detects_syntax_error():
    res = analyze_file_ast(_make_file("broken.py", "def foo(:\n    pass\n"))
    assert res.parse_ok is False
    assert any(f.rule_id == "AST-SYNTAX-ERROR" for f in res.findings)


def test_detects_eval_and_shell_injection_and_sqli():
    code = """import sqlite3, subprocess
def bad(conn, user, folder, payload):
    q = f"SELECT * FROM users WHERE name = '{user}'"
    conn.execute(q)
    subprocess.run(f"ls {folder}", shell=True)
    return eval(payload)
"""
    res = analyze_file_ast(_make_file("sec.py", code))
    rules = {f.rule_id for f in res.findings}
    assert "AST-SQLI" in rules
    assert "AST-SHELL-INJECTION" in rules
    assert "AST-DANGEROUS-EVAL" in rules


def test_detects_weak_hash_and_unsafe_deserialization():
    code = """import hashlib, pickle, yaml
def f(data, raw):
    h = hashlib.md5(raw).hexdigest()
    obj = pickle.loads(data)
    cfg = yaml.load(raw)
    return h, obj, cfg
"""
    res = analyze_file_ast(_make_file("crypto.py", code))
    rules = {f.rule_id for f in res.findings}
    assert "AST-WEAK-HASH" in rules
    assert "AST-UNSAFE-DESERIALIZE" in rules
    assert "AST-YAML-LOAD" in rules


def test_detects_conditional_bugs():
    code = """def check(tier, score, value):
    if tier == "gold" or "platinum":
        pass
    if score >= 50:
        return "mid"
    elif score >= 85:
        return "high"
    if value > 0 or value <= 100:
        return True
    return False
"""
    res = analyze_file_ast(_make_file("conds.py", code))
    rules = {f.rule_id for f in res.findings}
    assert "AST-TRUTHY-OR" in rules
    assert "AST-SHADOWED-ELIF" in rules
    assert "AST-TAUTOLOGY-RANGE" in rules


def test_detects_unreachable_mutable_default_and_uninitialized_var():
    code = """def helper(x, items=[]):
    if x > 0:
        val = x * 2
    return val
    return 0
"""
    res = analyze_file_ast(_make_file("qual.py", code))
    rules = {f.rule_id for f in res.findings}
    assert "AST-MUTABLE-DEFAULT" in rules
    assert "AST-UNINITIALIZED-VAR" in rules
    assert "AST-UNREACHABLE" in rules


def test_detects_division_by_zero_risks_and_undefined_name():
    code = """def calc(nums, divisor):
    a = 10 / 0
    b = sum(nums) / len(nums)
    c = 100 / divisor
    return a + b + c + missing_var
"""
    res = analyze_file_ast(_make_file("runtime.py", code))
    rules = {f.rule_id for f in res.findings}
    assert "AST-DIV-BY-ZERO-CONST" in rules
    assert "AST-DIV-BY-ZERO-LEN" in rules
    assert "AST-DIV-BY-ZERO-PARAM" in rules
    assert "AST-UNDEFINED-NAME" in rules


def test_detects_bare_and_silent_except_and_nested_loops():
    code = """def process(items):
    try:
        x = int("1")
    except:
        pass
    try:
        y = int("2")
    except Exception:
        pass
    dups = []
    for i in range(len(items)):
        for j in range(len(items)):
            if i != j and items[i] == items[j] and items[i] not in dups:
                dups.append(items[i])
    return dups
"""
    res = analyze_file_ast(_make_file("err.py", code))
    rules = {f.rule_id for f in res.findings}
    assert "AST-BARE-EXCEPT" in rules
    assert "AST-SILENT-EXCEPT" in rules
    assert "AST-INEFFICIENT-LOOP" in rules
    assert res.complexity.functions == 1
    assert res.complexity.max_nesting_depth >= 2
