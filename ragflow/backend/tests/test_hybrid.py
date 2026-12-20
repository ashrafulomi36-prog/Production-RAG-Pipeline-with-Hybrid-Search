"""BM25, Reciprocal Rank Fusion and the hybrid search built from them."""

from uuid import UUID, uuid4

import pytest

from app.rag.fusion import reciprocal_rank_fusion
from app.rag.keyword import KeywordIndex, tokenize
from app.rag.retrieval import HybridRetriever
from app.rag.vector_store import Hit
from tests.test_documents_api import PDF, upload

# Shared fixtures: a manual-indexing app with a fake embedder.
from tests.test_indexing import add, client, drain, embedder, settings  # noqa: F401

A, B, C = (UUID(int=n) for n in (1, 2, 3))


def index_of(**documents: str) -> tuple[KeywordIndex, dict[str, UUID]]:
    ids = {name: uuid4() for name in documents}
    texts = {ids[name]: text for name, text in documents.items()}
    index = KeywordIndex()
    index.sync(texts, lambda document_id: [(0, texts[document_id])])
    return index, ids


def found(index, ids, query, **options) -> list[str]:
    names = {document_id: name for name, document_id in ids.items()}
    return [names[hit.document_id] for hit in index.search(query, 10, **options)]


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("The Refund policy, of 2024!", ["refund", "policy", "2024"]),
        ("ছুটির নীতি। কর্মচারী", ["ছুটির", "নীতি", "কর্মচারী"]),  # vowel signs stay in words
        ("PDFফাইল policyটি", ["pdf", "ফাইল", "policy"]),  # scripts are split apart
        ("২০ দিন, 20 days", ["20", "দিন", "20", "days"]),
        ("বো র‍্যাব", ["বো", "র্যাব"]),  # NFC, joiners ignored
    ],
)
def test_tokenize_handles_bangla_and_english(text, words):
    assert tokenize(text) == words


def test_bm25_prefers_rare_words_repetition_and_short_passages():
    index, ids = index_of(
        rare="invoice zebra",
        common="invoice total",
        repeated="invoice invoice total",
        long="invoice " + "filler " * 80,
    )
    assert found(index, ids, "zebra invoice")[0] == "rare"
    assert found(index, ids, "invoice")[-1] == "long"
    ranked = found(index, ids, "invoice")
    assert ranked.index("repeated") < ranked.index("long")


def test_bm25_returns_only_matching_passages():
    index, ids = index_of(a="refund within thirty days", b="courier delivery")
    assert found(index, ids, "refund") == ["a"]
    assert found(index, ids, "umbrella") == []
    assert found(index, ids, "how do I the of কি") == []  # only common words
    assert KeywordIndex().search("refund", 5) == []


def test_bm25_mixed_bangla_english_query_and_filter():
    index, ids = index_of(
        english="Refund policy for online orders.",
        bangla="অর্থ ফেরত পেতে রসিদ লাগবে।",
        other="Office picnic on Friday.",
    )
    assert set(found(index, ids, "অর্থ ফেরত policy")) == {"english", "bangla"}
    assert found(index, ids, "অর্থ ফেরত policy", document_ids=[ids["english"]]) == ["english"]


def test_keyword_index_follows_additions_and_removals_reading_each_document_once():
    index, loaded = KeywordIndex(), []

    def load(document_id):
        loaded.append(document_id)
        return [(0, "alpha beta"), (1, "gamma")]

    index.sync([A, B], load)
    index.sync([A, B], load)
    assert sorted(loaded, key=str) == [A, B]
    index.sync([B, C], load)
    assert {hit.document_id for hit in index.search("alpha", 10)} == {B, C}
    index.sync([], load)
    assert index.search("alpha gamma", 10) == []
    assert not index._postings and not index._lengths


def hits(*documents: UUID) -> list[Hit]:
    return [Hit(document_id, 0, 1.0 - n / 10) for n, document_id in enumerate(documents)]


def test_rrf_adds_reciprocal_ranks_and_keeps_each_chunk_once():
    fused = reciprocal_rank_fusion({"dense": hits(A, B), "keyword": hits(B, C)}, k=60)
    assert [hit.document_id for hit in fused] == [B, A, C]
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert fused[1].score == pytest.approx(1 / 61)
    assert set(fused[0].scores) == {"dense", "keyword"} and set(fused[2].scores) == {"keyword"}


def test_rrf_ignores_repeats_and_breaks_ties_by_list_order():
    fused = reciprocal_rank_fusion({"dense": hits(A, A, B), "keyword": hits(C)})
    assert [hit.document_id for hit in fused] == [A, C, B]  # A and C tie: dense first
    assert fused[2].score == pytest.approx(1 / 62)  # the repeat took no rank


def test_chunks_of_one_document_stay_separate():
    ranking = [Hit(A, 0, 0.9), Hit(A, 1, 0.8)]
    assert len(reciprocal_rank_fusion({"dense": ranking, "keyword": ranking})) == 2


def test_hybrid_retriever_looks_deeper_than_the_limit():
    class Fixed:
        def __init__(self, ranking):
            self.ranking = ranking

        def retrieve(self, query, limit, document_ids=None):
            return self.ranking[:limit]

    fused = HybridRetriever({"dense": Fixed(hits(A, C)), "keyword": Fixed(hits(B, C))}).retrieve(
        "q", 1
    )
    assert [hit.document_id for hit in fused] == [C]  # second in both beats first in one


def search(client, query, **extra):
    return client.post("/api/search", json={"query": query, **extra}).json()


def test_search_merges_both_rankings_without_duplicates(client, make_pdf):
    upload(client, "codes.pdf", make_pdf("Cover", "Form TR4471 covers travel claims"), PDF)
    add(client, "other.txt", "অর্থ ফেরত policy সম্পর্কে তথ্য।".encode())
    add(client, "picnic.txt", b"Office picnic on Friday.")
    drain(client)

    results = search(client, "TR4471 অর্থ ফেরত policy")["results"]

    places = [(r["document_id"], r["chunk_index"]) for r in results]
    assert len(places) == len(set(places)) == 3
    assert [r["rank"] for r in results] == [1, 2, 3]
    assert [r["score"] for r in results] == sorted((r["score"] for r in results), reverse=True)
    by_name = {r["filename"]: r for r in results}
    code = by_name["codes.pdf"]
    assert code["page_start"] <= 2 <= code["page_end"]
    assert code["keyword_score"] > 0 and code["similarity"] is not None
    assert by_name["picnic.txt"]["keyword_score"] is None
    assert results[-1]["filename"] == "picnic.txt"


def test_keyword_search_covers_only_searchable_documents(client):
    document_id = add(client, "a.txt", b"The zanzibar clause applies.")
    assert search(client, "zanzibar")["results"] == []  # not indexed yet
    drain(client)
    assert search(client, "zanzibar")["results"][0]["keyword_score"] > 0
    client.delete(f"/api/documents/{document_id}")
    assert search(client, "zanzibar")["results"] == []
    other = add(client, "b.txt", b"Another file entirely.")  # a search syncs the index
    drain(client)
    assert all(r["keyword_score"] is None for r in search(client, "zanzibar")["results"])
    held = {key[0] for key in client.app.state.keyword_index._lengths}
    assert held == {other}
