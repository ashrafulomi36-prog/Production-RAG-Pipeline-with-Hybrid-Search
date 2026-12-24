"""Keep the vector store in step with SQLite, which is the source of truth.

All vector writes and deletes happen on one worker thread, so a cleanup can
never be overtaken by an older write for the same document.
"""

import logging
import threading
import time
import traceback
from collections.abc import Callable
from datetime import timedelta
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from app.models.index import IndexStatus
from app.rag.embeddings import Embedder, ModelUnavailable
from app.rag.text import embedding_text
from app.rag.vector_store import VectorRecord, VectorStore, VectorStoreUnavailable
from app.rag.windows import split_windows
from app.repositories.index import IndexRepository, now, pending_row

if TYPE_CHECKING:
    from app.services.ocr import OcrRunner

logger = logging.getLogger("app.indexing")

MAX_ATTEMPTS = 4  # the first try and three retries
RETRY_SECONDS = 5
UNAVAILABLE_SECONDS = 30


class Indexer:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        embedder: Embedder,
        store: VectorStore,
        *,
        batch_size: int,
        should_stop: Callable[[], bool] = lambda: False,
    ) -> None:
        self.sessions = sessions
        self.embedder = embedder
        self.store = store
        self.batch_size = batch_size
        self.should_stop = should_stop
        self.problem: str | None = None  # why indexing is currently stalled

    def reconcile(self) -> None:
        """Repair state after a restart, an upgrade or a lost vector folder."""
        with self.sessions() as session:
            repository = IndexRepository(session)
            for document_id in repository.ready_without_row():
                session.add(pending_row(document_id))
            session.commit()

            completed = []
            for row in repository.all():
                if row.status == IndexStatus.INDEXING:
                    repository.queue_interrupted(row.document_id)
                elif row.model and row.model != self.embedder.fingerprint:
                    repository.queue(row.document_id)
                elif row.status == IndexStatus.COMPLETED:
                    completed.append((row.document_id, row.total_chunks))
            session.commit()

        for document_id, total in completed:
            try:
                stored = self.store.complete_chunks(document_id)
            except VectorStoreUnavailable as error:
                self.problem = str(error)
                return
            if stored != total:
                with self.sessions() as session:
                    IndexRepository(session).queue(document_id)
                    session.commit()

    def run_once(self) -> bool:
        """Do one unit of work. False when there is nothing to do now."""
        cleaned = self.clean_up()
        with self.sessions() as session:
            repository = IndexRepository(session)
            document_id = repository.next_pending()
            # Without a model, documents just wait; no attempt is used up.
            if document_id is None or not self.embedder.available():
                return cleaned
            repository.set_values(
                document_id,
                status=IndexStatus.INDEXING,
                model=self.embedder.fingerprint,
                indexed_chunks=0,
                truncated_chunks=0,
            )
            session.commit()
        self.problem = None  # trying again; set anew if it still fails
        self._index(document_id)
        return True

    def clean_up(self) -> bool:
        """Remove vectors that are no longer wanted. Also used between OCR pages."""
        with self.sessions() as session:
            document_ids = IndexRepository(session).cleanups()
        removed = False
        for document_id in document_ids:
            try:
                self.store.delete_document(document_id)
            except VectorStoreUnavailable as error:
                self.problem = str(error)
                break  # the note stays, so this is retried
            with self.sessions() as session:
                IndexRepository(session).remove_cleanup(document_id)
                session.commit()
            removed = True
        return removed

    def step(self, document_id: UUID, seconds: float) -> None:
        """Embed for up to ``seconds``, stopping between batches, then return.

        For hosts with no background thread (serverless): the browser calls this again
        until the document is completed. Progress is kept in ``indexed_chunks``.
        """
        self.clean_up()
        with self.sessions() as session:
            repository = IndexRepository(session)
            row = repository.get(document_id)
            if row is None or row.status in (IndexStatus.COMPLETED, IndexStatus.FAILED):
                return
            if not self.embedder.available():
                self.problem = "The embedding model could not be loaded."
                return
            if row.status == IndexStatus.PENDING:
                repository.set_values(
                    document_id,
                    status=IndexStatus.INDEXING,
                    model=self.embedder.fingerprint,
                    indexed_chunks=0,
                    truncated_chunks=0,
                )
                session.commit()
        self.problem = None
        self._index(document_id, deadline=time.monotonic() + seconds)

    def _index(self, document_id: UUID, deadline: float | None = None) -> None:
        try:
            self._embed_and_store(document_id, deadline)
        except (ModelUnavailable, VectorStoreUnavailable) as error:
            # Not this document's fault: wait, without using up its retries.
            self.problem = str(error)
            self._update(
                document_id,
                status=IndexStatus.PENDING,
                error_message=str(error),
                available_at=now() + timedelta(seconds=UNAVAILABLE_SECONDS),
            )
        except Exception as error:
            # Messages can quote document text, so log only the type and location.
            logger.error(
                "indexing failed",
                extra={
                    "document_id": document_id,
                    "error_type": type(error).__name__,
                    "where": "".join(traceback.format_tb(error.__traceback__, limit=-3)),
                },
            )
            self._record_failure(document_id)

    def _embed_and_store(self, document_id: UUID, deadline: float | None = None) -> None:
        with self.sessions() as session:
            repository = IndexRepository(session)
            chunks = repository.chunks(document_id)
            from_pdf = repository.file_type(document_id) == "pdf"
            row = repository.get(document_id)
            # A fresh run starts at 0; a resumed one carries on where the last request stopped.
            begin = min(row.indexed_chunks or 0, len(chunks)) if row else 0
        self._update(document_id, total_chunks=len(chunks), error_message=None)

        for start in range(begin, len(chunks), self.batch_size):
            # Handle deletions between batches, then make sure ours still exists.
            self.clean_up()
            if self.should_stop() or not self._exists(document_id):
                return  # an interrupted row is re-queued at the next start
            batch = chunks[start : start + self.batch_size]
            texts: list[str] = []
            places: list[tuple[int, int, int]] = []  # chunk, window, window count
            for index, text in batch:
                prepared = embedding_text(text, from_pdf=from_pdf)
                windows = split_windows(prepared, self.embedder.fits)
                texts.extend(windows)
                places.extend((index, number, len(windows)) for number in range(len(windows)))
            vectors = self.embedder.embed_passages(texts)
            self.store.upsert(
                [
                    VectorRecord(document_id, index, vector, window, count)
                    for (index, window, count), vector in zip(places, vectors, strict=True)
                ]
            )
            still_there = self._update(
                document_id,
                indexed_chunks=start + len(batch),
            )
            if not still_there:  # deleted while this batch was being written
                with self.sessions() as session:
                    IndexRepository(session).add_cleanup(document_id)
                    session.commit()
                self.clean_up()
                return
            if deadline is not None and time.monotonic() >= deadline and start + len(batch) < len(chunks):
                return  # out of time for this request; it stays "indexing" and is resumed

        # Drop leftovers from an earlier run that produced more chunks.
        if chunks:
            self.store.delete_document(document_id, from_index=len(chunks))
        # Only now that every new vector is stored are the old ones removed.
        self.store.delete_other_versions(document_id)
        self._update(document_id, status=IndexStatus.COMPLETED, attempts=0, error_message=None)
        self.problem = None
        self.clean_up()
        logger.info("document indexed", extra={"document_id": document_id, "chunks": len(chunks)})

    def _record_failure(self, document_id: UUID) -> None:
        with self.sessions() as session:
            repository = IndexRepository(session)
            row = repository.get(document_id)
            if row is None:
                return
            attempts = row.attempts + 1
            failed = attempts >= MAX_ATTEMPTS
            repository.set_values(
                document_id,
                status=IndexStatus.FAILED if failed else IndexStatus.PENDING,
                attempts=attempts,
                error_message="Embedding failed. Retry, or check the backend log."
                if failed
                else "Embedding failed; it will be tried again.",
                available_at=now() + timedelta(seconds=RETRY_SECONDS * attempts),
            )
            session.commit()

    def _exists(self, document_id: UUID) -> bool:
        with self.sessions() as session:
            return IndexRepository(session).get(document_id) is not None

    def _update(self, document_id: UUID, **values: object) -> bool:
        with self.sessions() as session:
            found = IndexRepository(session).set_values(document_id, **values)
            session.commit()
        return bool(found)


class IndexWorker:
    """One background thread. Its queue is the database, so it survives restarts."""

    def __init__(
        self, indexer: Indexer, ocr: "OcrRunner | None" = None, *, idle_seconds: float = 2.0
    ) -> None:
        self.indexer = indexer
        self.ocr = ocr
        self.idle_seconds = idle_seconds
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="indexer", daemon=True)
        indexer.should_stop = self._stop.is_set
        if ocr:
            ocr.should_stop = self._stop.is_set

    def start(self) -> None:
        self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread.is_alive():
            self._thread.join(timeout=30)

    def _run(self) -> None:
        self._guarded(self.indexer.reconcile)
        if self.ocr:
            self._guarded(self.ocr.reconcile)
        while not self._stop.is_set():
            # OCR is slow, so it only runs when nothing is waiting to be indexed.
            busy = self._guarded(self.indexer.run_once)
            if not busy and self.ocr:
                busy = self._guarded(self.ocr.run_once)
            if not busy:
                self._wake.wait(self.idle_seconds)
                self._wake.clear()

    def _guarded(self, step: Callable[[], object]) -> object:
        try:
            return step()
        except Exception as error:  # the thread must survive a bad step
            logger.error("indexing step failed", extra={"error_type": type(error).__name__})
            return False


class InlineWorker:
    """Stands in for ``IndexWorker`` where nothing can run in the background.

    ``wake`` is what the services call after a change; here it does the one thing that
    must not wait, removing the vectors of deleted documents, right away.
    """

    def __init__(self, indexer: Indexer) -> None:
        self.indexer = indexer

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def wake(self) -> None:
        try:
            self.indexer.clean_up()
        except Exception:  # a failed cleanup is retried by the next change
            logger.warning("cleanup failed", exc_info=True)
