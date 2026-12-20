"""Retrieval quality with the real model and vector store.

Slow and needs the downloaded model, so it only runs on request:
``pytest -m model -s``
"""

import json
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

import pytest

from app.core.config import Settings
from app.rag.factory import build_embedder, build_reranker
from app.rag.keyword import KeywordIndex
from app.rag.retrieval import DenseRetriever, HybridRetriever, KeywordRetriever
from app.rag.text import embedding_text
from app.rag.vector_store import QdrantVectorStore, VectorRecord

pytestmark = pytest.mark.model

CORPUS = json.loads(
    (Path(__file__).parent / "data" / "retrieval_corpus.json").read_text(encoding="utf-8")
)
IDS = [uuid5(NAMESPACE_URL, topic["topic"]) for topic in CORPUS]
# name: (query field, passage field, required top-3 share or None to report only)
CASES = {
    "English -> English": ("query_en", "passage_en", 0.9),
    "Bangla -> Bangla": ("query_bn", "passage_bn", 0.9),
    "English -> Bangla": ("query_en", "passage_bn", None),
    "Bangla -> English": ("query_bn", "passage_en", None),
    "Mixed -> English": ("query_mixed", "passage_en", None),
    "Mixed -> Bangla": ("query_mixed", "passage_bn", None),
    "Banglish -> Bangla": ("query_banglish", "passage_bn", None),
    "Banglish -> English": ("query_banglish", "passage_en", None),
}


CANDIDATES = 20  # the RERANK_CANDIDATES default


class Reranked:
    """Hybrid search followed by the cross-encoder, as the search API does it."""

    def __init__(self, hybrid, reranker, texts):
        self.hybrid, self.reranker, self.texts = hybrid, reranker, texts

    def retrieve(self, query, limit, document_ids=None):
        hits = self.hybrid.retrieve(query, max(limit, CANDIDATES), document_ids)
        head = hits[:CANDIDATES]
        scores = self.reranker.score(query, [self.texts[hit.document_id] for hit in head])
        order = sorted(range(len(head)), key=lambda i: -scores[i])
        return ([head[i] for i in order] + hits[CANDIDATES:])[:limit]


@pytest.fixture(scope="module")
def reranker():
    reranker = build_reranker(Settings())
    if not reranker.available():
        pytest.skip("model not downloaded: python -m app.download_model")
    return reranker


@pytest.fixture(scope="module")
def retrievers(reranker):
    embedder = build_embedder(Settings())
    if not embedder.available():
        pytest.skip("model not downloaded: python -m app.download_model")
    built = {}
    for passage in ("passage_en", "passage_bn"):
        store = QdrantVectorStore(passage, embedder.dimensions, path=":memory:")
        vectors = embedder.embed_passages(
            [embedding_text(topic[passage], from_pdf=False) for topic in CORPUS]
        )
        store.upsert([VectorRecord(i, 0, v) for i, v in zip(IDS, vectors, strict=True)])
        keywords = KeywordIndex()
        keywords.sync(IDS, lambda i: [(0, CORPUS[IDS.index(i)][passage])])
        dense, keyword = DenseRetriever(embedder, store), KeywordRetriever(keywords)
        hybrid = HybridRetriever({"dense": dense, "keyword": keyword})
        texts = {i: topic[passage] for i, topic in zip(IDS, CORPUS, strict=True)}
        built[passage] = {
            "dense": dense,
            "keyword": keyword,
            "hybrid": hybrid,
            "reranked": Reranked(hybrid, reranker, texts),
        }
    return built


@pytest.mark.parametrize("case", CASES)
def test_retrieval_quality(retrievers, case):
    query_field, passage_field, required = CASES[case]
    report = [f"{case:20}"]
    top3 = {}
    for name, retriever in retrievers[passage_field].items():
        ranks = []
        for document_id, topic in zip(IDS, CORPUS, strict=True):
            hits = retriever.retrieve(topic[query_field], len(CORPUS))
            found = [hit.document_id for hit in hits]
            # Keyword search may not return the passage at all.
            ranks.append(found.index(document_id) + 1 if document_id in found else len(CORPUS) + 1)
        top1 = sum(rank == 1 for rank in ranks) / len(ranks)
        top3[name] = sum(rank <= 3 for rank in ranks) / len(ranks)
        mrr = sum(1 / rank for rank in ranks if rank <= len(CORPUS)) / len(ranks)
        report.append(f"{name}: top1 {top1:4.0%} top3 {top3[name]:4.0%} mrr {mrr:.3f}")
    print("\n" + " | ".join(report))
    if required:
        assert top3["dense"] >= required
        assert top3["hybrid"] >= required
        assert top3["reranked"] >= required


# Records that differ only by an identifier: meaning alone cannot tell them apart.
CODES = [f"INV-{10007 + 1873 * n}" for n in range(48)]
NAMES = ["Rahim Uddin", "Karim Ahmed", "Nusrat Jahan", "John Miller", "Priya Das", "Sadia Islam"]
RECORDS = {
    "english": (
        "Invoice {} was issued to {}. The amount of {} taka is due within thirty days.",
        "what is the amount on invoice {}?",
    ),
    "bangla": (
        "চালান {} গ্রাহক {}-এর নামে ইস্যু করা হয়েছে। {} টাকা ত্রিশ দিনের মধ্যে পরিশোধ করতে হবে।",
        "{} চালানে কত টাকা বাকি?",
    ),
}


@pytest.mark.parametrize("language", RECORDS)
def test_hybrid_tells_look_alike_records_apart(language, reranker):
    embedder = build_embedder(Settings())
    if not embedder.available():
        pytest.skip("model not downloaded: python -m app.download_model")
    record, question = RECORDS[language]
    ids = [uuid5(NAMESPACE_URL, code) for code in CODES]
    texts = [record.format(code, NAMES[n % 6], 1000 + 370 * n) for n, code in enumerate(CODES)]
    store = QdrantVectorStore("records", embedder.dimensions, path=":memory:")
    vectors = embedder.embed_passages(texts)
    store.upsert([VectorRecord(i, 0, v) for i, v in zip(ids, vectors, strict=True)])
    keywords = KeywordIndex()
    keywords.sync(ids, lambda i: [(0, texts[ids.index(i)])])
    dense = DenseRetriever(embedder, store)
    hybrid = HybridRetriever({"dense": dense, "keyword": KeywordRetriever(keywords)})
    first = {
        name: sum(
            retriever.retrieve(question.format(code), 1)[0].document_id == document_id
            for document_id, code in zip(ids, CODES, strict=True)
        )
        for name, retriever in (
            ("dense", dense),
            ("hybrid", hybrid),
            ("reranked", Reranked(hybrid, reranker, dict(zip(ids, texts, strict=True)))),
        )
    }
    print(f"\nlook-alike records, {language}: first place {first} of {len(CODES)}")
    assert first["hybrid"] > first["dense"]
    assert first["hybrid"] >= 0.8 * len(CODES)
    assert first["reranked"] >= 0.8 * len(CODES)
