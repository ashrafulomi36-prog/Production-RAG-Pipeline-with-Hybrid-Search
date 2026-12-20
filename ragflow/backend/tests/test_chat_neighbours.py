"""The passages next to the best ones are sent with them, within the budget."""

from uuid import UUID

import pytest

from app.rag.generation import Generated
from app.services import chat as chat_service

# Shared fixtures: a manual-indexing app with a fake embedder and fake model.
from tests.test_chat import ask, client, drain, embedder, llm, settings  # noqa: F401
from tests.test_documents_api import PDF, upload

WORDS = ["apple", "bridge", "candle", "desert", "engine", "forest", "garden"]


@pytest.fixture
def book(client, make_pdf) -> UUID:
    pdf = make_pdf(*[" ".join([word] * 20) for word in WORDS])
    document_id = upload(client, "book.pdf", pdf, PDF).json()["id"]
    drain(client)
    return UUID(document_id)


def chunks(client, document_id):
    with client.app.state.session_factory() as session:
        rows = chat_service.IndexRepository(session).passages({document_id})
        return [chat_service._as_result(*rows[key]) for key in sorted(rows, key=lambda k: k[1])]


def with_neighbours(client, results):
    with client.app.state.session_factory() as session:
        return chat_service._with_neighbours(session, results)


def indexes(results) -> list[int]:
    return [result.chunk_index for result in results]


def test_neighbours_of_the_best_two_go_ahead_of_the_other_results(client, book):
    all_chunks = chunks(client, book)
    assert len(all_chunks) >= 7
    ranked = [all_chunks[i] for i in (4, 1, 6, 0)]

    assert indexes(with_neighbours(client, ranked)) == [4, 1, 3, 0, 5, 2, 6]


def test_no_duplicates_and_nothing_past_the_ends(client, book):
    all_chunks = chunks(client, book)
    last = len(all_chunks) - 1

    assert indexes(with_neighbours(client, all_chunks[:2])) == [0, 1, 2]
    assert indexes(with_neighbours(client, [all_chunks[last]])) == [last, last - 1]
    assert with_neighbours(client, []) == []


def test_the_answer_can_cite_a_neighbour_with_its_own_pages(client, book, llm):
    client.app.state.settings.chat_top_k = 1

    ask(client, "desert")
    sent = llm.prompts[-1]["sources"]

    assert len(sent) == 3
    stored = chunks(client, book)
    middle = next(c for c in stored if c.text.startswith(sent[0]["text"][:20]))
    llm.reply = Generated(True, "From the next passage [3].")
    [citation] = ask(client, "desert").json()["citations"]
    neighbour = stored[middle.chunk_index + 1]
    assert citation["document_id"] == str(book)
    assert citation["chunk_index"] == neighbour.chunk_index
    assert (citation["page_start"], citation["page_end"]) == (
        neighbour.page_start,
        neighbour.page_end,
    )


def test_neighbours_stay_within_the_token_budget(client, book, llm, monkeypatch):
    size = chat_service._estimated_tokens(chunks(client, book)[3].text)
    monkeypatch.setattr(chat_service, "CONTEXT_TOKEN_BUDGET", int(size * 2.5))
    client.app.state.settings.chat_top_k = 1

    ask(client, "desert")
    sent = llm.prompts[-1]["sources"]

    assert len(sent) == 2  # the result and the passage before it
    assert [source["number"] for source in sent] == [1, 2]
