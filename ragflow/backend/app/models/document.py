from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.index import IndexState


class FileType(StrEnum):
    PDF = "pdf"
    TXT = "txt"
    MD = "md"


class DocumentStatus(StrEnum):
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class OcrStatus(StrEnum):
    OFFERED = "offered"  # damaged pages found; not asked for yet
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class OcrState(BaseModel):
    status: OcrStatus
    damaged_pages: int
    done_pages: int
    error_message: str | None


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_filename: str
    file_type: FileType
    file_size: int
    status: DocumentStatus
    uploaded_at: datetime
    page_count: int | None
    pages_without_text: int | None
    error_message: str | None
    index: IndexState | None = None  # null until the text has been extracted
    ocr: OcrState | None = None  # null unless the PDF has damaged pages


class DocumentDetail(DocumentRead):
    chunk_count: int


class DocumentList(BaseModel):
    items: list[DocumentRead]
    total: int
    max_upload_bytes: int
