from collections.abc import Iterator
from uuid import UUID, uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.tables import Document, DocumentChunk
from app.main import create_app

PDF = "application/pdf"
TXT = "text/plain"


def upload(client: TestClient, name: str, content: bytes, mime: str, **kwargs: object):
    return client.post("/api/documents", files={"file": (name, content, mime)}, **kwargs)


def stored_files(settings: Settings) -> list[str]:
    return sorted(path.name for path in settings.upload_dir.iterdir())


def chunks_of(client: TestClient, document_id: str) -> list[DocumentChunk]:
    with client.app.state.session_factory() as session:
        query = select(DocumentChunk).where(DocumentChunk.document_id == UUID(document_id))
        return list(session.scalars(query.order_by(DocumentChunk.chunk_index)))


@pytest.mark.parametrize(
    ("name", "mime"),
    [
        ("notes.txt", TXT),
        ("guide.md", "text/markdown"),
        ("GUIDE.MD", "application/octet-stream"),
    ],
)
def test_text_uploads(client: TestClient, settings: Settings, name: str, mime: str) -> None:
    response = upload(client, name, "# Title\r\n\r\nHello, wörld.".encode("utf-8-sig"), mime)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "ready"
    assert body["original_filename"] == name
    assert body["page_count"] is None
    assert body["error_message"] is None
    assert stored_files(settings) == [f"{UUID(body['id']).hex}.{body['file_type']}"]
    [chunk] = chunks_of(client, body["id"])
    assert chunk.text == "# Title\n\nHello, wörld."
    assert chunk.page_start is None


def test_pdf_keeps_original_page_numbers(client: TestClient, make_pdf) -> None:
    content = make_pdf("Alpha page one.", "", "Gamma page three.")

    body = upload(client, "report.pdf", content, PDF).json()

    assert body["status"] == "ready"
    assert body["page_count"] == 3
    assert body["pages_without_text"] == 1
    [chunk] = chunks_of(client, body["id"])
    assert (chunk.page_start, chunk.page_end) == (1, 3)
    assert "Alpha" in chunk.text and "Gamma" in chunk.text


def test_long_pdf_chunks_reference_their_pages(client: TestClient, make_pdf) -> None:
    content = make_pdf("first " * 100, "second " * 100)

    body = upload(client, "long.pdf", content, PDF).json()
    chunks = chunks_of(client, body["id"])

    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.page_start <= chunk.page_end
        assert ("first" in chunk.text) == (chunk.page_start == 1)
        assert ("second" in chunk.text) == (chunk.page_end == 2)
    detail = client.get(f"/api/documents/{body['id']}").json()
    assert detail["chunk_count"] == len(chunks) > 2


@pytest.mark.parametrize(
    ("name", "content", "mime", "status", "code"),
    [
        ("tool.exe", b"MZ", "application/octet-stream", 415, "unsupported_type"),
        ("noextension", b"text", TXT, 415, "unsupported_type"),
        ("image.pdf", b"%PDF-1.7", "image/png", 415, "mime_mismatch"),
        ("fake.pdf", b"just text", PDF, 422, "invalid_content"),
        ("binary.txt", b"ab\x00cd", TXT, 422, "invalid_content"),
        ("latin1.txt", b"caf\xe9", TXT, 422, "invalid_content"),
        ("empty.txt", b"", TXT, 400, "empty_file"),
        ("empty.pdf", b"", PDF, 400, "empty_file"),
        ("...", b"x", TXT, 400, "invalid_filename"),
        ("big.txt", b"a" * (1024 * 1024 + 1), TXT, 413, "file_too_large"),
        ("huge.txt", b"a" * (3 * 1024 * 1024), TXT, 413, "file_too_large"),
    ],
    ids=lambda value: value if isinstance(value, str) and len(value) < 30 else "",
)
def test_rejected_uploads_leave_nothing_behind(
    client: TestClient,
    settings: Settings,
    name: str,
    content: bytes,
    mime: str,
    status: int,
    code: str,
) -> None:
    response = upload(client, name, content, mime)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]
    assert client.get("/api/documents").json()["total"] == 0
    assert stored_files(settings) == []


def test_oversized_body_without_content_length_is_rejected(
    client: TestClient, settings: Settings
) -> None:
    def body() -> Iterator[bytes]:  # a generator sends no Content-Length
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n'
        yield b"Content-Type: text/plain\r\n\r\n"
        for _ in range(40):
            yield b"a" * 64 * 1024
        yield b"\r\n--x--\r\n"

    response = client.post(
        "/api/documents",
        content=body(),
        headers={"Content-Type": "multipart/form-data; boundary=x"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
    assert stored_files(settings) == []


@pytest.mark.parametrize(
    ("pages", "save_options", "message"),
    [
        ([""], {}, "No extractable text"),
        (["secret"], {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": "pw"}, "password"),
    ],
    ids=["no-text", "encrypted"],
)
def test_unreadable_pdf_is_marked_failed(
    client: TestClient, make_pdf, pages: list[str], save_options: dict, message: str
) -> None:
    response = upload(client, "a.pdf", make_pdf(*pages, **save_options), PDF)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert message in body["error_message"]
    assert chunks_of(client, body["id"]) == []


@pytest.mark.parametrize(
    ("name", "content", "mime"),
    [("broken.pdf", b"%PDF-1.7\n\x01garbage", PDF), ("blank.txt", b" \n\t \n", TXT)],
    ids=["corrupted-pdf", "blank-text"],
)
def test_corrupted_or_blank_file_is_marked_failed(
    client: TestClient, name: str, content: bytes, mime: str
) -> None:
    body = upload(client, name, content, mime).json()

    assert body["status"] == "failed"
    assert body["error_message"]


def test_unexpected_processing_error_is_not_reported_as_success(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError("internal detail")

    monkeypatch.setattr("app.services.documents.chunk_pages", explode)

    body = upload(client, "a.txt", b"hello", TXT).json()

    assert body["status"] == "failed"
    assert "internal detail" not in body["error_message"]


def test_path_in_filename_is_ignored(client: TestClient, settings: Settings) -> None:
    body = upload(client, "..\\..\\windows/../evil.txt", b"hello", TXT).json()

    assert body["original_filename"] == "evil.txt"
    assert stored_files(settings) == [f"{UUID(body['id']).hex}.txt"]


def test_list_and_detail(client: TestClient) -> None:
    first = upload(client, "one.txt", b"one", TXT).json()
    second = upload(client, "two.txt", b"two", TXT).json()

    listing = client.get("/api/documents").json()
    page = client.get("/api/documents", params={"limit": 1, "offset": 1}).json()
    detail = client.get(f"/api/documents/{first['id']}").json()

    assert [item["id"] for item in listing["items"]] == [second["id"], first["id"]]
    assert listing["total"] == 2
    assert listing["max_upload_bytes"] == 1024 * 1024
    assert [item["id"] for item in page["items"]] == [first["id"]]
    assert detail["file_size"] == 3 and detail["chunk_count"] == 1
    assert detail["uploaded_at"].endswith("Z")
    assert "stored_filename" not in detail


@pytest.mark.parametrize(
    ("url", "status", "code"),
    [
        (f"/api/documents/{uuid4()}", 404, "document_not_found"),
        ("/api/documents/not-a-uuid", 422, "invalid_request"),
        ("/api/documents?limit=0", 422, "invalid_request"),
        ("/api/nothing", 404, "http_error"),
    ],
    ids=["missing", "bad-id", "bad-limit", "unknown-route"],
)
def test_error_responses_share_one_shape(
    client: TestClient, url: str, status: int, code: str
) -> None:
    response = client.get(url)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_delete_removes_file_metadata_and_chunks(client: TestClient, settings: Settings) -> None:
    keep = upload(client, "keep.txt", b"keep", TXT).json()
    drop = upload(client, "drop.txt", b"drop", TXT).json()

    assert client.delete(f"/api/documents/{drop['id']}").status_code == 204

    assert client.get(f"/api/documents/{drop['id']}").status_code == 404
    assert client.delete(f"/api/documents/{drop['id']}").status_code == 404
    assert chunks_of(client, drop["id"]) == []
    assert stored_files(settings) == [f"{UUID(keep['id']).hex}.txt"]


def test_delete_works_when_the_file_is_already_gone(
    client: TestClient, settings: Settings
) -> None:
    body = upload(client, "a.txt", b"a", TXT).json()
    next(settings.upload_dir.iterdir()).unlink()

    assert client.delete(f"/api/documents/{body['id']}").status_code == 204


def test_failed_delete_keeps_file_and_record(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = upload(client, "a.txt", b"a", TXT).json()
    before = stored_files(settings)

    def fail(self: Session) -> None:
        raise RuntimeError("database down")

    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", fail)
        quiet = TestClient(client.app, raise_server_exceptions=False)
        response = quiet.delete(f"/api/documents/{body['id']}")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert stored_files(settings) == before
    assert client.get(f"/api/documents/{body['id']}").status_code == 200


def test_foreign_origin_cannot_write(client: TestClient) -> None:
    hostile = {"Origin": "http://evil.example"}
    trusted = {"Origin": "http://localhost:3000"}

    rejected = upload(client, "a.txt", b"a", TXT, headers=hostile)
    allowed = upload(client, "a.txt", b"a", TXT, headers=trusted)

    assert rejected.status_code == 403
    assert client.delete(f"/api/documents/{uuid4()}", headers=hostile).status_code == 403
    assert allowed.status_code == 201
    assert client.get("/api/documents").json()["total"] == 1


def test_unknown_host_is_rejected(client: TestClient) -> None:
    assert client.get("/api/documents", headers={"Host": "evil.example"}).status_code == 400


def test_data_persists_and_interrupted_work_is_recovered(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        done = upload(client, "done.txt", b"done", TXT).json()
        stuck = upload(client, "stuck.txt", b"stuck", TXT).json()
        with client.app.state.session_factory() as session:
            session.get(Document, UUID(stuck["id"])).status = "processing"
            session.commit()
        assert client.delete(f"/api/documents/{stuck['id']}").status_code == 409

    (settings.upload_dir / f"{uuid4().hex}.part").write_bytes(b"half")
    stored = settings.upload_dir / f"{UUID(done['id']).hex}.txt"
    stored.rename(stored.with_name(stored.name + ".deleting"))  # record still exists

    with TestClient(create_app(settings)) as client:
        assert client.get(f"/api/documents/{done['id']}").json()["status"] == "ready"
        assert client.get(f"/api/documents/{stuck['id']}").json()["status"] == "failed"
    assert stored.exists()
    assert not list(settings.upload_dir.glob("*.part"))
