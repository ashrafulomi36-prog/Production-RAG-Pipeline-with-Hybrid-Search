from uuid import uuid4

from app.services.indexing import MAX_ATTEMPTS
from tests.test_documents_api import PDF, TXT, upload

# Shared fixtures: a manual-indexing app with a fake embedder.
from tests.auth_helpers import bearer
from tests.test_indexing import add, client, drain, embedder, make_due, settings  # noqa: F401

REFUND = b"Refunds are accepted within thirty days."
SHIPPING = b"Parcels ship by courier every Monday."
BANGLA = "পণ্য ফেরত দিলে অর্থ ফেরত দেওয়া হয়।"


def find(client, query, **extra):
    return client.post("/api/search", json={"query": query, **extra})


def test_search_returns_ranked_passages_with_references(client, embedder):
    refund = add(client, "refund.txt", REFUND)
    add(client, "shipping.txt", SHIPPING)
    drain(client)

    body = find(client, "refunds accepted days", top_k=2).json()

    assert [r["rank"] for r in body["results"]] == [1, 2]
    first = body["results"][0]
    assert first["document_id"] == str(refund)
    assert first["filename"] == "refund.txt"
    assert first["chunk_index"] == 0
    assert first["page_start"] is None
    assert first["text"] == REFUND.decode()
    assert first["score"] > body["results"][1]["score"]
    assert body["model"] == "fake-1"
    assert body["unindexed_documents"] == 0


def test_pdf_results_have_pages(client, make_pdf):
    upload(client, "doc.pdf", make_pdf("Cover page", "Warranty lasts one year"), PDF)
    drain(client)
    result = find(client, "warranty year", top_k=1).json()["results"][0]
    assert result["page_start"] <= 2 <= result["page_end"]


def test_stored_text_stays_as_extracted_and_prefix_is_not_stored(client, embedder):
    decomposed = BANGLA.replace("\u09df", "\u09af\u09bc") + " \u09ac\u09c7\u09be"  # not NFC
    add(client, "bn.txt", decomposed.encode())
    drain(client)
    result = find(client, decomposed).json()["results"][0]
    assert result["text"] == decomposed
    assert embedder.queries[-1] != decomposed  # the query was normalised


def test_top_k_and_document_filter(client):
    ids = [add(client, f"{i}.txt", f"refund rule number {i}".encode()) for i in range(7)]
    drain(client)
    assert len(find(client, "refund").json()["results"]) == 5
    assert len(find(client, "refund", top_k=20).json()["results"]) == 7
    only = find(client, "refund", document_ids=[str(ids[3])]).json()["results"]
    assert [r["document_id"] for r in only] == [str(ids[3])]


def test_deleted_documents_never_appear(client):
    document_id = add(client, "a.txt", REFUND)
    drain(client)
    client.delete(f"/api/documents/{document_id}")  # vectors not yet cleaned up
    assert find(client, "refunds").json()["results"] == []


def test_empty_index_and_waiting_documents(client):
    assert find(client, "anything").json()["results"] == []
    add(client, "a.txt", REFUND)
    assert find(client, "refunds").json()["unindexed_documents"] == 1


def test_invalid_queries_are_rejected_without_echo(client):
    for body in ({"query": "   "}, {"query": "x" * 1001}, {"query": "a", "top_k": 21}, {}):
        response = client.post("/api/search", json=body)
        assert response.status_code == 422
        assert "xxxx" not in response.text


def test_search_without_model_or_store(client, embedder, monkeypatch):
    add(client, "a.txt", REFUND)  # with no documents there is nothing to search
    embedder.installed = False
    response = find(client, "refunds")
    assert (response.status_code, response.json()["error"]["code"]) == (503, "model_unavailable")

    embedder.installed = True
    def cannot_open():
        raise OSError("locked by another process")

    monkeypatch.setattr(client.app.state.vector_store, "_open", cannot_open)
    response = find(client, "refunds")
    assert response.json()["error"]["code"] == "vector_store_unavailable"


def test_query_and_text_are_not_logged(client, caplog):
    add(client, "a.txt", REFUND)
    drain(client)
    find(client, "zebracrossing question")
    logged = str([record.__dict__ for record in caplog.records])
    assert "zebracrossing" not in logged and "thirty days" not in logged


def test_documents_report_indexing_progress_and_allow_retry(client, embedder):
    response = upload(client, "a.txt", REFUND, TXT)
    assert response.json()["index"]["status"] == "pending"
    document_id = response.json()["id"]
    embedder.failures = 99
    for _ in range(MAX_ATTEMPTS):
        make_due(client)
        client.app.state.indexer.run_once()
    failed = client.get(f"/api/documents/{document_id}").json()["index"]
    assert failed["status"] == "failed" and failed["error_message"]

    embedder.failures = 0
    assert client.post(f"/api/documents/{document_id}/index").status_code == 202
    drain(client)
    state = client.get(f"/api/documents/{document_id}").json()["index"]
    assert state["status"] == "completed"
    assert state["indexed_chunks"] == state["total_chunks"] == 1
    assert client.get("/api/documents").json()["items"][0]["index"] == state


def test_reindex_unknown_or_failed_extraction(client, make_pdf):
    assert client.post(f"/api/documents/{uuid4()}/index").status_code == 404
    blank = upload(client, "blank.pdf", make_pdf(""), PDF).json()
    assert blank["status"] == "failed" and blank["index"] is None
    assert client.post(f"/api/documents/{blank['id']}/index").json()["error"]["code"] == "not_ready"


def test_status_and_rebuild(client):
    add(client, "a.txt", REFUND)
    drain(client)
    status = client.get("/api/index/status").json()
    assert status["completed"] == 1 and status["model_available"] and status["store"] == "embedded"

    assert client.post("/api/index/rebuild").status_code == 403  # admins only
    response = client.post("/api/index/rebuild", headers=bearer("admin"))
    assert (response.status_code, response.json()) == (202, {"queued": 1})
    assert client.get("/api/index/status").json()["pending"] == 1
    drain(client)
    assert client.get("/api/index/status").json()["completed"] == 1
