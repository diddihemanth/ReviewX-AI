"""Safe Python repository parser building structured AST module representations."""

import ast
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from app.repository_intelligence.file_indexer import IndexedFileMeta


@dataclass
class ParsedModule:
    meta: IndexedFileMeta
    tree: Optional[ast.Module] = None
    parse_status: str = "ok"  # ok | syntax_error | error
    parse_error: Optional[str] = None


@dataclass
class ParsedRepository:
    name: str
    modules: Dict[str, ParsedModule] = field(default_factory=dict)  # path -> ParsedModule
    module_to_path: Dict[str, str] = field(default_factory=dict)  # dotted module -> path
    parsing_failures: List[Dict[str, str]] = field(default_factory=list)


def parse_repository(name: str, indexed_files: List[IndexedFileMeta]) -> ParsedRepository:
    """Parse all supported Python files using ast.parse (never executing source code)."""
    repo = ParsedRepository(name=name)

    for meta in indexed_files:
        if meta.language != "python":
            continue
        parsed = ParsedModule(meta=meta)
        try:
            parsed.tree = ast.parse(meta.content, filename=meta.path)
            parsed.parse_status = "ok"
        except SyntaxError as exc:
            parsed.parse_status = "syntax_error"
            parsed.parse_error = f"Line {exc.lineno or 1}: {exc.msg}"
            repo.parsing_failures.append(
                {
                    "file_path": meta.path,
                    "error_type": "SyntaxError",
                    "message": parsed.parse_error,
                }
            )
        except Exception as exc:  # Defensive guard against malformed AST edge cases
            parsed.parse_status = "error"
            parsed.parse_error = str(exc)
            repo.parsing_failures.append(
                {
                    "file_path": meta.path,
                    "error_type": type(exc).__name__,
                    "message": parsed.parse_error,
                }
            )

        repo.modules[meta.path] = parsed
        if meta.module_name:
            repo.module_to_path[meta.module_name] = meta.path

    return repo
