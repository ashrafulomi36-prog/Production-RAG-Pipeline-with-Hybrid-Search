from collections.abc import Sequence
from dataclasses import asdict
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.tables import Document, DocumentChunk, DocumentIndex, OcrJob
from app.models.document import DocumentStatus
from app.rag.chunking import Chunk
from app.repositories.index import IndexRepository


class DocumentRepository:
    """Methods change the session; the caller decides when to commit."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, document: Document) -> None:
        self.session.add(document)

    def get(self, document_id: UUID) -> Document | None:
        return self.session.get(Document, document_id)

    def list_page(
        self, limit: int, offset: int, owner_id: str | None = None
    ) -> tuple[Sequence[Document], int]:
        mine = [] if owner_id is None else [Document.owner_id == owner_id]
        query = (
            select(Document)
            .where(*mine)
            .order_by(Document.uploaded_at.desc(), Document.id)
            .limit(limit)
            .offset(offset)
        )
        total = self.session.scalar(select(func.count()).select_from(Document).where(*mine))
        return self.session.scalars(query).all(), total or 0

    def owned_ids(self, owner_id: str, requested: Sequence[UUID] | None = None) -> list[UUID]:
        """Ids of this user's documents, limited to ``requested`` when given."""
        query = select(Document.id).where(Document.owner_id == owner_id)
        if requested:
            query = query.where(Document.id.in_(requested))
        return list(self.session.scalars(query))

    def count_owned(self, owner_id: str) -> int:
        query = select(func.count()).select_from(Document).where(Document.owner_id == owner_id)
        return self.session.scalar(query) or 0

    def list_processing(self) -> Sequence[Document]:
        query = select(Document).where(Document.status == DocumentStatus.PROCESSING)
        return self.session.scalars(query).all()

    def add_chunks(self, document_id: UUID, chunks: Sequence[Chunk]) -> None:
        for chunk in chunks:
            fields = asdict(chunk)
            fields["chunk_index"] = fields.pop("index")
            self.session.add(DocumentChunk(document_id=document_id, **fields))

    def delete_chunks(self, document_id: UUID) -> None:
        self.session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))

    def ocr_jobs(self, document_ids: Sequence[UUID]) -> dict[UUID, OcrJob]:
        query = select(OcrJob).where(OcrJob.document_id.in_(document_ids))
        return {job.document_id: job for job in self.session.scalars(query)}

    def count_chunks(self, document_id: UUID) -> int:
        query = select(func.count()).where(DocumentChunk.document_id == document_id)
        return self.session.scalar(query) or 0

    def delete(self, document: Document) -> None:
        index = IndexRepository(self.session)
        row = index.get(document.id)
        if row is not None and row.model:  # vectors may exist: remember to remove them
            index.add_cleanup(document.id)
        for table in (DocumentChunk, DocumentIndex, OcrJob):
            self.session.execute(delete(table).where(table.document_id == document.id))
        self.session.delete(document)
