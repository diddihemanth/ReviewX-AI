"""Tests for file upload validation, ZIP traversal safety, and secret redaction."""

import io
import zipfile

import pytest

from app.core.security import redact_secrets
from app.utils.file_handler import (
    FileValidationError,
    extract_python_files_from_zip,
    normalize_relative_path,
    validate_single_file,
)


def _build_zip(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


def test_validate_single_file_rejects_non_python(test_settings):
    with pytest.raises(FileValidationError):
        validate_single_file("script.js", b"console.log(1);", test_settings)


def test_validate_single_file_rejects_empty_and_binary(test_settings):
    with pytest.raises(FileValidationError):
        validate_single_file("empty.py", b"", test_settings)
    with pytest.raises(FileValidationError):
        validate_single_file("bin.py", b"print('a')\x00\x01", test_settings)


def test_validate_single_file_rejects_oversize(test_settings):
    huge = b"x = 1\n" * 300_000  # > 1 MB test limit
    with pytest.raises(FileValidationError):
        validate_single_file("big.py", huge, test_settings)


def test_normalize_path_blocks_traversal_and_absolute():
    for bad in ("../evil.py", "app/../../secret.py", "/etc/passwd", "C:\\Windows\\a.py", "a\x00b.py"):
        with pytest.raises(FileValidationError):
            normalize_relative_path(bad)


def test_zip_blocks_path_traversal(test_settings):
    zip_bytes = _build_zip([("../../evil.py", b"print('pwn')")])
    with pytest.raises(FileValidationError, match="traversal"):
        extract_python_files_from_zip(zip_bytes, test_settings)


def test_zip_blocks_symlinks(test_settings):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.py")
        info.create_system = 3  # Unix
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(FileValidationError, match="symbolic link"):
        extract_python_files_from_zip(buf.getvalue(), test_settings)


def test_zip_extracts_valid_repo_and_strips_wrapper_and_ground_truth(test_settings):
    zip_bytes = _build_zip(
        [
            ("myrepo-main/app/auth.py", b"def login():\n    return True\n"),
            ("myrepo-main/app/utils.py", b"def add(a, b):\n    return a + b\n"),
            ("myrepo-main/ground_truth.json", b'{"defects": []}'),
            ("myrepo-main/README.md", b"# ignored"),
            ("myrepo-main/__pycache__/auth.cpython-314.pyc", b"\x00\x01"),
        ]
    )
    files, warnings = extract_python_files_from_zip(zip_bytes, test_settings)
    paths = [f.path for f in files]
    assert paths == ["app/auth.py", "app/utils.py"]
    assert any("ground_truth.json" in w for w in warnings)


def test_secret_redaction():
    src = 'API_KEY = "supersecretvalue123"\nKEY2 = "sk-1234567890abcdefghijklmnop"\n'
    redacted, count = redact_secrets(src)
    assert count >= 2
    assert "supersecretvalue123" not in redacted
    assert "sk-1234567890abcdefghijklmnop" not in redacted
