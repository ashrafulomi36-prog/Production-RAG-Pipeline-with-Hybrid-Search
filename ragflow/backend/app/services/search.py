"""Hybrid search: fuse meaning and keyword rankings, then rerank the best."""

import logging
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.search import SearchRequest, SearchResponse, SearchResult
from app.rag.embeddings import Embedder, ModelUnavailable
from app.rag.fusion import FusedHit
from app.rag.keyword import KeywordIndex
from app.rag.reranking import Reranker
from app.rag.retrieval import DenseRetriever, HybridRetriever, KeywordRetriever
from app.rag.text import embedding_text, normalize
from app.rag.vector_store import VectorStore, VectorStoreUnavailable
from app.rag.windows import TextTooLong
from app.repositories.index import IndexRepository

logger = logging.getLogger("app")


def search(
    session: Session,
    embedder: Embedder,
    store: VectorStore,
    keywords: KeywordIndex,
    request: SearchRequest,
    *,
    reranker: Reranker | None = None,
    candidates: int = 20,
) -> SearchResponse:
    repository = IndexRepository(session)
    _sync_keywords(repository, keywords)
    retriever = HybridRetriever(
        {"dense": DenseRetriever(embedder, store), "keyword": KeywordRetriever(keywords)}
    )
    pool = request.top_k if reranker is None else max(candidates, request.top_k)
    try:
        # Ask for extra: vectors of a just-deleted document are skipped below.
        hits = retriever.retrieve(
            request.query, max(pool, request.top_k * 2), request.document_ids
        )
    except TextTooLong as error:
        message = "The query is too long for the model. Please shorten it."
        raise AppError(422, "query_too_long", message) from error
    except ModelUnavailable as error:
        raise AppError(503, "model_unavailable", str(error)) from error
    except VectorStoreUnavailable as error:
        raise AppError(503, "vector_store_unavailable", str(error)) from error

    results = _hydrate(repository, hits, pool)
    reranked = _rerank(reranker, request.query, results)
    return SearchResponse(
        results=(results if reranked is None else reranked)[: request.top_k],
        model=embedder.fingerprint,
        unindexed_documents=repository.count_unindexed(request.document_ids),
        reranked=reranked is not None,
    )


def _rerank(
    reranker: Reranker | None, query: str, results: list[SearchResult]
) -> list[SearchResult] | None:
    """Reorder by the cross-encoder. None means keep the hybrid order."""
    if reranker is None or not results or not reranker.available():
        return None
    try:
        scores = reranker.score(
            normalize(query),
            [embedding_text(r.text, from_pdf=r.file_type == "pdf") for r in results],
        )
        ordered = sorted(zip(results, scores, strict=True), key=lambda pair: -pair[1])
    except Exception as error:  # search still works without the reranker
        # Only the type: messages can contain the query or document text.
        logger.warning("reranking failed", extra={"error_type": type(error).__name__})
        return None
    return [
        result.model_copy(update={"rank": rank, "rerank_score": round(score, 4)})
        for rank, (result, score) in enumerate(ordered, start=1)
    ]


def _sync_keywords(repository: IndexRepository, keywords: KeywordIndex) -> None:
    """Keyword search covers the same documents the UI calls searchable."""

    def load(document_id: UUID) -> list[tuple[int, str]]:
        from_pdf = repository.file_type(document_id) == "pdf"
        return [
            (index, embedding_text(text, from_pdf=from_pdf))
            for index, text in repository.chunks(document_id)
        ]

    keywords.sync(repository.completed_ids(), load)


def _score(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _hydrate(repository: IndexRepository, hits: list[FusedHit], limit: int) -> list[SearchResult]:
    document_ids: set[UUID] = {hit.document_id for hit in hits}
    found = repository.passages(document_ids)
    results: list[SearchResult] = []
    for hit in hits:
        passage = found.get((hit.document_id, hit.chunk_index))
        if passage is None:
            continue
        chunk, document = passage
        results.append(
            SearchResult(
                rank=len(results) + 1,
                score=round(hit.score, 6),
                similarity=_score(hit.scores.get("dense")),
                keyword_score=_score(hit.scores.get("keyword")),
                document_id=document.id,
                filename=document.original_filename,
                file_type=document.file_type,
                chunk_index=chunk.chunk_index,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                text=chunk.text,
            )
        )
        if len(results) == limit:
            break
    return results
