"""Language-extensible file indexing, hashing, entry-point detection, and incremental diffing."""

from dataclasses import dataclass, field
import hashlib
from pathlib import PurePosixPath
from typing import Dict, List, Set

from app.utils.file_handler import ExtractedFile


LANGUAGE_BY_EXT: Dict[str, str] = {
    ".py": "python",
    # Extensible seams for future phases:
    # ".js": "javascript",
    # ".ts": "typescript",
    # ".java": "java",
}

IGNORED_DIRS: Set[str] = {
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".tox",
    ".eggs",
}

ENTRY_POINT_FILENAMES: Set[str] = {
    "main.py",
    "app.py",
    "server.py",
    "wsgi.py",
    "asgi.py",
    "manage.py",
    "cli.py",
    "__main__.py",
}


@dataclass
class IndexedFileMeta:
    path: str
    module_name: str
    language: str
    content_hash: str
    size_bytes: int
    line_count: int
    is_entry_point: bool
    content: str


@dataclass
class IncrementalDiff:
    added: List[str] = field(default_factory=list)
    modified: List[str] = field(default_factory=list)
    unchanged: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "added": len(self.added),
            "modified": len(self.modified),
            "unchanged": len(self.unchanged),
            "removed": len(self.removed),
            "added_files": self.added,
            "modified_files": self.modified,
            "removed_files": self.removed,
            "graph_rebuild_mode": "full_rebuild_from_updated_file_index",
        }


def detect_language(path: str) -> str | None:
    suffix = PurePosixPath(path).suffix.lower()
    return LANGUAGE_BY_EXT.get(suffix)


def path_to_module_name(path: str) -> str:
    """Convert 'app/services/auth.py' -> 'app.services.auth', 'app/__init__.py' -> 'app'."""
    posix = PurePosixPath(path.replace("\\", "/"))
    parts = list(posix.parts)
    if not parts:
        return ""
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    elif parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    return ".".join(p for p in parts if p and p != ".")


def is_likely_entry_point(path: str, content: str) -> bool:
    name = PurePosixPath(path).name.lower()
    if name in ENTRY_POINT_FILENAMES:
        return True
    if 'if __name__ == "__main__"' in content or "if __name__ == '__main__'" in content:
        return True
    return False


def hash_content(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def index_files(files: List[ExtractedFile]) -> List[IndexedFileMeta]:
    """Filter, hash, detect languages, and compute module metadata for extracted files."""
    indexed: List[IndexedFileMeta] = []
    for f in sorted(files, key=lambda item: item.path):
        parts = PurePosixPath(f.path).parts
        if any(p in IGNORED_DIRS for p in parts):
            continue
        lang = detect_language(f.path)
        if not lang:
            continue
        indexed.append(
            IndexedFileMeta(
                path=f.path,
                module_name=path_to_module_name(f.path),
                language=lang,
                content_hash=hash_content(f.content),
                size_bytes=f.size_bytes,
                line_count=f.line_count,
                is_entry_point=is_likely_entry_point(f.path, f.content),
                content=f.content,
            )
        )
    return indexed


def compute_incremental_diff(
    previous_hashes: Dict[str, str],
    current_files: List[IndexedFileMeta],
) -> IncrementalDiff:
    """Compare previous file hashes against incoming repository snapshot."""
    diff = IncrementalDiff()
    current_map = {f.path: f.content_hash for f in current_files}

    for path, h in current_map.items():
        if path not in previous_hashes:
            diff.added.append(path)
        elif previous_hashes[path] != h:
            diff.modified.append(path)
        else:
            diff.unchanged.append(path)

    for path in previous_hashes:
        if path not in current_map:
            diff.removed.append(path)

    diff.added.sort()
    diff.modified.sort()
    diff.unchanged.sort()
    diff.removed.sort()
    return diff
