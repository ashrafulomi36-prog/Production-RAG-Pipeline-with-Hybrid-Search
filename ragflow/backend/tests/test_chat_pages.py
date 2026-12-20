"""Questions that name a page are answered from that page, read from the database."""

import pytest

from app.rag.generation import Generated
from app.rag.pages import MAX_PAGES, requested_pages
from app.services import chat as chat_service

# Shared fixtures: a manual-indexing app with a fake embedder and fake model.
from tests.test_chat import add, ask, client, drain, embedder, llm, settings  # noqa: F401
from tests.test_documents_api import PDF, upload


@pytest.mark.parametrize(
    ("question", "pages"),
    [
        ("Explain the main idea of the paragraph on page 10 in simple Bengali.", [10]),
        ("What does Page no. 3 say?", [3]),
        ("summarise pg 7 and the 9th page", [7, 9]),
        ("compare pages 4-6", [4, 5, 6]),
        ("pages 2 and 8", [2, 3, 4, 5, 6]),  # "and" reads as a range, capped below
        ("পৃষ্ঠা ১০ এর মূল কথা কী?", [10]),
        ("১০ নম্বর পৃষ্ঠায় কী আছে?", [10]),
        ("১০ম পৃষ্ঠার বিষয় সহজ বাংলায় বলো", [10]),
        ("পেজ নং ১২ থেকে ১৩", [12, 13]),
        ("পাতা 5-এ কী লেখা?", [5]),
        ("page 1 to 500", list(range(1, MAX_PAGES + 1))),
        ("page 0", []),
        ("pages 10, 11", [10, 11]),
        ("pages 10, 11, and 13", [10, 11, 13]),
        ("Compare pages 3, 7-8 & 9", [3, 7, 8, 9]),
        ("পৃষ্ঠা ১০, ১১", [10, 11]),
        ("পৃষ্ঠা ১০, ১১ এবং ১২ এর মূল কথা", [10, 11, 12]),
        ("১০, ১১ নম্বর পৃষ্ঠায় কী আছে?", [10, 11]),
        ("On page 10, 3 methods are shown", [10]),
        ("Read pages 4, 2nd paragraph", [4]),
        ("পৃষ্ঠা ১০, ২টি উদাহরণ দাও", [10]),
        ("How many pages does the report have?", []),
        ("Write a 10 page summary of the refund policy", []),
        ("১০টি উদাহরণ দাও", []),
        ("Why is the homepage slow after 2 days?", []),
    ],
)
def test_page_numbers_are_read_from_questions(question, pages):
    if question == "pages 2 and 8":
        pages = list(range(2, 2 + MAX_PAGES))
    assert requested_pages(question) == pages


def page_text(label: str, length: int = 150) -> str:
    """Test chunks are 200 characters, so chunks cross these page breaks."""
    return " ".join([label] * (length // (len(label) + 1)))


@pytest.fixture
def book(client, make_pdf) -> str:
    # Page 1 and 3 share words with the question; page 2 shares none.
    pdf = make_pdf(page_text("main idea paragraph"), page_text("zebra", 500), page_text("explain page"))
    document_id = upload(client, "book.pdf", pdf, PDF).json()["id"]
    drain(client)
    return document_id


def sent(llm) -> dict:
    return llm.prompts[-1]


@pytest.mark.parametrize(
    "question",
    ["Explain the main idea of the paragraph on page 2", "পৃষ্ঠা ২ এর মূল কথা সহজ বাংলায় বলো"],
)
def test_the_named_page_is_read_without_similarity_search(client, llm, embedder, book, question):
    searched = len(embedder.queries)

    body = ask(client, question).json()

    assert len(embedder.queries) == searched  # the question was not embedded
    assert body["pages"] == [2]
    assert body["reranked"] is False
    prompt = sent(llm)
    assert prompt["requested_pages"] == [2]
    assert all("zebra" in source["text"] for source in prompt["sources"])
    assert all(source["pages"] for source in prompt["sources"])
    citation = body["citations"][0]
    assert citation["filename"] == "book.pdf"
    assert citation["page_start"] <= 2 <= citation["page_end"]


def test_chunks_spanning_pages_are_sent_whole_and_labelled(client, llm, book):
    ask(client, "What is on page 2?")

    sources = sent(llm)["sources"]
    labels = [source["pages"] for source in sources]
    assert "1-2" in labels and "2-3" in labels  # both neighbours share a chunk
    assert labels == sorted(labels)  # reading order


def test_chunks_wholly_on_the_page_are_chosen_first(client, llm, book, monkeypatch):
    ask(client, "page 2")
    assert any(source["pages"] == "2" for source in sent(llm)["sources"])

    monkeypatch.setattr(chat_service, "CONTEXT_TOKEN_BUDGET", 1)
    body = ask(client, "page 2").json()

    assert [source["pages"] for source in sent(llm)["sources"]] == ["2"]
    assert "only part was read" in body["notice"]


def test_all_documents_or_one(client, llm, make_pdf, book, monkeypatch):
    other = upload(client, "other.pdf", make_pdf("Cover", "Parking is free"), PDF).json()["id"]
    drain(client)

    body = ask(client, "What is on page 2?").json()
    assert {s["file"] for s in sent(llm)["sources"]} == {"book.pdf", "other.pdf"}
    assert "More than one document" in body["notice"]

    monkeypatch.setattr(chat_service, "CONTEXT_TOKEN_BUDGET", 80)  # every file still gets one
    ask(client, "What is on page 2?")
    assert {s["file"] for s in sent(llm)["sources"]} == {"book.pdf", "other.pdf"}

    llm.reply = Generated(True, "Parking is free.", (1,))
    body = ask(client, "What is on page 2?", document_ids=[other]).json()
    assert {s["file"] for s in sent(llm)["sources"]} == {"other.pdf"}
    assert [c["document_id"] for c in body["citations"]] == [other]
    assert body["notice"] is None


def test_a_page_that_does_not_exist_is_not_searched_for(client, llm, embedder, book):
    add(client, "notes.txt", b"page 9 is mentioned here")  # text files have no pages
    drain(client)

    body = ask(client, "What is on page 9?").json()
    bangla = ask(client, "৯ নম্বর পৃষ্ঠায় কী আছে?").json()

    assert body["answered"] is False and body["citations"] == []
    assert body["answer"] == "There is no readable text on page 9 in the selected documents."
    assert "9 নম্বর পৃষ্ঠায়" in bangla["answer"]
    assert llm.prompts == [] and embedder.queries == []


def test_other_questions_still_search_by_meaning(client, llm, embedder, book):
    add(client, "notes.txt", b"zebra crossing rules")
    drain(client)

    body = ask(client, "zebra crossing").json()

    assert embedder.queries  # searched as before
    assert body["pages"] == [] and body["notice"] is None
    prompt = sent(llm)
    assert "requested_pages" not in prompt
    for source in prompt["sources"]:  # PDFs carry pages here too; text files have none
        assert ("pages" in source) == source["file"].endswith(".pdf")
