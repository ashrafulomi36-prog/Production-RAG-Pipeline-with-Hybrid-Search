"""The public demo workspace and file preview: read-only, isolated, limited."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.auth import TokenVerifier
from app.db.tables import Document
from tests.auth_helpers import token

# Shared fixtures: a manual-indexing app with a fake embedder and a fake model.
from tests.test_chat import ask, llm  # noqa: F401
from tests.test_documents_api import PDF, TXT, upload
from tests.test_indexing import add, client, drain, embedder, settings  # noqa: F401

POLICY = b"Refunds are accepted within thirty days of purchase."
SECRET_NOTES = b"The private launch code is zanzibar."


def visitor(client: TestClient) -> TestClient:
    other = TestClient(client.app)
    other.headers.pop("authorization")
    return other


@pytest.fixture
def demo(client, llm):  # noqa: F811
    """One sample document owned by the demo workspace, and one private document of user-a."""
    from app.services.documents import DocumentService

    state = client.app.state
    with state.session_factory() as session:
        service = DocumentService(
            session, state.storage, state.settings, owner_id=state.settings.demo_owner_id
        )
        import io

        sample = service.upload("sample.txt", "text/plain", io.BytesIO(POLICY))
        sample_id = str(sample.id)
    private = add(client, "private.txt", SECRET_NOTES)
    drain(client)
    return {"sample": sample_id, "private": str(private), "visitor": visitor(client)}


def test_visitors_can_browse_search_and_ask_without_signing_in(client, demo):
    guest = demo["visitor"]
    listing = guest.get("/api/demo/documents").json()
    assert [d["original_filename"] for d in listing["items"]] == ["sample.txt"]
    assert guest.post("/api/demo/search", json={"query": "refunds"}).json()["results"]
    answer = guest.post("/api/demo/chat", json={"question": "How long are refunds accepted?"}).json()
    assert answer["answered"] is True
    assert {c["filename"] for c in answer["citations"]} == {"sample.txt"}
    assert guest.get(f"/api/demo/documents/{demo['sample']}/file").content == POLICY


def test_demo_never_reaches_private_documents(client, demo):
    guest = demo["visitor"]
    private_id = demo["private"]
    assert guest.get(f"/api/demo/documents/{private_id}/file").status_code == 404
    for body in ({"query": "zanzibar"}, {"query": "zanzibar", "document_ids": [private_id]}):
        results = guest.post("/api/demo/search", json=body).json()["results"]
        assert all(r["document_id"] != private_id for r in results)
        assert all("zanzibar" not in r["text"] for r in results)
    reply = guest.post(
        "/api/demo/chat", json={"question": "launch code?", "document_ids": [private_id]}
    ).json()
    assert reply["answered"] is False and reply["citations"] == []
    sent = str(client.app.state.generator.prompts)
    assert "zanzibar" not in sent


def test_signed_in_users_do_not_see_the_demo_as_their_own(client, demo):
    mine = client.get("/api/documents").json()
    assert [d["original_filename"] for d in mine["items"]] == ["private.txt"]
    assert client.get(f"/api/documents/{demo['sample']}").status_code == 404
    assert client.delete(f"/api/documents/{demo['sample']}").status_code == 404
    assert client.get(f"/api/documents/{demo['sample']}/file").status_code == 404


def test_demo_is_read_only(client, demo):
    guest = demo["visitor"]
    assert guest.post("/api/demo/documents", files={"file": ("a.txt", POLICY, TXT)}).status_code in (404, 405)
    assert guest.delete(f"/api/demo/documents/{demo['sample']}").status_code in (404, 405)
    assert guest.post("/api/documents", files={"file": ("a.txt", POLICY, TXT)}).status_code == 401
    assert guest.delete(f"/api/documents/{demo['sample']}").status_code == 401


def test_no_token_can_claim_the_demo_owner(client):
    reserved = client.app.state.settings.demo_owner_id
    with pytest.raises(Exception) as error:
        TokenVerifier(client.app.state.settings).verify(token(reserved))
    assert error.value.status_code == 401
    response = visitor(client).get("/api/documents", headers={"Authorization": f"Bearer {token(reserved)}"})
    assert response.status_code == 401


def test_demo_limits_per_address_and_for_everyone(client, demo):
    settings = client.app.state.settings
    client.app.state.settings = settings.model_copy(
        update={"demo_chat_daily_per_ip": 2, "demo_chat_daily_budget": 3, "demo_search_daily_per_ip": 1}
    )
    guest = demo["visitor"]
    calls = len(client.app.state.generator.prompts)
    statuses = [guest.post("/api/demo/chat", json={"question": "refunds?"}).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]
    assert guest.post("/api/demo/search", json={"query": "x"}).status_code == 200
    assert guest.post("/api/demo/search", json={"query": "x"}).status_code == 429
    assert len(client.app.state.generator.prompts) == calls + 2

    # Another address is limited separately, but the shared budget still applies.
    client.app.state.usage.consume("ip:other", "demochat", 5)
    other = guest.post("/api/demo/chat", json={"question": "refunds?"}).status_code
    assert other == 429  # same address as before in the test client


def test_demo_can_be_switched_off(client):
    client.app.state.settings = client.app.state.settings.model_copy(update={"demo_enabled": False})
    assert visitor(client).get("/api/demo/documents").status_code == 404


def test_demo_requests_are_rate_limited(client, demo):
    from app.core.ratelimit import RateLimiter

    client.app.state.demo_rate_limiter = RateLimiter(2)
    guest = demo["visitor"]
    assert [guest.get("/api/demo/documents").status_code for _ in range(3)] == [200, 200, 429]


def test_suggested_questions_come_from_the_manifest(client, tmp_path):
    (tmp_path / "manifest.json").write_text('{"documents": [{"file": "a.txt", "questions": []}]}')
    client.app.state.settings = client.app.state.settings.model_copy(update={"demo_dir": tmp_path})
    assert visitor(client).get("/api/demo/questions").json()["documents"][0]["file"] == "a.txt"
    client.app.state.settings = client.app.state.settings.model_copy(update={"demo_dir": tmp_path / "none"})
    assert visitor(client).get("/api/demo/questions").json() == {"documents": []}


# --- original-file preview ---------------------------------------------------------


def test_owner_can_fetch_the_original_and_others_cannot(client, make_pdf):
    pdf = make_pdf("Page one", "Page two")
    created = upload(client, "paper.pdf", pdf, PDF).json()
    response = client.get(f"/api/documents/{created['id']}/file")
    assert response.status_code == 200
    assert response.content == pdf
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "private, no-store"

    other = TestClient(client.app)
    other.headers["authorization"] = f"Bearer {token('user-b')}"
    assert other.get(f"/api/documents/{created['id']}/file").status_code == 404
    assert visitor(client).get(f"/api/documents/{created['id']}/file").status_code == 401
    assert client.get(f"/api/documents/{uuid4()}/file").status_code == 404


def test_markdown_is_served_as_plain_text_never_html(client):
    created = upload(client, "notes.md", b"<script>alert(1)</script>", "text/markdown").json()
    response = client.get(f"/api/documents/{created['id']}/file")
    assert response.headers["content-type"].startswith("text/plain")


def test_missing_file_is_a_clean_404(client):
    created = upload(client, "a.txt", POLICY, TXT).json()
    with client.app.state.session_factory() as session:
        stored = session.get(Document, __import__("uuid").UUID(created["id"])).stored_filename
    client.app.state.storage.path_for(stored).unlink()
    response = client.get(f"/api/documents/{created['id']}/file")
    assert (response.status_code, response.json()["error"]["code"]) == (404, "file_missing")
