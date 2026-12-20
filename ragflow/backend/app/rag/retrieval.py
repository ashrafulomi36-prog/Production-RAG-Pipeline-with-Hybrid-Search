"""Retrievers turn a query into ranked chunk references.

They share one shape, so they can be combined. The search service reranks what
``HybridRetriever`` returns before the list is cut to size.
"""

from collections.abc import Mapping, Sequence
from typing import Protocol
from uuid import UUID

from app.rag.embeddings import Embedder
from app.rag.fusion import FusedHit, reciprocal_rank_fusion
from app.rag.keyword import KeywordIndex
from app.rag.text import normalize
from app.rag.vector_store import Hit, VectorStore


class Retriever(Protocol):
    def retrieve(
        self, query: str, limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]: ...


class DenseRetriever:
    def __init__(self, embedder: Embedder, store: VectorStore) -> None:
        self.embedder = embedder
        self.store = store

    def retrieve(
        self, query: str, limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]:
        """The best ``limit`` chunks, each once, scored by its best window."""
        vector = self.embedder.embed_query(normalize(query))
        wanted = limit
        while True:
            hits = self.store.search(vector, wanted, document_ids)
            best: dict[tuple[UUID, int], Hit] = {}
            for hit in hits:  # highest score first
                best.setdefault((hit.document_id, hit.chunk_index), hit)
            if len(best) >= limit or len(hits) < wanted:
                return list(best.values())[:limit]
            wanted *= 2  # several windows of the same chunks: look further


class KeywordRetriever:
    def __init__(self, index: KeywordIndex) -> None:
        self.index = index

    def retrieve(
        self, query: str, limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]:
        return self.index.search(query, limit, document_ids)


class HybridRetriever:
    """Runs several retrievers and fuses their rankings."""

    def __init__(self, retrievers: Mapping[str, Retriever], *, depth: int = 50) -> None:
        self.retrievers = retrievers
        self.depth = depth  # how far down each ranking to look

    def retrieve(
        self, query: str, limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[FusedHit]:
        depth = max(self.depth, limit)
        rankings = {
            name: retriever.retrieve(query, depth, document_ids)
            for name, retriever in self.retrievers.items()
        }
        return reciprocal_rank_fusion(rankings)[:limit]
