"""Python import resolver supporting absolute, relative, package, and symbol imports."""

import ast
from dataclasses import dataclass, field
import sys
from typing import Dict, List, Optional, Set

from app.repository_intelligence.repository_parser import ParsedRepository
from app.schemas.repository import DependencyEdgeInfo


STDLIB_MODULES: Set[str] = set(getattr(sys, "stdlib_module_names", ()))


@dataclass
class ImportBindings:
    """Maps local names inside a source file to resolved target symbol/module paths."""

    module_aliases: Dict[str, tuple[Optional[str], str]] = field(default_factory=dict)  # alias -> (target_file, target_module)
    symbol_imports: Dict[str, tuple[Optional[str], str]] = field(default_factory=dict)  # local -> (target_file, fq_symbol)


def _resolve_module_path(candidate: str, repo: ParsedRepository) -> Optional[str]:
    if not candidate:
        return None
    if candidate in repo.module_to_path:
        return repo.module_to_path[candidate]
    # Also match suffix (e.g., repo wrapped in 'src/' or importing 'auth' when module is 'app.auth')
    for mod, path in repo.module_to_path.items():
        if mod.endswith("." + candidate):
            return path
    return None


def _resolve_relative_module(source_module: str, source_is_init: bool, level: int, rel_mod: str) -> str:
    pkg_parts = source_module.split(".") if source_module else []
    if not source_is_init and pkg_parts:
        pkg_parts = pkg_parts[:-1]
    up = max(0, level - 1)
    if up > 0:
        pkg_parts = pkg_parts[:-up] if up <= len(pkg_parts) else []
    base = ".".join(pkg_parts)
    if rel_mod:
        return f"{base}.{rel_mod}" if base else rel_mod
    return base


def _classify_external_or_unresolved(
    module_name: str, is_relative: bool, repo_root_packages: Set[str]
) -> str:
    if is_relative:
        return "unresolved"
    top = module_name.split(".")[0] if module_name else ""
    if top in STDLIB_MODULES:
        return "external"
    if top in repo_root_packages:
        return "unresolved"
    # Non-relative import outside repo packages is typically a third-party library
    return "external"


def resolve_imports(
    repo: ParsedRepository,
) -> tuple[List[DependencyEdgeInfo], Dict[str, ImportBindings]]:
    """Resolve all Python import edges and return per-file local name binding maps."""
    edges: List[DependencyEdgeInfo] = []
    bindings_by_file: Dict[str, ImportBindings] = {}
    root_packages: Set[str] = {
        m.split(".")[0] for m in repo.module_to_path.keys() if m
    }

    for path, parsed in sorted(repo.modules.items()):
        bindings = ImportBindings()
        bindings_by_file[path] = bindings
        if parsed.tree is None:
            continue

        src_mod = parsed.meta.module_name
        src_is_init = path.endswith("/__init__.py") or path == "__init__.py"

        for node in ast.walk(parsed.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target_mod = alias.name
                    local_name = alias.asname or target_mod.split(".")[0]
                    target_file = _resolve_module_path(target_mod, repo)
                    if target_file:
                        status = "resolved"
                        resolved_mod = repo.modules[target_file].meta.module_name or target_mod
                    else:
                        status = _classify_external_or_unresolved(target_mod, False, root_packages)
                        resolved_mod = target_mod

                    bindings.module_aliases[local_name] = (target_file, resolved_mod)
                    edges.append(
                        DependencyEdgeInfo(
                            source_file=path,
                            target_file=target_file,
                            target_module=resolved_mod,
                            imported_names=[alias.name],
                            relationship_type="import",
                            line_number=node.lineno,
                            resolution_status=status,
                        )
                    )

            elif isinstance(node, ast.ImportFrom):
                level = node.level or 0
                is_rel = level > 0
                raw_mod = node.module or ""
                full_mod = (
                    _resolve_relative_module(src_mod, src_is_init, level, raw_mod)
                    if is_rel
                    else raw_mod
                )

                # Handle `from app import billing` where billing is a submodule
                imported_names = [a.name for a in node.names]
                matched_submodule_edge = False
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    sub_candidate = f"{full_mod}.{alias.name}" if full_mod else alias.name
                    sub_file = _resolve_module_path(sub_candidate, repo)
                    local_name = alias.asname or alias.name
                    if sub_file:
                        matched_submodule_edge = True
                        resolved_sub_mod = repo.modules[sub_file].meta.module_name or sub_candidate
                        bindings.module_aliases[local_name] = (sub_file, resolved_sub_mod)
                        edges.append(
                            DependencyEdgeInfo(
                                source_file=path,
                                target_file=sub_file,
                                target_module=resolved_sub_mod,
                                imported_names=[alias.name],
                                relationship_type="from_import_module",
                                line_number=node.lineno,
                                resolution_status="resolved",
                            )
                        )
                    else:
                        target_file = _resolve_module_path(full_mod, repo)
                        if target_file:
                            resolved_mod = repo.modules[target_file].meta.module_name or full_mod
                            bindings.symbol_imports[local_name] = (target_file, f"{resolved_mod}.{alias.name}")

                if not matched_submodule_edge or any(
                    _resolve_module_path(f"{full_mod}.{a.name}" if full_mod else a.name, repo) is None
                    for a in node.names
                    if a.name != "*"
                ):
                    target_file = _resolve_module_path(full_mod, repo)
                    if target_file:
                        resolved_mod = repo.modules[target_file].meta.module_name or full_mod
                        status = "resolved"
                    else:
                        resolved_mod = full_mod or ("." * level)
                        status = _classify_external_or_unresolved(full_mod, is_rel, root_packages)

                    symbol_names = [
                        a.name
                        for a in node.names
                        if a.name == "*" or _resolve_module_path(f"{full_mod}.{a.name}" if full_mod else a.name, repo) is None
                    ]
                    if symbol_names:
                        edges.append(
                            DependencyEdgeInfo(
                                source_file=path,
                                target_file=target_file,
                                target_module=resolved_mod,
                                imported_names=symbol_names,
                                relationship_type="from_import",
                                line_number=node.lineno,
                                resolution_status=status,
                            )
                        )

    return edges, bindings_by_file
