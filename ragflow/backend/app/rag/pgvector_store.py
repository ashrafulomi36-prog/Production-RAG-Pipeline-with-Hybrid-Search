"""Vectors in PostgreSQL with pgvector (Supabase). Same behaviour as the Qdrant store.

Search is exact (no approximate index): it only ever looks at the asker's own
documents, a small set, and an exact scan cannot miss results the way a filtered
approximate index can. Add an HNSW index if one account ever holds very many documents.
"""

import threading
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from app.rag.vector_store import Hit, VectorRecord, VectorStoreUnavailable, point_id

TABLE = "chunk_vectors"


def literal(vector: Sequence[float]) -> str:
    return "[" + ",".join(f"{value:.7g}" for value in vector) + "]"


class PgVectorStore:
    def __init__(self, engine: Engine, fingerprint: str, dimensions: int) -> None:
        self.engine = engine
        self.fingerprint = fingerprint
        self.dimensions = dimensions
        self._ready = False
        self._lock = threading.Lock()

    def ensure(self) -> None:
        """Create the extension, table and index if they are missing."""
        if self._ready:
            return
        with self._lock:
            if self._ready:
                return
            try:
                with self.engine.begin() as connection:
                    try:
                        with connection.begin_nested():
                            connection.execute(text("create extension if not exists vector with schema extensions"))
                    except Exception:  # not Supabase: the plain form
                        connection.execute(text("create extension if not exists vector"))
                    connection.execute(
                        text(
                            f"create table if not exists {TABLE} ("
                            "id text primary key, document_id uuid not null, chunk_index int not null, "
                            "win int not null default 0, windows int not null default 1, "
                            f"fingerprint text not null, embedding vector({self.dimensions}) not null)"
                        )
                    )
                    connection.execute(
                        text(f"create index if not exists {TABLE}_doc on {TABLE} (document_id, fingerprint)")
                    )
            except OperationalError as error:
                raise VectorStoreUnavailable("The vector database cannot be reached.") from error
            self._ready = True

    def _run(self, sql: str, params=None):
        self.ensure()
        try:
            with self.engine.begin() as connection:
                return connection.execute(text(sql), params or {})
        except OperationalError as error:
            raise VectorStoreUnavailable("The vector database cannot be reached.") from error

    def upsert(self, records: Sequence[VectorRecord]) -> None:
        if not records:
            return
        rows = [
            {
                "id": point_id(r.document_id, r.chunk_index, r.window),
                "document_id": str(r.document_id),
                "chunk_index": r.chunk_index,
                "win": r.window,
                "windows": r.windows,
                "fingerprint": self.fingerprint,
                "embedding": literal(r.vector),
            }
            for r in records
        ]
        self._run(
            f"insert into {TABLE} (id, document_id, chunk_index, win, windows, fingerprint, embedding) "
            "values (:id, cast(:document_id as uuid), :chunk_index, :win, :windows, :fingerprint, "
            "cast(:embedding as vector)) on conflict (id) do update set "
            "windows = excluded.windows, fingerprint = excluded.fingerprint, embedding = excluded.embedding",
            rows,
        )

    def delete_document(self, document_id: UUID, *, from_index: int = 0) -> None:
        """Remove a document's vectors, whichever model made them."""
        self._run(
            f"delete from {TABLE} where document_id = cast(:d as uuid) and chunk_index >= :i",
            {"d": str(document_id), "i": from_index},
        )

    def delete_other_versions(self, document_id: UUID) -> None:
        """Remove vectors left by an earlier model."""
        self._run(
            f"delete from {TABLE} where document_id = cast(:d as uuid) and fingerprint <> :f",
            {"d": str(document_id), "f": self.fingerprint},
        )

    def count(self, document_id: UUID) -> int:
        row = self._run(
            f"select count(*) from {TABLE} where document_id = cast(:d as uuid) and fingerprint = :f",
            {"d": str(document_id), "f": self.fingerprint},
        ).one()
        return int(row[0])

    def complete_chunks(self, document_id: UUID) -> int:
        """How many chunks have all their vectors."""
        row = self._run(
            "select count(*) from (select chunk_index from " + TABLE + " "
            "where document_id = cast(:d as uuid) and fingerprint = :f "
            "group by chunk_index having count(*) >= max(windows)) done",
            {"d": str(document_id), "f": self.fingerprint},
        ).one()
        return int(row[0])

    def search(
        self, vector: list[float], limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]:
        where = "fingerprint = :f"
        params: dict = {"f": self.fingerprint, "q": literal(vector), "n": limit}
        if document_ids:
            where += " and document_id = any(cast(:ids as uuid[]))"
            params["ids"] = [str(d) for d in document_ids]
        rows = self._run(
            f"select document_id, chunk_index, 1 - (embedding <=> cast(:q as vector)) as score "
            f"from {TABLE} where {where} order by embedding <=> cast(:q as vector) limit :n",
            params,
        ).all()
        return [Hit(UUID(str(r[0])), int(r[1]), float(r[2])) for r in rows]

    def close(self) -> None:
        pass
