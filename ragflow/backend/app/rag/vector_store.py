"""Vector storage. The rest of the app sees only these types, never Qdrant's."""

import threading
from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid5

COLLECTION_PREFIX = "chunks_"


@dataclass(frozen=True)
class VectorRecord:
    document_id: UUID
    chunk_index: int
    vector: list[float]
    window: int = 0  # position among the vectors of one chunk
    windows: int = 1  # how many vectors the chunk has


@dataclass(frozen=True)
class Hit:
    document_id: UUID
    chunk_index: int
    score: float


class VectorStoreUnavailable(Exception):
    """Qdrant cannot be opened or reached."""


class VectorStore(Protocol):
    def upsert(self, records: Sequence[VectorRecord]) -> None: ...
    def delete_document(self, document_id: UUID, *, from_index: int = 0) -> None: ...
    def delete_other_versions(self, document_id: UUID) -> None: ...
    def count(self, document_id: UUID) -> int: ...
    def complete_chunks(self, document_id: UUID) -> int: ...
    def search(
        self, vector: list[float], limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]: ...
    def close(self) -> None: ...


def point_id(document_id: UUID, chunk_index: int, window: int = 0) -> str:
    """Fixed per window, so indexing twice overwrites instead of duplicating."""
    return str(uuid5(document_id, f"{chunk_index}:{window}" if window else str(chunk_index)))


class QdrantVectorStore:
    """Embedded Qdrant (``path``), a Qdrant server (``url``), or ``:memory:``.

    Embedded mode can be opened by one process only. Opened on first use.
    """

    def __init__(
        self,
        collection: str,
        dimensions: int,
        *,
        path: str | None = None,
        url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.collection = COLLECTION_PREFIX + collection
        self.dimensions = dimensions
        self.path, self.url, self.api_key = path, url, api_key
        self._client = None
        # The embedded client is not thread-safe.
        self._lock = threading.RLock()

    def upsert(self, records: Sequence[VectorRecord]) -> None:
        from qdrant_client import models

        points = [
            models.PointStruct(
                id=point_id(r.document_id, r.chunk_index, r.window),
                vector=r.vector,
                payload={
                    "document_id": str(r.document_id),
                    "chunk_index": r.chunk_index,
                    "window": r.window,
                    "windows": r.windows,
                },
            )
            for r in records
        ]
        with self._session() as client:
            client.upsert(self.collection, points, wait=True)

    def delete_document(self, document_id: UUID, *, from_index: int = 0) -> None:
        """Remove a document's vectors, from every model's collection."""
        self._delete(document_id, from_index, keep_current=False)

    def delete_other_versions(self, document_id: UUID) -> None:
        """Remove vectors left by an earlier model or text version."""
        self._delete(document_id, 0, keep_current=True)

    def _delete(self, document_id: UUID, from_index: int, *, keep_current: bool) -> None:
        from qdrant_client import models

        conditions = [self._matching([document_id])]
        if from_index:
            conditions.append(
                models.FieldCondition(key="chunk_index", range=models.Range(gte=from_index))
            )
        selector = models.FilterSelector(filter=models.Filter(must=conditions))
        with self._session() as client:
            for collection in client.get_collections().collections:
                if keep_current and collection.name == self.collection:
                    continue
                if collection.name.startswith(COLLECTION_PREFIX):
                    client.delete(collection.name, selector, wait=True)

    def count(self, document_id: UUID) -> int:
        """How many vectors the document has."""
        from qdrant_client import models

        query = models.Filter(must=[self._matching([document_id])])
        with self._session() as client:
            return client.count(self.collection, count_filter=query, exact=True).count

    def complete_chunks(self, document_id: UUID) -> int:
        """How many chunks have all their vectors."""
        from qdrant_client import models

        query = models.Filter(must=[self._matching([document_id])])
        found: dict[int, int] = {}
        expected: dict[int, int] = {}
        offset = None
        with self._session() as client:
            while True:
                points, offset = client.scroll(
                    self.collection, scroll_filter=query, limit=256, offset=offset
                )
                for point in points:
                    chunk = point.payload["chunk_index"]
                    found[chunk] = found.get(chunk, 0) + 1
                    expected[chunk] = point.payload.get("windows", 1)
                if offset is None:
                    break
        return sum(found[chunk] >= expected[chunk] for chunk in found)

    def search(
        self, vector: list[float], limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]:
        from qdrant_client import models

        query_filter = None
        if document_ids:
            query_filter = models.Filter(must=[self._matching(document_ids)])
        with self._session() as client:
            points = client.query_points(
                self.collection, query=vector, limit=limit, query_filter=query_filter
            ).points
        return [
            Hit(UUID(p.payload["document_id"]), p.payload["chunk_index"], p.score) for p in points
        ]

    def close(self) -> None:
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = None

    @staticmethod
    def _matching(document_ids: Sequence[UUID]):
        from qdrant_client import models

        return models.FieldCondition(
            key="document_id", match=models.MatchAny(any=[str(i) for i in document_ids])
        )

    @contextmanager
    def _session(self):
        with self._lock:
            try:
                yield self._open()
            except Exception as error:
                raise VectorStoreUnavailable("The vector store is not available.") from error

    def _open(self):
        if self._client is None:
            from qdrant_client import QdrantClient, models

            if self.url:
                client = QdrantClient(url=self.url, api_key=self.api_key, timeout=30)
            elif self.path == ":memory:":
                client = QdrantClient(location=":memory:")
            else:
                client = QdrantClient(path=self.path)
            try:
                if not client.collection_exists(self.collection):
                    client.create_collection(
                        self.collection,
                        vectors_config=models.VectorParams(
                            size=self.dimensions, distance=models.Distance.COSINE
                        ),
                    )
                    if self.url:  # payload indexes do nothing in embedded mode
                        client.create_payload_index(
                            self.collection, "document_id", models.PayloadSchemaType.KEYWORD
                        )
            except Exception:
                client.close()
                raise
            self._client = client
        return self._client
