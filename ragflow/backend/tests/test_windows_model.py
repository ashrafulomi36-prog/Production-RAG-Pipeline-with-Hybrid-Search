"""Long passages with the real tokenizer and model: ``pytest -m model``."""

from uuid import uuid4

import pytest
from tokenizers import Tokenizer

from app.core.config import Settings
from app.rag.factory import build_embedder, build_reranker
from app.rag.retrieval import DenseRetriever
from app.rag.text import embedding_text
from app.rag.vector_store import QdrantVectorStore, VectorRecord
from app.rag.windows import TextTooLong, split_windows
from tests.test_windows import covered

pytestmark = pytest.mark.model

ENGLISH = " ".join(
    f"Clause {i}: the office keeps record number {i} for three years." for i in range(120)
)
BANGLA = " ".join(f"ধারা {i}: দপ্তর {i} নম্বর নথি তিন বছর সংরক্ষণ করবে।" for i in range(120))
TAILS = {
    "english": (ENGLISH, " Penguins are not allowed inside the library.", "can I bring a penguin to the library?"),
    "bangla": (BANGLA, " গ্রন্থাগারে পেঙ্গুইন নিয়ে প্রবেশ নিষেধ।", "গ্রন্থাগারে কি পেঙ্গুইন আনা যাবে?"),
}


@pytest.fixture(scope="module")
def embedder():
    embedder = build_embedder(Settings())
    if not embedder.available():
        pytest.skip("model not downloaded: python -m app.download_model")
    return embedder


@pytest.fixture(scope="module")
def token_count(embedder):
    """Count with truncation switched off, independently of ``fits``."""
    tokenizer = Tokenizer.from_str(embedder._load().model.tokenizer.to_str())
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return lambda text: len(tokenizer.encode(embedder.profile.passage_prefix + text).ids)


@pytest.mark.parametrize("language", TAILS)
def test_long_passage_is_split_covered_and_searchable(embedder, token_count, language):
    body, tail, question = TAILS[language]
    text = embedding_text(body + tail, from_pdf=False)
    assert token_count(text) > 512
    with pytest.raises(TextTooLong):
        embedder.embed_passages([text])

    windows = split_windows(text, embedder.fits)
    assert max(token_count(window) for window in windows) <= 512
    assert covered(text, windows)

    store = QdrantVectorStore("windows", embedder.dimensions, path=":memory:")
    vectors = embedder.embed_passages(windows)
    store.upsert([VectorRecord(uuid4(), i, v) for i, v in enumerate(vectors)])
    best = DenseRetriever(embedder, store).retrieve(question, 1)[0]
    assert "enguin" in windows[best.chunk_index] or "পেঙ্গুইন" in windows[best.chunk_index]


@pytest.mark.parametrize("language", TAILS)
def test_reranker_reads_the_end_of_a_long_passage(language):
    reranker = build_reranker(Settings())
    if not reranker.available():
        pytest.skip("model not downloaded: python -m app.download_model")
    body, tail, question = TAILS[language]
    with_tail, without_tail = reranker.score(question, [body + tail, body])
    assert with_tail > without_tail


def test_overlong_query_is_rejected(embedder):
    with pytest.raises(TextTooLong):
        embedder.embed_query("পেঙ্গুইন ।" * 400)
