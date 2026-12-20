"""Formulas that OCR garbles are recovered from the PDF, with fake OCR and model."""

import pymupdf
import pytest

from app.rag.formulas import (
    asks_about_complexity,
    find_complexities,
    marked_line,
    matching_complexities,
)

# Shared fixtures: a manual-indexing app with a fake embedder, model and OCR.
from tests.test_chat import ask, client, drain, embedder, llm, settings  # noqa: F401
from tests.test_documents_api import PDF, upload
from tests.test_ocr import MARKER, FakeOcr, engine, run_ocr, stored_text  # noqa: F401

VAGUE_BANGLA = "এই PDF-এর ভিত্তিতে অ্যালগরিদমের Time Complexity কত?"


def formula_pdf(*pages: list[tuple[str, str, str]]) -> bytes:
    """One page per list of lines: (before, small text, after[, rise]).

    The small text is raised 4 points; a negative rise makes it a subscript.
    """
    with pymupdf.open() as document:
        for lines in pages:
            page = document.new_page()
            for row, (before, script, after, *rise) in enumerate(lines):
                x, y = 50, 80 + 30 * row
                raised = rise[0] if rise else 4
                for text, size, up in ((before, 11, 0), (script, 7, raised), (after, 11, 0)):
                    if text:
                        page.insert_text((x, y - up), text, fontsize=size)
                        x += pymupdf.get_text_length(text, fontsize=size)
        return document.tobytes()


def garbled_page(before: str, superscript: str, after: str) -> list[tuple[str, str, str]]:
    return [(f"{MARKER} page", "", ""), (before, superscript, after)]


def add_book(client, engine, *pages, name="book.pdf", ocr=True, reads=("0(112)",)) -> str:
    """Upload, then OCR with an engine that garbles each page's formula as given."""
    engine.read_page = lambda path, number: (
        f"time complexity on page {number} is {reads[min(number, len(reads)) - 1]}"
    )
    document_id = upload(client, name, formula_pdf(*pages), PDF).json()["id"]
    drain(client)
    if ocr:
        assert run_ocr(client, document_id).status_code == 202
    return document_id


def sent_sources(llm) -> list[dict]:
    return llm.prompts[-1]["sources"]


def sent_formulas(llm) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {}
    for source in sent_sources(llm):
        merged.update(source.get("pdf_formulas", {}))
    return merged


def test_the_original_formula_accompanies_the_garbled_ocr_text(client, engine, llm):
    add_book(client, engine, garbled_page("T = O(n", "3", " log k)"), reads=["O(n? logk)"])

    body = ask(client, "What is the time complexity?").json()

    assert body["answered"] is True
    [source] = sent_sources(llm)
    assert source["read_by_ocr"] is True
    assert "O(n? logk)" in source["text"]  # the OCR text is passed on unchanged
    assert source["pdf_formulas"] == {"1": ["O(n^3 log k)"]}
    assert "O(n? logk)" in stored_text(client, "complexity")  # and so is the stored one
    assert "n^3" not in stored_text(client, "complexity")
    rules = " ".join(llm.instructions.split())
    assert "Trust them over the text" in rules
    assert "Never assign one to an algorithm" in rules
    assert "say it is ambiguous" in rules


@pytest.mark.parametrize(
    "question",
    ["What is the time complexity on page 2?", "পৃষ্ঠা ২ এর টাইম কমপ্লেক্সিটি কত?"],
)
def test_a_named_page_gets_only_its_own_formulas(client, engine, llm, question):
    add_book(
        client,
        engine,
        garbled_page("O(n", "2", ")"),
        garbled_page("O(NK", "2", ")"),
        garbled_page("O(log n)", "", ""),
        reads=["O(n?)", "0(112)", "O(logn)"],
    )

    body = ask(client, question).json()

    assert body["pages"] == [2]
    assert sent_formulas(llm)["2"] == ["O(NK^2)"]
    assert set(sent_formulas(llm)) <= {"1", "2", "3"}  # only pages the passage spans
    assert body["notice"] is None  # the page says which one is meant


def test_pages_not_read_by_ocr_get_nothing_extra(client, engine, llm):
    add_book(client, engine, [("T = O(n", "3", ")")], name="healthy.pdf", ocr=False)

    body = ask(client, "What is the time complexity?").json()

    assert body["answered"] is True
    assert body["notice"] is None
    for source in sent_sources(llm):
        assert not {"read_by_ocr", "pdf_formulas"} & set(source)


def test_offered_but_not_run_ocr_adds_nothing(client, engine, llm):
    add_book(client, engine, garbled_page("O(n", "2", ")"), ocr=False)

    ask(client, "What is the time complexity?")

    assert "read_by_ocr" not in sent_sources(llm)[0]


def test_a_formula_is_not_given_to_a_passage_without_it(client, engine, llm):
    """Problem 1.3's O(n^3 log k) went to problem 1.4, which starts on the same page."""
    page = garbled_page("Paths cost O(n", "3", " log k)")
    add_book(client, engine, page, reads=["shortest path with exactly k edges"])

    body = ask(client, "What is the time complexity of the shortest path?").json()

    [source] = sent_sources(llm)
    assert source["read_by_ocr"] is True
    assert "pdf_formulas" not in source
    assert body["notice"] is None


@pytest.mark.parametrize(
    ("text", "page_formulas", "matched"),
    [
        ("cost O(n? logk) here", ["O(n^3 log k)", "O(k^3 log n)"], ["O(n^3 log k)"]),
        ("O(k? logn)", ["O(n^3 log k)", "O(k^3 log n)"], ["O(k^3 log n)"]),
        ("O(n? log k)", ["O(n^3 log k)", "O(n^2 log k)"], ["O(n^3 log k)", "O(n^2 log k)"]),
        ("O(n?)", ["O(n^3)", "O(n^2)", "O(n^2 log k)"], ["O(n^3)", "O(n^2)"]),
        ("takes 0(112)", ["O(NK^2)", "O(n^3 log k)"], ["O(NK^2)"]),
        ("O(logn)", ["O(n)", "O(log n)"], ["O(log n)"]),
        ("O(m)", ["O(n)"], []),
        ("O(1)", ["O(n)"], []),
        ("shortest path with exactly k edges", ["O(n^3 log k)"], []),
        ("f(0) = 10(5)", ["O(n)"], []),
    ],
)
def test_formulas_are_matched_by_variables_not_by_page(text, page_formulas, matched):
    assert matching_complexities(text, page_formulas) == matched


def lines_of(pdf: bytes) -> list[str]:
    with pymupdf.open(stream=pdf) as document:
        blocks = document[0].get_text("rawdict")["blocks"]
    return [marked_line(line) for block in blocks for line in block.get("lines", [])]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (("O(n", "3", " log k)"), "O(n^3 log k)"),
        (("O(n³)", "", ""), "O(n^3)"),
        (("O(NK²)", "", ""), "O(NK^2)"),
        (("O(2", "n-1", ")"), "O(2^(n-1))"),
        (("O(2", "2n", ")"), "O(2^(2n))"),
        (("O(2", "kn", ")"), "O(2^(kn))"),
        (("O(T", "ui", ")", -3), "O(T_(ui))"),
        (("O(n", "10", ")"), "O(n^10)"),
        (("O(n3 + 12)", "", ""), "O(n3 + 12)"),  # plain digits are not powers
    ],
)
def test_superscripts_keep_their_meaning(line, expected):
    assert lines_of(formula_pdf([line])) == [expected]


def test_lowered_small_text_is_a_subscript():
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((50, 80), "T", fontsize=11)
        page.insert_text((57, 83), "1", fontsize=7)
        assert lines_of(document.tobytes()) == ["T_1"]


def test_only_balanced_asymptotic_expressions_are_taken():
    text = "সময়O(n log(n)) and Θ(V + E). FOO(1), O( and O(n^2) twice O(n^2)"
    assert find_complexities(text) == ["O(n log(n))", "Θ(V + E)", "O(n^2)"]
    assert asks_about_complexity(VAGUE_BANGLA)
    assert asks_about_complexity("What is its Big-O?")
    assert not asks_about_complexity("How long are refunds accepted?")


@pytest.mark.parametrize(
    ("question", "warning"),
    [(VAGUE_BANGLA, "একমাত্র উত্তর নাও"), ("What is the time complexity?", "may not be the only")],
)
def test_a_vague_question_is_not_answered_as_if_there_were_one(client, engine, llm, question, warning):
    pages = garbled_page("O(n", "3", " log k)"), garbled_page("O(NK", "2", ")")
    add_book(client, engine, *pages, reads=["O(n? logk)", "0(112)"])

    body = ask(client, question).json()

    assert warning in body["notice"]
    assert "O(n^3 log k) (p. 1)" in body["notice"]
    assert "O(NK^2) (p. 2)" in body["notice"]


def test_the_warning_also_covers_documents_without_ocr(client, engine, llm):
    add_book(client, engine, [("O(n", "2", ") and O(log n)")], ocr=False)

    body = ask(client, "What is the time complexity?").json()

    assert "O(log n)" in body["notice"]


def test_no_warning_for_one_complexity_or_another_subject(client, engine, llm):
    pages = garbled_page("O(n", "3", ")"), garbled_page("O(n", "3", ")")
    add_book(client, engine, *pages, reads=["O(n?)"])

    assert ask(client, "What is the time complexity?").json()["notice"] is None
    add_book(client, engine, garbled_page("O(log n)", "", ""), name="other.pdf")
    assert ask(client, "What does the book cover?").json()["notice"] is None


def test_an_unreadable_pdf_still_gets_an_answer(client, engine, llm, settings, caplog):
    add_book(client, engine, garbled_page("O(n", "3", ")"))
    for stored in settings.upload_dir.glob("*.pdf"):
        stored.unlink()

    body = ask(client, "What is the time complexity?").json()

    assert body["answered"] is True
    assert sent_sources(llm)[0]["read_by_ocr"] is True
    assert "pdf_formulas" not in sent_sources(llm)[0]
