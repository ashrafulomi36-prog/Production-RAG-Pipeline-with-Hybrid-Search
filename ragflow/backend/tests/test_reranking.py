"""Reranking on top of hybrid search, and the hybrid fallback."""

import logging
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.rag.reranking import MMARCO, FastEmbedReranker
from app.rag.windows import TextTooLong
from tests.fakes import PRIVATE

# Shared fixtures: a manual-indexing app with a fake embedder.
from tests.test_indexing import add, client, drain, embedder, make_store, settings  # noqa: F401

QUERY = "refund policy days"


class FakeReranker:
    """Prefers passages that mention couriers, whatever hybrid search thought."""

    def __init__(self) -> None:
        self.installed = True
        self.error: Exception | None = None
        self.calls: list[tuple[str, list[str]]] = []

    def available(self) -> bool:
        return self.installed

    def score(self, query, passages):
        self.calls.append((query, list(passages)))
        if self.error:
            raise self.error
        return [passage.count("courier") - 0.5 for passage in passages]


@pytest.fixture
def reranker(client) -> FakeReranker:
    for i in range(6):  # different lengths: exact score ties have no fixed order
        padding = " ".join(f"clause{j}" for j in range(i * 2))
        add(client, f"refund{i}.txt", f"refund policy days {padding}".encode())
    add(client, "shipping.txt", b"Parcels ship by courier every Monday.")
    drain(client)
    fake = FakeReranker()
    client.app.state.reranker = fake
    return fake


def find(client, query=QUERY, **extra):
    response = client.post("/api/search", json={"query": query, **extra})
    assert response.status_code == 200
    return response.json()


def hybrid_only(client, **extra):
    current, client.app.state.reranker = client.app.state.reranker, None
    try:
        return find(client, **extra)
    finally:
        client.app.state.reranker = current


def test_candidates_are_reordered_before_the_cut(client, reranker):
    before = hybrid_only(client, top_k=7)
    assert before["results"][-1]["filename"] == "shipping.txt"  # hybrid ranks it last

    body = find(client, top_k=2)

    assert body["reranked"] is True
    assert [r["rank"] for r in body["results"]] == [1, 2]
    first = body["results"][0]
    assert first["filename"] == "shipping.txt"
    assert first["rerank_score"] == 0.5
    assert body["results"][1]["rerank_score"] == -0.5
    assert len(reranker.calls[0][1]) == 7
    # Only order and the new score change: citations and other scores are kept.
    original = before["results"][-1]
    for key in original.keys() - {"rank", "rerank_score"}:
        assert first[key] == original[key]


def test_only_the_configured_candidates_are_scored(client, reranker):
    client.app.state.settings.rerank_candidates = 3
    body = find(client, top_k=2)
    assert len(reranker.calls[0][1]) == 3
    assert "shipping.txt" not in [r["filename"] for r in body["results"]]

    find(client, top_k=5)  # never fewer than the results asked for
    assert len(reranker.calls[1][1]) == 5


@pytest.mark.parametrize("problem", ["not installed", "fails"])
def test_falls_back_to_hybrid_order(client, reranker, problem, caplog):
    expected = hybrid_only(client)
    assert expected["reranked"] is False
    if problem == "fails":
        reranker.error = RuntimeError(PRIVATE)
    else:
        reranker.installed = False

    with caplog.at_level(logging.WARNING):
        body = find(client)

    assert body == expected
    assert all(r["rerank_score"] is None for r in body["results"])
    assert PRIVATE not in caplog.text
    assert QUERY not in caplog.text


def test_reranking_can_be_switched_off(settings, embedder):
    settings.reranker_enabled = False
    app = create_app(settings, embedder, make_store(settings), reranker=FakeReranker())
    with TestClient(app) as test_client:
        assert test_client.app.state.reranker is None


def test_missing_model_is_reported_unavailable(tmp_path):
    reranker = FastEmbedReranker(MMARCO, tmp_path, batch_size=4, threads=2)
    assert not reranker.available()


class WordTokenizer:
    """One token per word; a query and passage may have ten between them."""

    truncation = {"max_length": 10}

    def encode(self, query, passage=""):
        ids = f"{query} {passage}".split()
        return SimpleNamespace(ids=ids, overflowing=ids[10:])


class WordModel:
    model = SimpleNamespace(tokenizer=WordTokenizer())

    def __init__(self) -> None:
        self.pairs: list[tuple[str, str]] = []

    def rerank_pairs(self, pairs, batch_size):
        self.pairs = list(pairs)
        return (1.0 if "penguin" in passage else -1.0 for _, passage in pairs)


def test_long_passage_is_scored_by_its_best_window(tmp_path):
    reranker = FastEmbedReranker(MMARCO, tmp_path, batch_size=4, threads=2)
    reranker._model = model = WordModel()
    long = " ".join(f"word{i}" for i in range(30)) + " penguin"

    assert reranker.score("find it", ["short passage", long]) == [-1.0, 1.0]

    assert len(model.pairs) > 2
    assert all(not model.model.tokenizer.encode(*pair).overflowing for pair in model.pairs)
    with pytest.raises(TextTooLong):
        reranker.score("one two three four five six", ["short passage"])
