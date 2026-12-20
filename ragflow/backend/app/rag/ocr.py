"""Optional OCR for PDF pages whose Bengali text cannot be read as stored.

Some PDFs (XeTeX ones, for example) display Bengali correctly but store it with
letters out of order and without usable spaces. PyMuPDF includes the Tesseract
engine, so only the language data has to be downloaded.
"""

import re
from pathlib import Path
from typing import Protocol

import pymupdf

LANGUAGES = ("ben", "eng")
DPI = 300
MAX_PIXELS = 15_000_000  # very large pages are read at a lower resolution

# A Bengali vowel sign or hasanta with no Bengali letter before it cannot occur
# in correct text.
_STRANDED = re.compile("(?<![ঀ-৿‌‍])[া-ৌ্ৗ]")
_BENGALI = re.compile("[ঀ-৿]")
# A page is damaged if it has this many stranded signs, in number and in share.
MIN_STRANDED = 2
MIN_STRANDED_SHARE = 0.005
MIN_BENGALI = 20

# A gap between letters wider than this share of the font size separates words.
_WORD_GAP = 0.15


def is_damaged(text: str) -> bool:
    """Whether extracted text shows the Bengali damage that OCR can repair."""
    letters = len(_BENGALI.findall(text))
    stranded = len(_STRANDED.findall(text))
    return (
        letters >= MIN_BENGALI
        and stranded >= MIN_STRANDED
        and stranded / letters >= MIN_STRANDED_SHARE
    )


def spaced_text(page: dict) -> str:
    """Text of an OCR page (``get_text("rawdict")``) with the word spaces back.

    MuPDF spreads each recognised word's box evenly over its letters and drops
    most spaces between Bengali words, so they are rebuilt from the gaps. A gap
    after a zero-width letter (hasanta) is inside a word, not between two.
    """
    lines: list[str] = []
    for block in page["blocks"]:
        for line in block.get("lines", []):
            text, previous = "", None
            for span in line["spans"]:
                for char in span["chars"]:
                    if previous is not None:
                        left, right = previous["bbox"][0], previous["bbox"][2]
                        gap = char["bbox"][0] - right
                        if gap > _WORD_GAP * span["size"] and right - left > 0.01:
                            text += " "
                    text += char["c"]
                    previous = char
            if text.strip():
                lines.append(" ".join(text.split()))
    return "\n".join(lines)


class OcrEngine(Protocol):
    def available(self) -> bool: ...
    def read_page(self, path: Path, page_number: int) -> str: ...


class TesseractOcr:
    """Reads one page at a time. ``lock`` guards PyMuPDF, which is not thread-safe."""

    def __init__(self, data_dir: Path, lock) -> None:
        self.data_dir = data_dir
        self.lock = lock

    def available(self) -> bool:
        return all((self.data_dir / f"{name}.traineddata").is_file() for name in LANGUAGES)

    def read_page(self, path: Path, page_number: int) -> str:
        with self.lock, pymupdf.open(path, filetype="pdf") as document:
            page = document.load_page(page_number - 1)
            square_inches = page.rect.width * page.rect.height / 72**2
            dpi = min(DPI, int((MAX_PIXELS / max(square_inches, 1)) ** 0.5))
            textpage = page.get_textpage_ocr(
                language="+".join(LANGUAGES), dpi=dpi, full=True, tessdata=str(self.data_dir)
            )
            return spaced_text(page.get_text("rawdict", textpage=textpage))
