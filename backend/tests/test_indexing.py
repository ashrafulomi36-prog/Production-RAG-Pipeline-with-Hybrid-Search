from collections.abc import Iterator
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.db.tables import DocumentIndex, VectorCleanup
from app.main import create_app
from app.rag.vector_store import QdrantVectorStore, VectorStoreUnavailable
from app.repositories.index import now
from app.services.indexing import MAX_ATTEMPTS
from tests.fakes import DIMENSIONS, FakeEmbedder
from tests.test_documents_api import TXT, upload

LONG = "\n\n".join(f"Paragraph {i} " + "about refunds and delivery. " * 6 for i in range(9)).encode()


@pytest.fixture
def settings(settings: Settings) -> Settings:
    settings.indexing_worker = False  # tests drive the indexer themselves
    return settings


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


def make_store(settings: Settings, fingerprint: str = "fake-1") -> QdrantVectorStore:
    return QdrantVectorStore(fingerprint, DIMENSIONS, path=str(settings.qdrant_path))


@pytest.fixture
def client(settings, embedder) -> Iterator[TestClient]:
    with TestClient(create_app(settings, embedder, make_store(settings))) as test_client:
        yield test_client


def add(client, name="a.txt", content=LONG) -> UUID:
    response = upload(client, name, content, TXT)
    assert response.status_code == 201
    return UUID(response.json()["id"])


def drain(client) -> None:
    while client.app.state.indexer.run_once():
        pass


def state(client, document_id) -> DocumentIndex | None:
    with client.app.state.session_factory() as session:
        return session.get(DocumentIndex, document_id)


def vectors(client, document_id) -> int:
    return client.app.state.vector_store.count(document_id)


def make_due(client) -> None:
    """Skip the retry delay."""
    with client.app.state.session_factory() as session:
        for row in session.scalars(select(DocumentIndex)):
            row.available_at = now()
        session.commit()


def test_upload_queues_and_worker_indexes(client, embedder):
    document_id = add(client)
    assert state(client, document_id).status == "pending"
    drain(client)
    row = state(client, document_id)
    assert row.status == "completed"
    assert row.total_chunks > 4  # more than one batch
    assert row.indexed_chunks == row.total_chunks == vectors(client, document_id)
    assert len(embedder.passages) == row.total_chunks


def test_indexing_twice_does_not_duplicate(client):
    document_id = add(client)
    drain(client)
    with client.app.state.session_factory() as session:
        session.get(DocumentIndex, document_id).status = "pending"
        session.commit()
    drain(client)
    assert vectors(client, document_id) == state(client, document_id).total_chunks


def test_failures_are_retried_then_succeed(client, embedder):
    document_id = add(client)
    embedder.failures = 2
    for _ in range(3):
        make_due(client)
        client.app.state.indexer.run_once()
    assert state(client, document_id).status == "completed"


def test_document_fails_after_all_retries_without_logging_text(client, embedder, caplog):
    document_id = add(client)
    embedder.failures = 99
    for _ in range(MAX_ATTEMPTS + 2):
        make_due(client)
        client.app.state.indexer.run_once()
    row = state(client, document_id)
    assert (row.status, row.attempts) == ("failed", MAX_ATTEMPTS)
    assert "secret" not in row.error_message + caplog.text
    assert "secret" not in str([record.__dict__ for record in caplog.records])


def test_missing_model_leaves_uploads_waiting(client, embedder):
    embedder.installed = False
    document_id = add(client)
    drain(client)
    row = state(client, document_id)
    assert (row.status, row.attempts) == ("pending", 0)


def test_unavailable_store_does_not_use_up_retries(client, monkeypatch):
    def broken(records):
        raise VectorStoreUnavailable("The vector store is not available.")

    monkeypatch.setattr(client.app.state.vector_store, "upsert", broken)
    document_id = add(client)
    client.app.state.indexer.run_once()
    row = state(client, document_id)
    assert (row.status, row.attempts) == ("pending", 0)
    assert client.app.state.indexer.problem


def test_problem_is_cleared_once_indexing_resumes(client, embedder, monkeypatch):
    def broken(records):
        raise VectorStoreUnavailable("The vector store is not available.")

    indexer = client.app.state.indexer
    add(client)
    with monkeypatch.context() as patch:
        patch.setattr(client.app.state.vector_store, "upsert", broken)
        indexer.run_once()
    assert indexer.problem

    seen = []
    embedder.on_batch = lambda: seen.append(indexer.problem)
    make_due(client)
    drain(client)
    assert seen and not any(seen)  # no stale warning while work is under way


def test_delete_removes_vectors(client):
    keep, gone = add(client, "keep.txt"), add(client, "gone.txt")
    drain(client)
    assert client.delete(f"/api/documents/{gone}").status_code == 204
    drain(client)
    assert vectors(client, gone) == 0
    assert vectors(client, keep) > 0
    assert state(client, gone) is None
    with client.app.state.session_factory() as session:
        assert session.scalars(select(VectorCleanup)).all() == []


def test_delete_while_indexing_leaves_no_vectors(client, embedder):
    document_id = add(client)
    embedder.on_batch = lambda: client.delete(f"/api/documents/{document_id}")
    drain(client)
    assert vectors(client, document_id) == 0
    assert state(client, document_id) is None


def test_restart_finishes_interrupted_work_and_backfills(settings, embedder):
    with TestClient(create_app(settings, embedder, make_store(settings))) as client:
        interrupted, old = add(client, "one.txt"), add(client, "two.txt")
        with client.app.state.session_factory() as session:
            session.get(DocumentIndex, interrupted).status = "indexing"
            session.delete(session.get(DocumentIndex, old))  # uploaded before Phase 3
            session.commit()

    with TestClient(create_app(settings, embedder, make_store(settings))) as client:
        client.app.state.indexer.reconcile()
        drain(client)
        for document_id in (interrupted, old):
            assert state(client, document_id).status == "completed"


def test_restart_rebuilds_missing_vectors(client):
    document_id = add(client)
    drain(client)
    client.app.state.vector_store.delete_document(document_id)
    client.app.state.indexer.reconcile()
    drain(client)
    assert vectors(client, document_id) == state(client, document_id).total_chunks


def test_changing_model_reindexes_into_a_new_collection(settings, embedder):
    with TestClient(create_app(settings, embedder, make_store(settings))) as client:
        document_id = add(client)
        drain(client)

    newer = FakeEmbedder("fake-2")
    with TestClient(create_app(settings, newer, make_store(settings, "fake-2"))) as client:
        client.app.state.indexer.reconcile()
        drain(client)
        assert state(client, document_id).model == "fake-2"
        assert vectors(client, document_id) == len(newer.passages)


def test_indexing_can_be_done_in_short_resumable_steps(client, embedder):
    document_id = add(client)
    indexer = client.app.state.indexer
    total = None
    seen: list[int] = []
    for _ in range(40):
        indexer.step(document_id, 0)  # no time budget: one batch per call, then stop
        row = state(client, document_id)
        total = row.total_chunks
        seen.append(row.indexed_chunks)
        if row.status == "completed":
            break
    assert row.status == "completed" and row.indexed_chunks == total
    assert seen[0] == min(client.app.state.indexer.batch_size, total) and len(seen) > 1  # it really paused
    assert seen == sorted(seen)  # and carried on from where it stopped
    assert vectors(client, document_id) >= total
    assert len(embedder.passages) >= total and len(set(embedder.passages)) == len(set(embedder.passages))
    indexer.step(document_id, 0)  # a finished document is left alone
    assert state(client, document_id).status == "completed"


def test_the_step_route_reports_progress_and_respects_ownership(client):
    document_id = add(client)
    client.app.state.settings = client.app.state.settings.model_copy(update={"index_step_seconds": 0})
    info = client.post(f"/api/documents/{document_id}/index/step").json()
    assert info["index"]["status"] in ("indexing", "completed")
    from tests.auth_helpers import bearer

    other = TestClient(client.app)
    assert other.post(f"/api/documents/{document_id}/index/step", headers=bearer("user-b")).status_code == 404
