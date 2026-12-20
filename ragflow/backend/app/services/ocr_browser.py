"""OCR done in the visitor's browser: the server only takes the text back.

The browser renders each damaged page, reads it with Tesseract compiled to WebAssembly
(tesseract.js) and sends the text. When every damaged page has arrived, the document's
chunks are rebuilt (undamaged pages keep their extracted text) and it is indexed again.
So nothing has to be installed on the server, which is what Vercel needs.
"""

import logging
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.db.tables import Document, OcrJob, OcrPageText
from app.models.document import FileType, OcrStatus
from app.rag.extraction import PageText, extract
from app.rag.keyword import KeywordIndex
from app.services.ocr import replace_chunks
from app.services.storage import FileStorage

logger = logging.getLogger("app.ocr")
MAX_PAGE_CHARS = 100_000


class BrowserOcr:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        storage: FileStorage,
        keywords: KeywordIndex,
        settings: Settings,
    ) -> None:
        self.sessions, self.storage, self.keywords, self.settings = sessions, storage, keywords, settings

    @staticmethod
    def _job(session: Session, document_id: UUID) -> OcrJob:
        job = session.get(OcrJob, document_id)
        if job is None:
            raise AppError(409, "ocr_not_offered", "This document has no damaged pages to read.")
        return job

    @staticmethod
    def _done(session: Session, document_id: UUID) -> list[int]:
        query = select(OcrPageText.page).where(OcrPageText.document_id == document_id).order_by(OcrPageText.page)
        return list(session.scalars(query))

    def pages(self, session: Session, document_id: UUID) -> dict:
        job = self._job(session, document_id)
        return {"pages": sorted(job.damaged_pages), "done": self._done(session, document_id)}

    def start(self, session: Session, document_id: UUID) -> None:
        """Begin, or carry on after the tab was closed: pages already received are kept."""
        job = self._job(session, document_id)
        if job.status == OcrStatus.COMPLETED:
            raise AppError(409, "ocr_done", "OCR has already been applied to this document.")
        job.status, job.error_message = OcrStatus.RUNNING, None
        job.done_pages = len(self._done(session, document_id))
        session.commit()
        if job.done_pages >= len(job.damaged_pages):  # every page arrived before a tab closed
            self._finish(session, document_id)

    def submit(self, session: Session, document_id: UUID, page: int, text: str) -> None:
        job = self._job(session, document_id)
        if job.status != OcrStatus.RUNNING:
            raise AppError(409, "ocr_not_running", "Start OCR for this document first.")
        if page not in job.damaged_pages:
            raise AppError(400, "page_not_damaged", "That page does not need OCR.")
        clean = text.replace("\x00", "").strip()[:MAX_PAGE_CHARS]
        row = session.get(OcrPageText, (document_id, page))
        if row is None:
            session.add(OcrPageText(document_id=document_id, page=page, text=clean))
        else:
            row.text = clean
        session.flush()
        job.done_pages = len(self._done(session, document_id))
        session.commit()
        if job.done_pages >= len(job.damaged_pages):
            self._finish(session, document_id)

    def fail(self, session: Session, document_id: UUID, message: str) -> None:
        job = self._job(session, document_id)
        job.status, job.error_message = OcrStatus.FAILED, message[:500]
        session.commit()

    def _finish(self, session: Session, document_id: UUID) -> None:
        try:
            document = session.get(Document, document_id)
            path = self.storage.path_for(document.stored_filename)
            extraction = extract(
                path, FileType.PDF, max_pages=self.settings.max_pdf_pages, max_chars=self.settings.max_extracted_chars
            )
            texts = {page.page_number: page.text for page in extraction.pages}
            for row in session.scalars(select(OcrPageText).where(OcrPageText.document_id == document_id)):
                if row.text:  # if OCR found nothing on a page, keep what was extracted
                    texts[row.page] = row.text
            pages = [PageText(text, number) for number, text in sorted(texts.items())]
            replace_chunks(self.sessions, self.keywords, self.settings, document_id, pages)
            session.execute(delete(OcrPageText).where(OcrPageText.document_id == document_id))
            session.commit()
            session.expire_all()
        except Exception as error:
            session.rollback()
            logger.error("ocr finish failed", extra={"document_id": document_id, "error_type": type(error).__name__})
            self.fail(session, document_id, "OCR text could not be applied. Try again.")
