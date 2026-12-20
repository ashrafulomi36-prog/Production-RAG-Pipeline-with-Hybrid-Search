"""The real OCR engine on a generated Bengali page: ``pytest -m model``."""

import pymupdf
import pytest

from app.core.config import Settings
from app.rag.extraction import PDF_LOCK
from app.rag.ocr import TesseractOcr, is_damaged

pytestmark = pytest.mark.model

SENTENCES = ["আমরা প্রতিদিন সকালে স্কুলে যাই।", "বাংলাদেশের রাজধানী ঢাকা একটি বড় শহর।"]


def test_bengali_page_is_read_with_word_spaces(tmp_path):
    engine = TesseractOcr(Settings().tessdata_dir, PDF_LOCK)
    if not engine.available():
        pytest.skip("language data not downloaded: python -m app.download_ocr")
    path = tmp_path / "page.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        html = "".join(f"<p style='font-size:16px'>{line}</p>" for line in SENTENCES)
        page.insert_htmlbox(pymupdf.Rect(50, 50, 550, 400), html)
        document.save(path)

    text = engine.read_page(path, 1)

    words = [word.strip("।") for line in SENTENCES for word in line.split()]
    read = [word.strip("।") for word in text.split()]
    assert sum(word in read for word in words) >= 0.8 * len(words)
    assert not is_damaged(text)
