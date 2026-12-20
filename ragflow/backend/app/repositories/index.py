"""Queries for indexing state and pending vector cleanups.

Updates are plain ``UPDATE`` statements: a document may be deleted while the
worker is busy with it, and that must not raise.
"""

from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.db.tables import Document, DocumentChunk, DocumentIndex, VectorCleanup
from app.models.document import DocumentStatus
from app.models.index import IndexStatus


def now() -> datetime:
    return datetime.now(timezone.utc)


def pending_row(document_id: UUID) -> DocumentIndex:
    return DocumentIndex(document_id=document_id, status=IndexStatus.PENDING, available_at=now())


class IndexRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, document_id: UUID) -> DocumentIndex | None:
        return self.session.get(DocumentIndex, document_id, populate_existing=True)

    def for_documents(self, document_ids: Sequence[UUID]) -> dict[UUID, DocumentIndex]:
        query = select(DocumentIndex).where(DocumentIndex.document_id.in_(document_ids))
        return {row.document_id: row for row in self.session.scalars(query)}

    def all(self) -> Sequence[DocumentIndex]:
        return self.session.scalars(select(DocumentIndex)).all()

    def set_values(self, document_id: UUID, **values: object) -> int:
        statement = update(DocumentIndex).where(DocumentIndex.document_id == document_id)
        return self.session.execute(statement.values(**values)).rowcount

    def queue(self, document_id: UUID) -> bool:
        """Mark for (re)indexing. False if the worker is on it right now."""
        statement = (
            update(DocumentIndex)
            .where(
                DocumentIndex.document_id == document_id,
                DocumentIndex.status != IndexStatus.INDEXING,
            )
            .values(
                status=IndexStatus.PENDING,
                indexed_chunks=0,
                truncated_chunks=0,
                attempts=0,
                error_message=None,
                available_at=now(),
            )
        )
        return self.session.execute(statement).rowcount == 1

    def queue_interrupted(self, document_id: UUID) -> None:
        self.set_values(document_id, status=IndexStatus.PENDING, indexed_chunks=0, available_at=now())

    def next_pending(self) -> UUID | None:
        query = (
            select(DocumentIndex.document_id)
            .where(
                DocumentIndex.status == IndexStatus.PENDING, DocumentIndex.available_at <= now()
            )
            .order_by(DocumentIndex.available_at)
            .limit(1)
        )
        return self.session.scalar(query)

    def ready_without_row(self) -> Sequence[UUID]:
        """Documents extracted before indexing existed."""
        query = (
            select(Document.id)
            .outerjoin(DocumentIndex)
            .where(Document.status == DocumentStatus.READY, DocumentIndex.document_id.is_(None))
        )
        return self.session.scalars(query).all()

    def queue_all(self) -> int:
        """Re-index everything that is ready. Returns how many were queued."""
        for document_id in self.ready_without_row():
            self.session.add(pending_row(document_id))
        self.session.flush()
        return sum(self.queue(row.document_id) for row in self.all())

    def completed_ids(self) -> Sequence[UUID]:
        query = select(DocumentIndex.document_id).where(
            DocumentIndex.status == IndexStatus.COMPLETED
        )
        return self.session.scalars(query).all()

    def count_unindexed(self, document_ids: Sequence[UUID] | None = None) -> int:
        query = select(func.count()).where(DocumentIndex.status != IndexStatus.COMPLETED)
        if document_ids:
            query = query.where(DocumentIndex.document_id.in_(document_ids))
        return self.session.scalar(query.select_from(DocumentIndex))

    def passages(
        self, document_ids: set[UUID]
    ) -> dict[tuple[UUID, int], tuple[DocumentChunk, Document]]:
        query = (
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.id.in_(document_ids), Document.status == DocumentStatus.READY)
        )
        return {
            (chunk.document_id, chunk.chunk_index): (chunk, document)
            for chunk, document in self.session.execute(query)
        }

    def chunks_on_pages(
        self, pages: Sequence[int], document_ids: Sequence[UUID] | None = None
    ) -> list[tuple[DocumentChunk, Document]]:
        """Chunks with text from any of these PDF pages, in reading order."""
        overlaps = [
            (DocumentChunk.page_start <= page) & (DocumentChunk.page_end >= page) for page in pages
        ]
        query = (
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(Document.status == DocumentStatus.READY, or_(*overlaps))
            .order_by(Document.uploaded_at, Document.id, DocumentChunk.chunk_index)
        )
        if document_ids:
            query = query.where(Document.id.in_(document_ids))
        return [tuple(row) for row in self.session.execute(query)]

    def counts(self, owner_id: str | None = None) -> dict[str, int]:
        query = select(DocumentIndex.status, func.count())
        if owner_id is not None:
            query = query.join(Document, Document.id == DocumentIndex.document_id).where(
                Document.owner_id == owner_id
            )
        return dict(self.session.execute(query.group_by(DocumentIndex.status)).all())

    def chunks(self, document_id: UUID) -> Sequence[tuple[int, str]]:
        query = (
            select(DocumentChunk.chunk_index, DocumentChunk.text)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return [tuple(row) for row in self.session.execute(query)]

    def file_type(self, document_id: UUID) -> str | None:
        return self.session.scalar(select(Document.file_type).where(Document.id == document_id))

    def cleanups(self) -> Sequence[UUID]:
        return self.session.scalars(select(VectorCleanup.document_id)).all()

    def add_cleanup(self, document_id: UUID) -> None:
        self.session.merge(VectorCleanup(document_id=document_id, requested_at=now()))

    def remove_cleanup(self, document_id: UUID) -> None:
        row = self.session.get(VectorCleanup, document_id)
        if row:
            self.session.delete(row)
