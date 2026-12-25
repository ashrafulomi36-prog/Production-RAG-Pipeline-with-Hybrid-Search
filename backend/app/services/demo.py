"""The sample documents of the public demo: loading them and finishing their indexing."""

import json
import logging
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.tables import Document, DocumentIndex, OcrJob
from app.models.document import OcrStatus
from app.models.index import IndexStatus
from app.services.documents import DocumentService
from app.services.storage import FileStorage

logger = logging.getLogger("app.demo")
CONTENT_TYPES = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown"}


def seed(
    session: Session, settings: Settings, storage: FileStorage, *, replace: bool = False
) -> list[tuple[str, str]]:
    """Add the documents listed in ``manifest.json`` that are missing. Returns (name, outcome)."""
    manifest = json.loads((settings.demo_dir / "manifest.json").read_text(encoding="utf-8"))
    service = DocumentService(session, storage, settings, owner_id=settings.demo_owner_id)
    existing = {d.original_filename: d for d in service.list_page(200, 0)[0]}
    outcomes: list[tuple[str, str]] = []
    for entry in manifest["documents"]:
        name = entry["file"]
        if entry.get("ocr") and not settings.ocr_enabled:
            outcomes.append((name, "skipped (OCR is off here)"))
            continue
        if name in existing:
            if not replace:
                outcomes.append((name, "kept"))
                continue
            service.delete(existing[name].id)
        path: Path = settings.demo_dir / name
        with path.open("rb") as stream:
            document = service.upload(name, CONTENT_TYPES[path.suffix], stream)
        outcomes.append((name, document.status))
        if entry.get("ocr") and settings.ocr_enabled and settings.ocr_mode == "server" and document.status == "ready":
            try:
                service.request_ocr(document.id, available=True)
                outcomes.append((name, "OCR queued"))
            except Exception as error:  # the sample still works without it
                logger.warning("OCR not queued: %s", error)
    return outcomes


def needing_ocr(session: Session, settings: Settings) -> list[dict]:
    """Demo documents whose OCR is waiting for the administrator's browser."""
    query = (
        select(Document.id, Document.original_filename)
        .join(OcrJob, OcrJob.document_id == Document.id)
        .where(
            Document.owner_id == settings.demo_owner_id,
            OcrJob.status.in_([OcrStatus.OFFERED, OcrStatus.RUNNING, OcrStatus.FAILED]),
        )
    )
    return [{"id": str(row[0]), "file": row[1]} for row in session.execute(query)]


def unfinished(session: Session, settings: Settings) -> list[UUID]:
    """Demo documents still waiting to be embedded."""
    query = (
        select(Document.id)
        .join(DocumentIndex, DocumentIndex.document_id == Document.id)
        .where(
            Document.owner_id == settings.demo_owner_id,
            DocumentIndex.status.in_([IndexStatus.PENDING, IndexStatus.INDEXING]),
        )
        .order_by(Document.uploaded_at)
    )
    return list(session.scalars(query))
