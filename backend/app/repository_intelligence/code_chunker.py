"""Repository-aware semantic code chunking along function, method, and class boundaries."""

from dataclasses import dataclass, field
import hashlib
from typing import Dict, List, Optional

from app.repository_intelligence.file_indexer import IndexedFileMeta
from app.schemas.repository import SymbolInfo


@dataclass
class RawCodeChunk:
    chunk_id: str
    file_path: str
    parent_module: str
    symbol_name: str
    symbol_type: str
    parent_symbol: Optional[str]
    start_line: int
    end_line: int
    token_estimate: int
    content_hash: str
    text: str  # Used in-memory for embedding/search (canonical code stays in RepositoryFile)
    related_symbols: List[str] = field(default_factory=list)


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _split_oversized_range(
    lines: List[str],
    start_line: int,
    end_line: int,
    max_chunk_chars: int,
    overlap_lines: int = 4,
) -> List[tuple[int, int]]:
    """Split an oversized symbol into bounded line windows with slight overlap."""
    windows: List[tuple[int, int]] = []
    cur_start = start_line
    while cur_start <= end_line:
        char_budget = 0
        cur_end = cur_start
        while cur_end <= end_line:
            line_len = len(lines[cur_end - 1]) + 1
            if cur_end > cur_start and char_budget + line_len > max_chunk_chars:
                break
            char_budget += line_len
            cur_end += 1
        actual_end = min(end_line, max(cur_start, cur_end - 1))
        windows.append((cur_start, actual_end))
        if actual_end >= end_line:
            break
        cur_start = max(actual_end - overlap_lines + 1, cur_start + 1)
    return windows


def _chunk_hash(file_path: str, symbol_name: str, text: str) -> str:
    h = hashlib.sha256()
    h.update(file_path.encode("utf-8"))
    h.update(b"\x00")
    h.update(symbol_name.encode("utf-8"))
    h.update(b"\x00")
    h.update(text.encode("utf-8"))
    return h.hexdigest()


def build_chunks_for_file(
    file_meta: IndexedFileMeta,
    symbols: List[SymbolInfo],
    max_chunk_chars: int = 4000,
) -> List[RawCodeChunk]:
    """Chunk a source file semantically by function/method/class, with controlled splitting."""
    lines = file_meta.content.splitlines()
    if not lines:
        return []

    total_lines = len(lines)
    chunks: List[RawCodeChunk] = []
    semantic_syms = [
        s for s in symbols if s.symbol_type in ("function", "async_function", "method", "class")
    ]
    semantic_syms.sort(key=lambda s: (s.start_line, s.end_line))

    covered_lines = set()
    seq = 0
    for sym in semantic_syms:
        start = max(1, sym.start_line)
        end = min(total_lines, max(start, sym.end_line))
        # Avoid creating a giant duplicate class chunk when methods are already chunked individually;
        # keep class header chunk compact for class-level docstring/init context.
        if sym.symbol_type == "class":
            class_methods = [m for m in semantic_syms if m.parent_symbol == sym.symbol_id]
            if class_methods:
                header_end = max(start, min(end, class_methods[0].start_line - 1))
                end = header_end

        slice_text = "\n".join(lines[start - 1 : end])
        if not slice_text.strip():
            continue

        windows = (
            [(start, end)]
            if len(slice_text) <= max_chunk_chars
            else _split_oversized_range(lines, start, end, max_chunk_chars)
        )

        for part_idx, (ws, we) in enumerate(windows, start=1):
            seq += 1
            text = "\n".join(lines[ws - 1 : we])
            suffix = f"-p{part_idx}" if len(windows) > 1 else ""
            raw_id = f"{file_meta.module_name or file_meta.path}:{sym.name}:{ws}-{we}{suffix}"
            cid = f"chk-{hashlib.sha1(raw_id.encode('utf-8')).hexdigest()[:14]}"
            chunks.append(
                RawCodeChunk(
                    chunk_id=cid,
                    file_path=file_meta.path,
                    parent_module=file_meta.module_name,
                    symbol_name=sym.name,
                    symbol_type=sym.symbol_type,
                    parent_symbol=sym.parent_symbol,
                    start_line=ws,
                    end_line=we,
                    token_estimate=_estimate_tokens(text),
                    content_hash=_chunk_hash(file_meta.path, sym.name, text),
                    text=text,
                    related_symbols=sym.dependencies[:12],
                )
            )
            covered_lines.update(range(ws, we + 1))

    # Fallback module-level chunk for files without functions/classes (or syntax errors)
    if not chunks:
        windows = _split_oversized_range(lines, 1, total_lines, max_chunk_chars)
        for part_idx, (ws, we) in enumerate(windows, start=1):
            text = "\n".join(lines[ws - 1 : we])
            if not text.strip():
                continue
            raw_id = f"{file_meta.path}:module:{ws}-{we}-p{part_idx}"
            cid = f"chk-{hashlib.sha1(raw_id.encode('utf-8')).hexdigest()[:14]}"
            chunks.append(
                RawCodeChunk(
                    chunk_id=cid,
                    file_path=file_meta.path,
                    parent_module=file_meta.module_name,
                    symbol_name=file_meta.module_name or file_meta.path,
                    symbol_type="module",
                    parent_symbol=None,
                    start_line=ws,
                    end_line=we,
                    token_estimate=_estimate_tokens(text),
                    content_hash=_chunk_hash(file_meta.path, "module", text),
                    text=text,
                    related_symbols=[],
                )
            )

    return chunks


def build_repository_chunks(
    indexed_files: List[IndexedFileMeta],
    symbols_by_file: Dict[str, List[SymbolInfo]],
    max_chunk_chars: int = 4000,
) -> List[RawCodeChunk]:
    all_chunks: List[RawCodeChunk] = []
    for meta in indexed_files:
        all_chunks.extend(
            build_chunks_for_file(meta, symbols_by_file.get(meta.path, []), max_chunk_chars=max_chunk_chars)
        )
    return all_chunks
