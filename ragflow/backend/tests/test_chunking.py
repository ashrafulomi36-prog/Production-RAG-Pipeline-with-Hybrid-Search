import pytest

from app.rag.chunking import PAGE_SEPARATOR, chunk_pages
from app.rag.extraction import PageText

PAGES = [
    PageText("Apples are red. " * 20, 2),
    PageText("Bananas are yellow. " * 20, 5),
]


@pytest.mark.parametrize(("size", "overlap"), [(100, 0), (100, 30), (250, 100), (5000, 100)])
def test_chunks_cover_all_text_with_exact_offsets(size: int, overlap: int) -> None:
    text = PAGE_SEPARATOR.join(page.text for page in PAGES)

    chunks = chunk_pages(PAGES, size=size, overlap=overlap)

    covered: set[int] = set()
    for index, chunk in enumerate(chunks):
        assert chunk.index == index
        assert 0 < len(chunk.text) <= size
        assert chunk.text == text[chunk.char_start : chunk.char_end]
        covered.update(range(chunk.char_start, chunk.char_end))
    assert all(i in covered for i, char in enumerate(text) if not char.isspace())


def test_consecutive_chunks_overlap() -> None:
    chunks = chunk_pages(PAGES, size=100, overlap=30)

    assert all(b.char_start < a.char_end for a, b in zip(chunks, chunks[1:]))


def test_chunk_spanning_pages_records_both() -> None:
    pages = [PageText("end of page two", 2), PageText("start of page five", 5)]

    [chunk] = chunk_pages(pages, size=200, overlap=0)

    assert (chunk.page_start, chunk.page_end) == (2, 5)


def test_text_without_spaces_is_hard_split() -> None:
    chunks = chunk_pages([PageText("x" * 450, None)], size=200, overlap=50)

    assert [(c.char_start, c.char_end) for c in chunks] == [(0, 200), (150, 350), (300, 450)]


def test_invalid_overlap_is_rejected() -> None:
    with pytest.raises(ValueError):
        chunk_pages(PAGES, size=100, overlap=50)
