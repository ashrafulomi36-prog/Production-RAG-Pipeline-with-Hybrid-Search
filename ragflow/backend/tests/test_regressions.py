"""Regression tests for problems found in the Phase 2 review."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.rag.chunking import Chunk
from app.repositories.documents import DocumentRepository
from app.services.documents import DocumentService
from app.services.storage import FileStorage
from tests.test_documents_api import PDF, TXT, stored_files, upload


def test_simultaneous_deletes_succeed_once(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    document_id = upload(client, "a.txt", b"hello", TXT).json()["id"]
    real_get = DocumentRepository.get

    def slow_get(self: DocumentRepository, ident):  # makes the requests overlap
        found = real_get(self, ident)
        time.sleep(0.05)
        return found

    monkeypatch.setattr(DocumentRepository, "get", slow_get)

    with ThreadPoolExecutor(4) as pool:
        responses = list(
            pool.map(lambda _: client.delete(f"/api/documents/{document_id}"), range(4))
        )

    assert sorted(r.status_code for r in responses) == [204, 404, 404, 404]
    assert stored_files(settings) == []


def test_file_vanishing_before_rename_is_not_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage = FileStorage(tmp_path / "uploads")
    # Simulate the file disappearing after any existence check has passed.
    monkeypatch.setattr(Path, "exists", lambda self: True)

    assert storage.begin_delete("gone.txt") is None


def test_database_errors_do_not_log_document_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "PRIVATE-DOCUMENT-TEXT"
    duplicate = Chunk(0, secret, None, None, 0, len(secret))
    # Two chunks with the same index violate a unique constraint.
    monkeypatch.setattr(
        "app.services.documents.chunk_pages", lambda *args, **kwargs: [duplicate, duplicate]
    )

    with caplog.at_level(logging.INFO):
        body = upload(client, "a.txt", b"hello", TXT).json()

    assert body["status"] == "failed"
    assert "IntegrityError" in caplog.text  # the failure is still diagnosable
    assert secret not in caplog.text


def test_unexpected_error_is_readable_by_the_frontend(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*args: object) -> None:
        raise RuntimeError("internal detail")

    monkeypatch.setattr(DocumentService, "list_page", explode)

    response = client.get("/api/documents", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.headers["x-request-id"]
    assert response.json()["error"]["code"] == "internal_error"
    assert "internal detail" not in response.text


@pytest.mark.parametrize("extension", ["txt", "md"])
def test_text_file_at_the_upload_limit_is_processed(settings: Settings, extension: str) -> None:
    ten_mb = settings.model_copy(update={"max_upload_mb": 10, "chunk_size": 1000})
    content = (b"word " * ten_mb.max_upload_bytes)[: ten_mb.max_upload_bytes]

    with TestClient(create_app(ten_mb)) as client:
        body = upload(client, f"big.{extension}", content, TXT).json()

    assert (body["status"], body["error_message"]) == ("ready", None)


def test_pdf_text_is_still_limited(settings: Settings, make_pdf) -> None:
    limited = settings.model_copy(update={"max_extracted_chars": 1000})

    with TestClient(create_app(limited)) as client:
        body = upload(client, "a.pdf", make_pdf("word " * 200, "word " * 200), PDF).json()

    assert body["status"] == "failed"
    assert "too much text" in body["error_message"]
