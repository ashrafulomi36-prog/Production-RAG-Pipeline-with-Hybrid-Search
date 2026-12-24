"""Table definitions, written to work on SQLite and PostgreSQL."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """SQLite drops time zones, so restore UTC when reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class Base(DeclarativeBase):
    pass


class Document(Base):
    """File metadata only. The text lives in ``document_chunks``."""

    __tablename__ = "documents"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(64), unique=True)
    file_type: Mapped[str] = mapped_column(String(8))
    file_size: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    # Verified token subject of the uploader. NULL only for rows that predate
    # authentication; nobody can read those until ``python -m app.claim_legacy``.
    owner_id: Mapped[str | None] = mapped_column(String(64), index=True)
    page_count: Mapped[int | None]
    pages_without_text: Mapped[int | None]
    error_message: Mapped[str | None] = mapped_column(String(500))


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    page_start: Mapped[int | None]
    page_end: Mapped[int | None]
    char_start: Mapped[int]
    char_end: Mapped[int]


class DocumentIndex(Base):
    """Vector indexing state of a document whose text was extracted."""

    __tablename__ = "document_index"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(16), index=True)
    # Fingerprint of the embedding profile; empty until indexing first starts.
    model: Mapped[str | None] = mapped_column(String(64))
    indexed_chunks: Mapped[int] = mapped_column(default=0)
    total_chunks: Mapped[int] = mapped_column(default=0)
    # No longer used: long chunks are split. Kept because existing databases have it.
    truncated_chunks: Mapped[int] = mapped_column(default=0)
    attempts: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(String(500))
    # Not picked up before this time (retry delay, and queue order).
    available_at: Mapped[datetime] = mapped_column(UTCDateTime)


class OcrJob(Base):
    """A PDF with damaged pages: OCR is offered, and run when asked for."""

    __tablename__ = "ocr_jobs"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(16), index=True)
    damaged_pages: Mapped[list[int]] = mapped_column(JSON)
    done_pages: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(String(500))


class OcrPageText(Base):
    """Text the browser read from one damaged page, kept until every page has arrived."""

    __tablename__ = "ocr_page_texts"

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)


class VectorCleanup(Base):
    """A deleted document whose vectors still have to be removed."""

    __tablename__ = "vector_cleanup"

    document_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime)


class UsageCounter(Base):
    """How many times a user did something today (UTC), for daily quotas."""

    __tablename__ = "usage_counters"

    owner_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    count: Mapped[int] = mapped_column(default=0)
