"""Chunks too long for the model are split, indexed and searched as windows."""

import unicodedata
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.rag.text import embedding_text
from app.rag.windows import TextTooLong, split_windows
from tests.fakes import FakeEmbedder

# Shared fixtures: a manual-indexing app with a fake embedder.
from tests.test_indexing import add, client, drain, embedder, make_due, make_store, state  # noqa: F401

# 900 characters with small chunks of 1000, far above the fake model's 40 tokens.
ENGLISH = " ".join(f"word{i} rule applies." for i in range(60))
BANGLA = " ".join(f"ধারা {i} অনুযায়ী ছুটি মঞ্জুর হবে।" for i in range(60))
NO_SPACES = "".join(f"অ{i},x{i};" for i in range(200))  # nowhere to break cleanly


@pytest.fixture
def settings(settings: Settings) -> Settings:
    settings.indexing_worker = False
    settings.chunk_size, settings.chunk_overlap = 1000, 100
    return settings


@pytest.fixture
def embedder() -> FakeEmbedder:
    fake = FakeEmbedder()
    fake.token_limit = 40
    return fake


def covered(text: str, windows: list[str]) -> bool:
    """Whether every visible character of ``text`` lies inside some window."""
    seen = bytearray(len(text))
    start = 0
    for window in windows:
        start = text.index(window, start)
        seen[start : start + len(window)] = b"\x01" * len(window)
    return all(seen[i] or char.isspace() for i, char in enumerate(text))


@pytest.mark.parametrize("text", [ENGLISH, BANGLA, NO_SPACES, f"{ENGLISH}\n\n{BANGLA}"])
def test_windows_fit_and_cover_all_text(embedder, text):
    text = embedding_text(text, from_pdf=False)
    windows = split_windows(text, embedder.fits)
    assert len(windows) > 1
    assert all(embedder.fits(window) for window in windows)
    assert covered(text, windows)


def test_neighbouring_windows_overlap(embedder):
    windows = split_windows(ENGLISH, embedder.fits)
    for first, second in zip(windows, windows[1:]):
        assert second.split()[0] in first.split()


def test_short_text_is_left_alone(embedder):
    assert split_windows("A short passage.", embedder.fits) == ["A short passage."]


def splits_a_character(text: str, position: int) -> bool:
    """A vowel sign, mark or joiner, or the second half of a conjunct."""
    char, before = text[position], text[position - 1]
    return unicodedata.category(char)[0] == "M" or char in "\u200c\u200d" or before in "\u09cd\u200d"


@pytest.mark.parametrize("limit", range(24, 48))  # every alignment of the repeating unit
def test_windows_never_split_a_bangla_character(limit):
    # No spaces. Vowel signs, conjuncts and a joiner. A different number every few
    # characters, so each window can only be found in one place.
    text = "".join(f"{2 * i:03d};কিক্ষো{2 * i + 1:03d};র\u200d্যা" for i in range(60))
    windows = split_windows(text, lambda window: len(window) <= limit)

    assert covered(text, windows)
    start = 0
    for window in windows:
        start = text.index(window, start)
        for edge in (start, start + len(window)):
            if 0 < edge < len(text):
                assert not splits_a_character(text, edge), (window, edge)


def test_a_long_run_of_marks_does_not_become_tiny_windows():
    # Garbled PDF text can do this; there is no character boundary to move to.
    windows = split_windows("ি" * 500, lambda window: len(window) <= 40)
    assert len(windows) < 20
    assert all(len(window) <= 40 for window in windows)


def test_text_that_can_never_fit_is_an_error():
    with pytest.raises(TextTooLong):
        split_windows("abc", lambda _: False)


@pytest.mark.parametrize(
    ("body", "query"),
    [(f"{ENGLISH} zanzibar clause", "zanzibar clause"), (f"{BANGLA} জাঞ্জিবার ধারা", "জাঞ্জিবার ধারা")],
    ids=["english", "bangla"],
)
def test_end_of_a_long_chunk_is_searchable(client, embedder, body, query):
    document_id = add(client, "long.txt", body.encode())
    add(client, "other.txt", b"Unrelated parcel delivery note.")
    drain(client)

    row = state(client, document_id)
    store = client.app.state.vector_store
    assert row.status == "completed"
    assert row.indexed_chunks == row.total_chunks == store.complete_chunks(document_id)
    assert store.count(document_id) > row.total_chunks  # several windows per chunk
    assert all(embedder.fits(passage) for passage in embedder.passages)

    results = client.post("/api/search", json={"query": query, "top_k": 20}).json()["results"]
    places = [(r["document_id"], r["chunk_index"]) for r in results]
    assert len(places) == len(set(places))  # one result per chunk
    assert results[0]["document_id"] == str(document_id)
    assert query in results[0]["text"]  # the whole original chunk is returned
    assert len(results) == row.total_chunks + 1


def test_top_k_counts_chunks_not_windows(client):
    for number in range(4):
        add(client, f"{number}.txt", f"{ENGLISH} file{number}".encode())
    drain(client)
    results = client.post("/api/search", json={"query": "word1 rule", "top_k": 4}).json()["results"]
    assert len({(r["document_id"], r["chunk_index"]) for r in results}) == 4


def test_indexing_again_does_not_duplicate_windows(client):
    document_id = add(client, "long.txt", ENGLISH.encode())
    drain(client)
    before = client.app.state.vector_store.count(document_id)
    client.post(f"/api/documents/{document_id}/index")
    drain(client)
    assert client.app.state.vector_store.count(document_id) == before


def test_query_longer_than_the_model_reads_is_rejected(client, embedder):
    add(client, "a.txt", b"Some text to search.")
    embedder.embed_query = lambda text: (_ for _ in ()).throw(TextTooLong())
    response = client.post("/api/search", json={"query": "long question"})
    assert (response.status_code, response.json()["error"]["code"]) == (422, "query_too_long")


def test_retry_after_a_failure_part_way_through(client, embedder):
    document_id = add(client, "long.txt", " ".join([ENGLISH] * 6).encode())
    batches = []

    def fail_second_batch():
        batches.append(None)
        if len(batches) == 2:
            raise RuntimeError("boom")

    embedder.on_batch = fail_second_batch
    client.app.state.indexer.run_once()
    assert state(client, document_id).status == "pending"
    make_due(client)
    drain(client)
    row = state(client, document_id)
    store = client.app.state.vector_store
    assert (row.status, store.complete_chunks(document_id)) == ("completed", row.total_chunks)


def test_restart_repairs_a_missing_window(client):
    document_id = add(client, "long.txt", ENGLISH.encode())
    drain(client)
    store = client.app.state.vector_store
    total = store.count(document_id)
    with store._session() as qdrant:
        points, _ = qdrant.scroll(store.collection, limit=100)
        later = [p.id for p in points if p.payload["window"] == 1]
        qdrant.delete(store.collection, later[:1])
    client.app.state.indexer.reconcile()
    drain(client)
    assert store.count(document_id) == total


def vectors_in(settings, fingerprint, document_id: UUID) -> int:
    store = make_store(settings, fingerprint)
    try:
        return store.count(document_id)
    finally:
        store.close()


def test_old_vectors_are_kept_until_reindexing_succeeds(settings, embedder):
    with TestClient(create_app(settings, embedder, make_store(settings))) as app:
        document_id = add(app, "long.txt", ENGLISH.encode())
        drain(app)
        old = app.app.state.vector_store.count(document_id)

    newer = FakeEmbedder("fake-2")
    newer.token_limit, newer.failures = 40, 99
    with TestClient(create_app(settings, newer, make_store(settings, "fake-2"))) as app:
        app.app.state.indexer.reconcile()
        for _ in range(6):
            make_due(app)
            app.app.state.indexer.run_once()
        assert state(app, document_id).status == "failed"
    assert vectors_in(settings, "fake-1", document_id) == old  # nothing lost

    newer.failures = 0
    with TestClient(create_app(settings, newer, make_store(settings, "fake-2"))) as app:
        app.post(f"/api/documents/{document_id}/index")
        drain(app)
        assert state(app, document_id).status == "completed"
    assert vectors_in(settings, "fake-1", document_id) == 0
    assert vectors_in(settings, "fake-2", document_id) == old


def test_restart_finishes_an_interrupted_reindex(settings, embedder):
    with TestClient(create_app(settings, embedder, make_store(settings))) as app:
        document_id = add(app, "long.txt", " ".join([ENGLISH] * 6).encode())
        drain(app)

    newer = FakeEmbedder("fake-2")
    newer.token_limit = 40
    with TestClient(create_app(settings, newer, make_store(settings, "fake-2"))) as app:
        indexer = app.app.state.indexer
        indexer.reconcile()
        newer.on_batch = lambda: setattr(indexer, "should_stop", lambda: True)  # shutdown
        indexer.run_once()
        assert state(app, document_id).status == "indexing"
    assert vectors_in(settings, "fake-1", document_id) > 0

    newer.on_batch = lambda: None
    with TestClient(create_app(settings, newer, make_store(settings, "fake-2"))) as app:
        app.app.state.indexer.reconcile()
        drain(app)
        row = state(app, document_id)
        store = app.app.state.vector_store
        assert (row.status, store.complete_chunks(document_id)) == ("completed", row.total_chunks)
    assert vectors_in(settings, "fake-1", document_id) == 0
