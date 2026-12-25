"""Optional OCR, with a fake engine: no language data needed."""

import logging
from uuid import UUID

import pytest

from app.rag import extraction
from app.rag.ocr import TesseractOcr, is_damaged, spaced_text
from tests.fakes import PRIVATE
from tests.test_documents_api import PDF, upload

# Shared fixtures: a manual-indexing app with a fake embedder.
from tests.test_indexing import client, drain, embedder, settings, vectors  # noqa: F401

CORRECT = "প্রত্যেক কর্মচারী বছরে বিশ দিন ছুটি পাবেন। অফিস রবিবার খোলা থাকে।"
# Vowel signs and hasanta cut off from their letters, as broken PDFs give them.
DAMAGED = "িদন ে সামবার ্ লাইে রর িনয়ম ে জেন রাখা দরকার"
MARKER = "garbled"  # stands for damaged text in the PDFs built here


class FakeOcr:
    def __init__(self) -> None:
        self.installed = True
        self.error: Exception | None = None
        self.read: list[int] = []
        self.on_page = lambda: None

    def available(self) -> bool:
        return self.installed

    def read_page(self, path, page_number):
        if self.error:
            raise self.error
        self.read.append(page_number)
        self.on_page()
        return f"repaired holiday rules on page {page_number}"


@pytest.fixture
def engine(client, monkeypatch) -> FakeOcr:
    monkeypatch.setattr(extraction, "is_damaged", lambda text: MARKER in text)
    fake = FakeOcr()
    client.app.state.ocr_engine = client.app.state.ocr.engine = fake
    return fake


@pytest.fixture
def document(client, engine, make_pdf) -> str:
    pdf = make_pdf("Parking is behind the office", f"{MARKER} holiday rules", "Lunch is at noon")
    body = upload(client, "mixed.pdf", pdf, PDF).json()
    drain(client)
    return body["id"]


def state(client, document_id) -> dict:
    return client.get(f"/api/documents/{document_id}").json()


def run_ocr(client, document_id):
    response = client.post(f"/api/documents/{document_id}/ocr")
    while client.app.state.ocr.run_once():
        pass
    drain(client)
    return response


def passages(client, query) -> list[dict]:
    return client.post("/api/search", json={"query": query, "top_k": 20}).json()["results"]


def stored_text(client, query="office") -> str:
    return " ".join(result["text"] for result in passages(client, query))


def test_damaged_text_is_told_apart_from_correct_text():
    assert is_damaged(DAMAGED)
    assert not is_damaged(CORRECT)
    assert not is_damaged("Plain English text, with numbers 12 and symbols.")
    assert not is_damaged("ি ে")  # too little to judge


def test_word_spaces_are_rebuilt_but_not_after_a_hasanta():
    def char(c, left, right):
        return {"c": c, "bbox": (left, 0, right, 10)}

    # "কর" then a word gap, then "ক্ষ", whose zero-width hasanta leaves a false gap.
    chars = [char("ক", 0, 4), char("র", 4, 8), char("ক", 12, 16), char("্", 16, 16), char("ষ", 20, 24)]
    page = {"blocks": [{"lines": [{"spans": [{"size": 10, "chars": chars}]}]}]}

    assert spaced_text(page) == "কর ক্ষ"


def test_upload_only_offers_ocr(client, engine, document):
    body = state(client, document)
    assert body["ocr"] == {"status": "offered", "damaged_pages": 1, "done_pages": 0, "error_message": None}
    assert body["index"]["status"] == "completed"  # searchable as before
    assert client.app.state.ocr.run_once() is False  # not asked for yet
    assert engine.read == []


def test_healthy_pdfs_are_left_alone(client, engine, make_pdf):
    body = upload(client, "fine.pdf", make_pdf("Refunds take thirty days"), PDF).json()
    assert body["ocr"] is None
    assert client.post(f"/api/documents/{body['id']}/ocr").status_code == 409


def test_ocr_replaces_only_damaged_pages_and_keeps_page_numbers(client, engine, document):
    assert MARKER in stored_text(client)  # the keyword index now holds the old text

    assert run_ocr(client, document).status_code == 202

    assert engine.read == [2]
    body = state(client, document)
    assert body["ocr"]["status"] == "completed"
    assert body["index"]["status"] == "completed"
    assert body["page_count"] == 3
    text = stored_text(client)
    assert "repaired holiday rules on page 2" in text
    assert "Parking is behind" in text and "Lunch is at noon" in text
    assert MARKER not in text
    assert all(1 <= r["page_start"] <= r["page_end"] <= 3 for r in passages(client, "repaired"))
    assert all(r["keyword_score"] is None for r in passages(client, MARKER))  # not stale
    assert vectors(client, UUID(document)) == body["chunk_count"]
    assert client.post(f"/api/documents/{document}/ocr").status_code == 409


def test_missing_language_data_is_reported(client, engine, document, tmp_path):
    engine.installed = False
    response = client.post(f"/api/documents/{document}/ocr")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ocr_not_installed"
    assert state(client, document)["ocr"]["status"] == "offered"
    assert not TesseractOcr(tmp_path, lock=None).available()


def test_failure_keeps_the_old_text_and_can_be_retried(client, engine, document, caplog):
    engine.error = RuntimeError(PRIVATE)
    with caplog.at_level(logging.INFO):
        run_ocr(client, document)

    assert state(client, document)["ocr"]["status"] == "failed"
    assert PRIVATE not in caplog.text
    assert MARKER in stored_text(client)

    engine.error = None
    run_ocr(client, document)
    assert state(client, document)["ocr"]["status"] == "completed"


def test_deleting_during_ocr_leaves_nothing_behind(client, engine, document):
    engine.on_page = lambda: client.delete(f"/api/documents/{document}")

    run_ocr(client, document)

    assert client.get(f"/api/documents/{document}").status_code == 404
    assert passages(client, "office") == []


def test_interrupted_ocr_starts_again(client, engine, document):
    runner = client.app.state.ocr
    client.post(f"/api/documents/{document}/ocr")
    runner.should_stop = lambda: True  # the backend is shutting down
    runner.run_once()
    assert state(client, document)["ocr"]["status"] == "running"

    runner.should_stop = lambda: False
    runner.reconcile()
    while runner.run_once():
        pass
    assert state(client, document)["ocr"]["status"] == "completed"


# --- OCR done in the browser (tesseract.js), for hosts that cannot run Tesseract ---


def ocr_urls(document_id: str) -> tuple[str, str, str]:
    base = f"/api/documents/{document_id}/ocr"
    return f"{base}/pages", f"{base}/start", f"{base}/pages/2"


def test_the_browser_reads_the_damaged_pages_and_the_server_rebuilds_the_document(client, document):
    pages, start, page_two = ocr_urls(document)
    assert state(client, document)["ocr"]["status"] == "offered"
    assert client.get(pages).json() == {"pages": [2], "done": []}

    assert client.put(page_two, json={"text": "browser read: holiday rules"}).status_code == 409  # not started
    assert client.post(start).json()["ocr"]["status"] == "running"
    assert client.put(f"{pages}/1", json={"text": "x"}).status_code == 400  # page 1 was fine
    assert client.put(f"{pages}/9", json={"text": "x"}).status_code == 400

    done = client.put(page_two, json={"text": "browser read: holiday rules"}).json()
    assert done["ocr"]["status"] == "completed" and done["ocr"]["done_pages"] == 1
    drain(client)
    texts = " ".join(r["text"] for r in client.post("/api/search", json={"query": "holiday rules"}).json()["results"])
    assert "browser read: holiday rules" in texts and MARKER not in texts  # the OCR text replaced the damaged text
    assert "Parking is behind the office" in texts or client.post("/api/search", json={"query": "Parking"}).json()["results"]
    assert client.put(page_two, json={"text": "again"}).status_code == 409  # finished: nothing more is taken


def test_a_closed_tab_can_carry_on_where_it_stopped(client, make_pdf, monkeypatch):
    monkeypatch.setattr(extraction, "is_damaged", lambda text: MARKER in text)
    pdf = make_pdf(f"{MARKER} one", "Fine page", f"{MARKER} three")
    document_id = upload(client, "two-damaged.pdf", pdf, PDF).json()["id"]
    pages, start, _ = ocr_urls(document_id)
    assert client.get(pages).json()["pages"] == [1, 3]
    client.post(start)
    assert client.put(f"{pages}/1", json={"text": "page one repaired"}).json()["ocr"]["done_pages"] == 1
    # The tab closes. Later: ask what is left, start again, send the rest.
    assert client.get(pages).json() == {"pages": [1, 3], "done": [1]}
    assert client.post(start).json()["ocr"]["done_pages"] == 1
    assert client.put(f"{pages}/3", json={"text": "page three repaired"}).json()["ocr"]["status"] == "completed"


def test_browser_ocr_text_is_cleaned_and_only_the_owner_may_send_it(client, document):
    from fastapi.testclient import TestClient

    from tests.auth_helpers import bearer

    pages, start, page_two = ocr_urls(document)
    stranger = TestClient(client.app)
    for call in (lambda: stranger.get(pages, headers=bearer("user-b")), lambda: stranger.post(start, headers=bearer("user-b")),
                 lambda: stranger.put(page_two, json={"text": "x"}, headers=bearer("user-b"))):
        assert call().status_code == 404
    client.post(start)
    assert client.put(page_two, json={"text": "x" * 200_001}).status_code == 422  # too long to accept
    assert client.put(page_two, json={"text": "a\x00b"}).json()["ocr"]["status"] == "completed"


def test_a_page_the_browser_could_not_read_marks_the_job_failed_and_it_can_be_retried(client, document):
    pages, start, page_two = ocr_urls(document)
    client.post(start)
    failed = client.post(f"/api/documents/{document}/ocr/failed").json()
    assert failed["ocr"]["status"] == "failed" and "browser" in failed["ocr"]["error_message"]
    assert client.post(start).json()["ocr"]["status"] == "running"  # try again
