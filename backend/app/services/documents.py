"""Document lifecycle: upload, process, read and delete."""

import logging
import threading
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.tables import Document, OcrJob
from app.models.document import DocumentRead, DocumentStatus, FileType, OcrState, OcrStatus
from app.models.index import IndexState
from app.rag.chunking import chunk_pages
from app.rag.extraction import ExtractionError, extract
from app.repositories.documents import DocumentRepository
from app.repositories.index import IndexRepository, pending_row
from app.services import validation
from app.services.storage import DELETING_SUFFIX, PARTIAL_SUFFIX, FileStorage

logger = logging.getLogger("app.documents")
# Deletions run one at a time (there is a single backend process), so a repeated
# request finds no record instead of racing the first one.
_DELETE_LOCK = threading.Lock()


class DocumentService:
    def __init__(
        self,
        session: Session,
        storage: FileStorage,
        settings: Settings,
        on_change: Callable[[], None] = lambda: None,  # wakes the index worker
        owner_id: str | None = None,
    ) -> None:
        # Requests always pass the verified user. None is for internal work
        # (startup recovery) that has to see every document.
        self.owner_id = owner_id
        self.on_change = on_change
        self.session = session
        self.storage = storage
        self.settings = settings
        self.repository = DocumentRepository(session)

    def upload(self, filename: str | None, content_type: str | None, stream: BinaryIO) -> Document:
        """Validate and store a file, then extract and chunk it.

        Invalid uploads raise and leave nothing behind. A valid file whose text
        cannot be extracted is kept with status ``failed`` and the reason.
        """
        if self.owner_id is None:
            raise RuntimeError("An upload needs an owner")
        if self.repository.count_owned(self.owner_id) >= self.settings.max_documents_per_user:
            raise AppError(
                409, "document_limit", "Document limit reached. Delete one before uploading more."
            )
        name = validation.sanitize_filename(filename)
        file_type = validation.detect_file_type(name, content_type)
        document_id = uuid4()
        temporary, size = self.storage.write_temporary(
            stream, document_id, self.settings.max_upload_bytes
        )
        try:
            validation.check_content(temporary, file_type)
            document = Document(
                id=document_id,
                original_filename=name,
                stored_filename=f"{document_id.hex}.{file_type}",
                file_type=file_type,
                file_size=size,
                status=DocumentStatus.PROCESSING,
                uploaded_at=datetime.now(timezone.utc),
                owner_id=self.owner_id,
            )
            # Record first, so a stored file never exists without a row.
            self.repository.add(document)
            self.session.commit()
            try:
                path = self.storage.promote(temporary, document.stored_filename)
            except OSError:
                self.repository.delete(document)
                self.session.commit()
                raise
        finally:
            temporary.unlink(missing_ok=True)

        self._process(document, path, file_type)
        logger.info(
            "document processed",
            extra={"document_id": document.id, "status": document.status, "bytes": size},
        )
        return document

    def _process(self, document: Document, path: Path, file_type: FileType) -> None:
        document_id = document.id
        try:
            result = extract(
                path,
                file_type,
                max_pages=self.settings.max_pdf_pages,
                max_chars=self.settings.max_extracted_chars,
            )
            chunks = chunk_pages(
                result.pages, size=self.settings.chunk_size, overlap=self.settings.chunk_overlap
            )
            self.repository.add_chunks(document_id, chunks)
            document.page_count = result.page_count
            document.pages_without_text = result.pages_without_text
            document.status = DocumentStatus.READY
            # Queued in the same transaction, so a ready document is never forgotten.
            self.session.add(pending_row(document_id))
            if result.damaged_pages and self.settings.ocr_enabled:
                self.session.add(
                    OcrJob(
                        document_id=document_id,
                        status=OcrStatus.OFFERED,
                        damaged_pages=list(result.damaged_pages),
                    )
                )
            self.session.commit()
            self.on_change()
        except ExtractionError as error:
            self._mark_failed(document_id, str(error))
        except Exception:
            logger.exception("document processing failed", extra={"document_id": document_id})
            self._mark_failed(document_id, "Processing failed because of an internal error.")

    def _mark_failed(self, document_id: UUID, reason: str) -> None:
        self.session.rollback()  # discard any partly written chunks
        document = self.get(document_id)
        document.status = DocumentStatus.FAILED
        document.error_message = reason
        self.session.commit()

    def list_page(self, limit: int, offset: int) -> tuple[Sequence[Document], int]:
        return self.repository.list_page(limit, offset, self.owner_id)

    def get(self, document_id: UUID) -> Document:
        document = self.repository.get(document_id)
        # Someone else's document answers exactly like a missing one.
        if document is None or (self.owner_id is not None and document.owner_id != self.owner_id):
            raise AppError(404, "document_not_found", "Document not found.")
        return document

    def describe(self, documents: Sequence[Document]) -> list[DocumentRead]:
        """API views of documents, each with its indexing state."""
        states = IndexRepository(self.session).for_documents([d.id for d in documents])
        views = [DocumentRead.model_validate(document) for document in documents]
        jobs = self.repository.ocr_jobs([d.id for d in documents])
        for view in views:
            if state := states.get(view.id):
                view.index = IndexState.model_validate(state)
            if job := jobs.get(view.id):
                view.ocr = OcrState(
                    status=job.status,
                    damaged_pages=len(job.damaged_pages),
                    done_pages=job.done_pages,
                    error_message=job.error_message,
                )
        return views

    def reindex(self, document_id: UUID) -> Document:
        document = self.get(document_id)
        if document.status != DocumentStatus.READY:
            raise AppError(409, "not_ready", "Only documents with extracted text can be indexed.")
        repository = IndexRepository(self.session)
        if repository.get(document_id) is None:
            self.session.add(pending_row(document_id))
        elif not repository.queue(document_id):
            raise AppError(409, "indexing", "This document is being indexed right now.")
        self.session.commit()
        self.on_change()
        return document

    def request_ocr(self, document_id: UUID, *, available: bool) -> Document:
        """Queue OCR of the damaged pages, or try a failed run again."""
        document = self.get(document_id)
        job = self.session.get(OcrJob, document_id)
        if job is None or job.status not in (OcrStatus.OFFERED, OcrStatus.FAILED):
            raise AppError(409, "ocr_not_offered", "OCR is not waiting to run for this document.")
        if not available:
            message = "OCR is not installed. Run “python -m app.download_ocr” in the backend folder."
            raise AppError(503, "ocr_not_installed", message)
        job.status, job.done_pages, job.error_message = OcrStatus.PENDING, 0, None
        self.session.commit()
        self.on_change()
        return document

    def chunk_count(self, document_id: UUID) -> int:
        return self.repository.count_chunks(document_id)

    def delete(self, document_id: UUID) -> None:
        with _DELETE_LOCK:
            self._delete(document_id)

    def _delete(self, document_id: UUID) -> None:
        document = self.get(document_id)
        if document.status == DocumentStatus.PROCESSING:
            raise AppError(409, "document_processing", "The document is still being processed.")

        set_aside = self.storage.begin_delete(document.stored_filename)
        try:
            self.repository.delete(document)
            self.session.commit()
        except Exception:
            self.session.rollback()
            if set_aside:
                self.storage.restore(set_aside)
            raise

        self.on_change()
        if set_aside:
            try:
                set_aside.unlink(missing_ok=True)
            except OSError:  # removed at next startup
                logger.warning("could not remove file yet", extra={"document_id": document_id})
        logger.info("document deleted", extra={"document_id": document_id})

    def recover(self) -> None:
        """Tidy up after a process that stopped midway. Run once at startup."""
        for document in self.repository.list_processing():
            document.status = DocumentStatus.FAILED
            document.error_message = (
                "Processing was interrupted. Delete the document and upload it again."
            )
        self.session.commit()

        for path in self.storage.leftovers(PARTIAL_SUFFIX):
            path.unlink(missing_ok=True)
        for path in self.storage.leftovers(DELETING_SUFFIX):
            try:
                record = self.repository.get(UUID(path.name.split(".", 1)[0]))
            except ValueError:
                continue  # not one of ours
            if record is None:
                path.unlink(missing_ok=True)
            else:
                self.storage.restore(path)
