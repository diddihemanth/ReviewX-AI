"""Safe source file validation, hashing, and ZIP extraction utilities.

Never executes uploaded code and strictly guards against path traversal,
ZIP bombs, symlinks, and disallowed file extensions.
"""

from dataclasses import dataclass
import hashlib
import io
from pathlib import Path, PurePosixPath
import stat
from typing import Dict, List, Set
import zipfile

from app.core.config import Settings


IGNORED_DIRS: Set[str] = {
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    ".pytest_cache",
    ".mypy_cache",
    "dist",
    "build",
    ".tox",
    ".eggs",
}

EXCLUDED_GROUND_TRUTH_NAMES: Set[str] = {
    "ground_truth.json",
    "ground_truth.yaml",
    "ground_truth.yml",
    "ground_truth.md",
}


class FileValidationError(ValueError):
    """Raised when uploaded source files or archives fail security checks."""


@dataclass
class ExtractedFile:
    """Validated in-memory Python source file."""

    path: str
    content: str
    size_bytes: int
    line_count: int


def normalize_relative_path(raw_path: str) -> str:
    """Normalize and validate a relative POSIX-style path, blocking traversal."""
    if not raw_path or "\x00" in raw_path:
        raise FileValidationError("Invalid empty or null-byte file path.")

    replaced = raw_path.replace("\\", "/").strip()

    # Block Windows drive letters like C:/foo and absolute POSIX paths
    if replaced.startswith("/") or (len(replaced) >= 2 and replaced[1] == ":"):
        raise FileValidationError(f"Absolute path not permitted: {raw_path}")

    posix = PurePosixPath(replaced)
    parts = posix.parts
    if not parts:
        raise FileValidationError(f"Empty path not permitted: {raw_path}")

    for part in parts:
        if part in ("..", ""):
            raise FileValidationError(f"Path traversal detected: {raw_path}")
        if part == ".":
            continue

    normalized = "/".join(p for p in parts if p not in (".", ""))
    if not normalized or normalized.startswith("/"):
        raise FileValidationError(f"Invalid normalized path: {raw_path}")
    return normalized


def validate_python_extension(filename: str) -> None:
    """Ensure the filename ends with .py (case-insensitive check rejected if non-py)."""
    if not filename or not filename.lower().endswith(".py"):
        raise FileValidationError(
            f"Unsupported file type for '{filename}'. Only Python (.py) files are accepted."
        )


def decode_source_bytes(raw: bytes, max_chars: int, label: str) -> str:
    """Decode uploaded bytes as UTF-8 (with replacement disabled for binaries)."""
    if b"\x00" in raw:
        raise FileValidationError(f"Binary content detected in '{label}'.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FileValidationError(f"File '{label}' is not valid UTF-8 text.") from exc

    if len(text) > max_chars:
        raise FileValidationError(
            f"File '{label}' exceeds maximum allowed length of {max_chars} characters."
        )
    return text


def validate_single_file(
    filename: str, raw_bytes: bytes, settings: Settings
) -> ExtractedFile:
    """Validate and wrap a single uploaded .py file."""
    if len(raw_bytes) == 0:
        raise FileValidationError("Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise FileValidationError(
            f"File exceeds maximum upload size of {settings.max_upload_size_mb} MB."
        )

    safe_path = normalize_relative_path(filename)
    validate_python_extension(safe_path)
    content = decode_source_bytes(raw_bytes, settings.max_file_chars, safe_path)
    if not content.strip():
        raise FileValidationError("Uploaded Python file contains only whitespace.")

    return ExtractedFile(
        path=safe_path,
        content=content,
        size_bytes=len(raw_bytes),
        line_count=len(content.splitlines()),
    )


def validate_code_snippet(
    filename: str, code: str, settings: Settings
) -> ExtractedFile:
    """Validate a pasted Python code snippet."""
    safe_path = normalize_relative_path(filename)
    validate_python_extension(safe_path)
    if len(code) > settings.max_file_chars:
        raise FileValidationError(
            f"Code snippet exceeds maximum allowed length of {settings.max_file_chars} characters."
        )
    if not code.strip():
        raise FileValidationError("Source code cannot be empty.")

    raw_len = len(code.encode("utf-8"))
    return ExtractedFile(
        path=safe_path,
        content=code,
        size_bytes=raw_len,
        line_count=len(code.splitlines()),
    )


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    """Detect POSIX symlink entries inside a ZIP archive."""
    unix_mode = info.external_attr >> 16
    return stat.S_ISLNK(unix_mode)


def extract_python_files_from_zip(
    zip_bytes: bytes, settings: Settings
) -> tuple[List[ExtractedFile], List[str]]:
    """Safely extract .py files from an in-memory ZIP archive.

    Returns (extracted_files, warnings). Raises FileValidationError on
    path traversal, symlinks, excessive size, or missing Python files.
    """
    if len(zip_bytes) == 0:
        raise FileValidationError("Uploaded ZIP archive is empty.")
    if len(zip_bytes) > settings.max_upload_bytes:
        raise FileValidationError(
            f"ZIP archive exceeds maximum upload size of {settings.max_upload_size_mb} MB."
        )

    warnings: List[str] = []
    extracted: List[ExtractedFile] = []
    total_uncompressed = 0
    seen_paths: Set[str] = set()

    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r") as archive:
            infos = archive.infolist()
            if len(infos) > settings.max_zip_files * 5:
                raise FileValidationError(
                    "ZIP archive contains too many entries to process safely."
                )

            for info in infos:
                if info.is_dir():
                    continue

                if _is_symlink(info):
                    raise FileValidationError(
                        f"ZIP archive contains forbidden symbolic link: {info.filename}"
                    )

                safe_path = normalize_relative_path(info.filename)
                parts = PurePosixPath(safe_path).parts

                # Skip OS metadata, virtual environments, caches, and ground-truth labels
                if any(part in IGNORED_DIRS or part == "__MACOSX" for part in parts):
                    continue
                if parts[-1].startswith("._"):
                    continue
                if parts[-1].lower() in EXCLUDED_GROUND_TRUTH_NAMES:
                    warnings.append(f"Skipped excluded metadata file: {safe_path}")
                    continue

                # Only process .py files; ignore docs/config inside repo archives
                if not safe_path.lower().endswith(".py"):
                    continue

                # Guard against ZIP bombs using declared and actual sizes
                total_uncompressed += info.file_size
                if total_uncompressed > settings.max_zip_uncompressed_bytes:
                    raise FileValidationError(
                        f"ZIP uncompressed size exceeds limit of {settings.max_zip_uncompressed_mb} MB."
                    )

                if len(extracted) >= settings.max_zip_files:
                    warnings.append(
                        f"Reached limit of {settings.max_zip_files} Python files; remaining files skipped."
                    )
                    break

                if safe_path in seen_paths:
                    continue
                seen_paths.add(safe_path)

                with archive.open(info, mode="r") as fh:
                    # Read one extra byte past remaining budget to catch spoofed headers
                    remaining = settings.max_zip_uncompressed_bytes - (total_uncompressed - info.file_size)
                    raw = fh.read(remaining + 1)
                    if len(raw) > remaining:
                        raise FileValidationError(
                            f"Actual uncompressed size exceeds limit of {settings.max_zip_uncompressed_mb} MB."
                        )

                if not raw:
                    continue

                try:
                    content = decode_source_bytes(raw, settings.max_file_chars, safe_path)
                except FileValidationError as exc:
                    warnings.append(f"Skipped file '{safe_path}': {exc}")
                    continue

                extracted.append(
                    ExtractedFile(
                        path=safe_path,
                        content=content,
                        size_bytes=len(raw),
                        line_count=len(content.splitlines()),
                    )
                )
    except zipfile.BadZipFile as exc:
        raise FileValidationError("Uploaded file is not a valid ZIP archive.") from exc

    if not extracted:
        raise FileValidationError("ZIP archive does not contain any valid Python (.py) source files.")

    # Strip a single common top-level wrapper folder (e.g. repo-main/app/auth.py -> app/auth.py)
    first_parts = {PurePosixPath(f.path).parts[0] for f in extracted if len(PurePosixPath(f.path).parts) > 1}
    all_have_subdir = all(len(PurePosixPath(f.path).parts) > 1 for f in extracted)
    if all_have_subdir and len(first_parts) == 1:
        prefix = next(iter(first_parts)) + "/"
        extracted = [
            ExtractedFile(
                path=f.path[len(prefix):],
                content=f.content,
                size_bytes=f.size_bytes,
                line_count=f.line_count,
            )
            for f in extracted
        ]

    extracted.sort(key=lambda item: item.path)
    return extracted, warnings


def load_sample_project_files(sample_dir: Path, settings: Settings) -> List[ExtractedFile]:
    """Load only Python source files from sample_project/app (never ground_truth.json)."""
    if not sample_dir.exists() or not sample_dir.is_dir():
        raise FileValidationError("Sample project directory is missing.")

    resolved_root = sample_dir.resolve()
    files: List[ExtractedFile] = []

    for candidate in sorted(resolved_root.rglob("*.py")):
        resolved = candidate.resolve()
        # Containment check: prevent symlinks escaping the sample directory
        try:
            rel = resolved.relative_to(resolved_root)
        except ValueError as exc:
            raise FileValidationError("Sample project contains invalid file path.") from exc

        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        if rel.name.lower() in EXCLUDED_GROUND_TRUTH_NAMES:
            continue

        raw = resolved.read_bytes()
        content = decode_source_bytes(raw, settings.max_file_chars, rel.as_posix())
        if not content.strip():
            continue

        display_path = f"app/{rel.as_posix()}"
        files.append(
            ExtractedFile(
                path=display_path,
                content=content,
                size_bytes=len(raw),
                line_count=len(content.splitlines()),
            )
        )

    if not files:
        raise FileValidationError("No Python files found in sample project.")
    return files


def compute_source_hash(files: List[ExtractedFile]) -> str:
    """Compute a deterministic SHA-256 hash over ordered file paths and contents."""
    hasher = hashlib.sha256()
    for item in sorted(files, key=lambda f: f.path):
        hasher.update(item.path.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(item.content.encode("utf-8"))
        hasher.update(b"\x00")
    return hasher.hexdigest()


def extract_snippet(source: str, line_start: int, line_end: int, context: int = 2) -> str:
    """Extract a bounded line range with optional context lines for UI display."""
    lines = source.splitlines()
    if not lines:
        return ""
    start_idx = max(0, line_start - 1 - context)
    end_idx = min(len(lines), max(line_end, line_start) + context)
    return "\n".join(lines[start_idx:end_idx])


def build_source_map(files: List[ExtractedFile]) -> Dict[str, str]:
    """Map normalized relative path to source content."""
    return {f.path: f.content for f in files}
