"""Bangla handling, using strings captured from real PyMuPDF extraction."""

import json
import unicodedata
from pathlib import Path

import pytest

from app.rag.chunking import chunk_pages
from app.rag.extraction import PageText
from app.rag.text import embedding_text
from app.services.validation import sanitize_filename

DATA = Path(__file__).parent / "data"
PAIRS = json.loads((DATA / "bangla_pdf_extraction.json").read_text("utf-8"))
CORPUS = json.loads((DATA / "retrieval_corpus.json").read_text("utf-8"))


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def words_intact(pairs: list[tuple[str, str]]) -> float:
    found = [word in text for original, text in pairs for word in nfc(original).split()]
    return sum(found) / len(found)


@pytest.mark.parametrize(
    ("damaged", "correct"),
    [("সর্ বোচ্চ", "সর্বোচ্চ"), ("কর্ মদিবসে", "কর্মদিবসে")],
)
def test_split_reph_is_repaired(damaged: str, correct: str) -> None:
    assert embedding_text(damaged, from_pdf=True) == nfc(correct)


@pytest.mark.parametrize("damaged", ["দেওয়াা", "ল্যাাপটপ", "অন্যাান্য"])
def test_doubled_vowel_sign_is_a_known_unrepaired_problem(damaged: str) -> None:
    # Observed in real extraction. The repair failed the retrieval check.
    assert any(nfc(damaged) in nfc(pair["extracted"]) for pair in PAIRS)
    assert embedding_text(damaged, from_pdf=True) == nfc(damaged)


@pytest.mark.parametrize(
    "text",
    [entry[key] for entry in CORPUS for key in ("passage_bn", "query_bn", "query_mixed")]
    # Words that end in a virama must keep the space that follows them.
    + ["দিক্ নির্ণয়", "বাক্ স্বাধীনতা", "হঠাৎ করে কর্ম শুরু", "আর আমরা"],
)
def test_correct_text_is_left_alone(text: str) -> None:
    assert embedding_text(text, from_pdf=True) == nfc(text)


def test_repairs_apply_only_to_pdf_text() -> None:
    assert embedding_text("সর্ বোচ্চ", from_pdf=False) == nfc("সর্ বোচ্চ")


def test_decomposed_characters_are_normalised() -> None:
    assert embedding_text("\u0995\u09c7\u09be", from_pdf=False) == "\u0995\u09cb"


def test_repair_recovers_more_of_the_original_words() -> None:
    before = words_intact([(p["original"], nfc(p["extracted"])) for p in PAIRS])
    after = words_intact(
        [(p["original"], embedding_text(p["extracted"], from_pdf=True)) for p in PAIRS]
    )

    assert after > before


@pytest.mark.parametrize("mark", ["।", "॥"])
def test_bangla_sentence_marks_are_chunk_boundaries(mark: str) -> None:
    text = f"আমি ভাত খাই{mark} " * 40

    chunks = chunk_pages([PageText(text.strip(), None)], size=100, overlap=0)

    assert len(chunks) > 1
    assert all(chunk.text.endswith(mark) for chunk in chunks)


def test_filenames_keep_bangla_joiners_but_not_direction_overrides() -> None:
    assert sanitize_filename("র\u200d্যাব\u202e.pdf") == "র\u200d্যাব.pdf"
    with pytest.raises(Exception, match="valid name"):
        sanitize_filename("\u200d\u200c")
