"""Hybrid code retrieval combining semantic vectors, keyword overlap, symbol matching, and path filters."""

from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.repository import CodeChunk, RepositoryFile
from app.repository_intelligence.embedding_service import (
    EmbeddingProvider,
    cosine_similarity,
    get_embedding_provider,
    split_code_tokens,
)
from app.schemas.repository import SearchResultItem


def _reconstruct_snippet(file_content: str, start_line: int, end_line: int) -> str:
    lines = file_content.splitlines()
    if not lines:
        return ""
    s = max(1, start_line)
    e = min(len(lines), max(s, end_line))
    return "\n".join(lines[s - 1 : e])


def search_repository_chunks(
    *,
    db: Session,
    repository_id: str,
    query: str,
    settings: Settings,
    mode: str = "hybrid",
    path_prefix: Optional[str] = None,
    top_k: int = 8,
    embedding_provider: Optional[EmbeddingProvider] = None,
) -> List[SearchResultItem]:
    """Retrieve source-grounded code chunks matching a natural-language, keyword, or symbol query."""
    chunk_query = db.query(CodeChunk).filter(CodeChunk.repository_id == repository_id)
    if path_prefix and path_prefix.strip():
        norm_prefix = path_prefix.replace("\\", "/").strip().lstrip("./")
        chunk_query = chunk_query.filter(CodeChunk.file_path.startswith(norm_prefix))

    chunks = chunk_query.all()
    if not chunks:
        return []

    file_rows = db.query(RepositoryFile).filter(RepositoryFile.repository_id == repository_id).all()
    content_by_file: Dict[str, str] = {f.path: f.content for f in file_rows}

    q_lower = query.strip().lower()
    q_tokens = set(split_code_tokens(query))
    mode_norm = (mode or "hybrid").strip().lower()

    provider = embedding_provider or get_embedding_provider(settings)
    query_vec: List[float] = []
    if mode_norm in ("semantic", "hybrid"):
        try:
            query_vec = provider.embed_texts([query])[0]
        except Exception:
            query_vec = []

    scored: List[SearchResultItem] = []
    for chunk in chunks:
        src = content_by_file.get(chunk.file_path, "")
        snippet = _reconstruct_snippet(src, chunk.start_line, chunk.end_line)
        if not snippet:
            continue

        # 1. Semantic cosine score
        sem_score = 0.0
        if mode_norm in ("semantic", "hybrid") and query_vec and chunk.embedding_json:
            sem_score = cosine_similarity(query_vec, list(chunk.embedding_json))

        # 2. Keyword overlap score
        kw_score = 0.0
        if q_tokens:
            doc_tokens = set(split_code_tokens(f"{chunk.file_path} {chunk.symbol_name} {snippet}"))
            overlap = len(q_tokens & doc_tokens)
            kw_score = overlap / len(q_tokens)
            # Bonus for exact substring hit
            if q_lower in snippet.lower() or q_lower in chunk.file_path.lower():
                kw_score = min(1.0, kw_score + 0.25)

        # 3. Symbol match score
        sym_score = 0.0
        sym_lower = chunk.symbol_name.lower()
        sym_tokens = set(split_code_tokens(chunk.symbol_name))
        if q_lower == sym_lower:
            sym_score = 1.0
        elif q_lower in sym_lower or sym_lower in q_lower:
            sym_score = 0.8
        elif q_tokens and sym_tokens:
            sym_score = len(q_tokens & sym_tokens) / max(1, len(sym_tokens))

        if mode_norm == "semantic":
            final_score = sem_score
            reason = f"Semantic similarity ({sem_score:.2f})"
        elif mode_norm == "keyword":
            final_score = kw_score
            reason = f"Keyword overlap ({kw_score:.2f})"
        elif mode_norm == "symbol":
            final_score = sym_score
            reason = f"Symbol match ({sym_score:.2f})"
        else:
            final_score = (0.45 * sem_score) + (0.35 * kw_score) + (0.20 * sym_score)
            parts = []
            if sem_score > 0.15:
                parts.append(f"semantic {sem_score:.2f}")
            if kw_score > 0.15:
                parts.append(f"keyword {kw_score:.2f}")
            if sym_score > 0.25:
                parts.append(f"symbol {sym_score:.2f}")
            reason = "Hybrid: " + (", ".join(parts) if parts else "weak match")

        if final_score <= 0.01:
            continue

        scored.append(
            SearchResultItem(
                chunk_id=chunk.chunk_id,
                file_path=chunk.file_path,
                symbol_name=chunk.symbol_name,
                symbol_type=chunk.symbol_type,
                parent_symbol=chunk.parent_symbol,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                score=round(min(1.0, final_score), 4),
                semantic_score=round(sem_score, 4),
                keyword_score=round(kw_score, 4),
                symbol_score=round(sym_score, 4),
                match_reason=reason,
                snippet=snippet[:2400],
                related_symbols=list(chunk.related_symbols_json or []),
            )
        )

    scored.sort(key=lambda item: (-item.score, item.file_path, item.start_line))
    return scored[:top_k]
