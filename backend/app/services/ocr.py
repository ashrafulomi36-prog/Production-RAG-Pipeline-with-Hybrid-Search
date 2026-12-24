"""Read damaged PDF pages with OCR, then replace the document's chunks.

Runs on the index worker thread, so chunks are never replaced while they are
being embedded.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.tables import Document, OcrJob
from app.models.document import FileType, OcrStatus
from app.rag.chunking import chunk_pages
from app.rag.extraction import PageText, extract
from app.rag.keyword import KeywordIndex
from app.rag.ocr import OcrEngine
from app.repositories.documents import DocumentRepository
from app.repositories.index import IndexRepository

logger = logging.getLogger("app.ocr")

FAILED_MESSAGE = "OCR failed. Retry, or check the backend log."


def replace_chunks(
    sessions: sessionmaker[Session],
    keywords: KeywordIndex,
    settings: Settings,
    document_id: UUID,
    pages: list[PageText],
) -> None:
    """Swap a document's chunks for ones made from ``pages`` and queue it for indexing again."""
    chunks = chunk_pages(pages, size=settings.chunk_size, overlap=settings.chunk_overlap)
    with sessions() as session:
        job = session.get(OcrJob, document_id)
        if job is None:
            return
        repository = DocumentRepository(session)
        repository.delete_chunks(document_id)
        repository.add_chunks(document_id, chunks)
        job.status = OcrStatus.COMPLETED
        index = IndexRepository(session)
        # All old vectors go: a new chunk may need fewer windows than the old one.
        index.add_cleanup(document_id)
        index.queue(document_id)
        session.commit()
    # After the commit, so anything read from now on is the new text.
    keywords.discard(document_id)
    logger.info("ocr finished", extra={"document_id": document_id, "chunks": len(chunks)})


class OcrRunner:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        engine: OcrEngine,
        keywords: KeywordIndex,
        upload_dir: Path,
        settings: Settings,
        *,
        between_pages: Callable[[], object] = lambda: None,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> None:
        self.sessions = sessions
        self.engine = engine
        self.keywords = keywords
        self.upload_dir = upload_dir
        self.settings = settings
        self.between_pages = between_pages  # pending deletions are handled here
        self.should_stop = should_stop

    def reconcile(self) -> None:
        """A job interrupted by a restart starts again."""
        with self.sessions() as session:
            for job in session.scalars(select(OcrJob).where(OcrJob.status == OcrStatus.RUNNING)):
                job.status, job.done_pages = OcrStatus.PENDING, 0
            session.commit()

    def run_once(self) -> bool:
        """Do one document. False when there is nothing to do."""
        with self.sessions() as session:
            job = session.scalar(
                select(OcrJob).where(OcrJob.status == OcrStatus.PENDING).limit(1)
            )
            if job is None or not self.engine.available():
                return False
            document_id, pages = job.document_id, list(job.damaged_pages)
            stored = session.get(Document, document_id).stored_filename
            job.status, job.done_pages, job.error_message = OcrStatus.RUNNING, 0, None
            session.commit()
        try:
            self._run(document_id, self.upload_dir / stored, pages)
        except Exception as error:
            # Messages can quote document text, so log only the type.
            logger.error(
                "ocr failed",
                extra={"document_id": document_id, "error_type": type(error).__name__},
            )
            self._update(document_id, status=OcrStatus.FAILED, error_message=FAILED_MESSAGE)
        return True

    def _run(self, document_id: UUID, path: Path, damaged: list[int]) -> None:
        extraction = extract(
            path,
            FileType.PDF,
            max_pages=self.settings.max_pdf_pages,
            max_chars=self.settings.max_extracted_chars,
        )
        texts = {page.page_number: page.text for page in extraction.pages}
        for done, number in enumerate(damaged, start=1):
            self.between_pages()
            if self.should_stop():
                return  # starts again at the next start
            text = self.engine.read_page(path, number).replace("\x00", "").strip()
            if text:  # if OCR finds nothing, keep what was extracted
                texts[number] = text
            if not self._update(document_id, done_pages=done):
                return  # the document was deleted
        pages = [PageText(text, number) for number, text in sorted(texts.items())]
        self._replace(document_id, pages)

    def _replace(self, document_id: UUID, pages: list[PageText]) -> None:
        replace_chunks(self.sessions, self.keywords, self.settings, document_id, pages)
        self.between_pages()

    def _update(self, document_id: UUID, **values: object) -> bool:
        with self.sessions() as session:
            job = session.get(OcrJob, document_id)
            if job is None:
                return False
            for name, value in values.items():
                setattr(job, name, value)
            session.commit()
        return True
