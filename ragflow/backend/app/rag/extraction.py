"""Turn a stored file into text, page by page. OCR is separate: see app.rag.ocr."""

import threading
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.models.document import FileType
from app.rag.ocr import is_damaged

# PyMuPDF is not thread-safe and requests run in a thread pool.
PDF_LOCK = threading.Lock()
pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class ExtractionError(Exception):
    """The file cannot be turned into text. The message is shown to the user."""


@dataclass(frozen=True)
class PageText:
    text: str
    page_number: int | None  # 1-based for PDFs, None for text files


@dataclass(frozen=True)
class Extraction:
    pages: list[PageText]  # only pages that contain text
    page_count: int | None = None
    pages_without_text: int | None = None
    damaged_pages: tuple[int, ...] = ()  # PDF pages that OCR could repair


def extract(path: Path, file_type: FileType, *, max_pages: int, max_chars: int) -> Extraction:
    if file_type is FileType.PDF:
        with PDF_LOCK:
            return _extract_pdf(path, max_pages, max_chars)
    # No character cap: a text file cannot expand beyond its upload size.
    return _extract_text(path)


def _clean(text: str) -> str:
    return text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _extract_pdf(path: Path, max_pages: int, max_chars: int) -> Extraction:
    corrupted = "The PDF is corrupted or has no readable pages."
    try:
        document = pymupdf.open(path, filetype="pdf")
    except Exception as error:  # MuPDF raises several unrelated types
        raise ExtractionError(corrupted) from error

    with document:
        if document.needs_pass:
            raise ExtractionError("The PDF is password protected.")
        page_count = document.page_count
        if page_count == 0:
            raise ExtractionError(corrupted)
        if page_count > max_pages:
            raise ExtractionError(f"The PDF has {page_count} pages; the limit is {max_pages}.")

        pages: list[PageText] = []
        total_chars = 0
        for index in range(page_count):
            try:
                text = _clean(document.load_page(index).get_text("text"))
            except Exception as error:
                raise ExtractionError(f"Page {index + 1} of the PDF could not be read.") from error
            total_chars += len(text)
            if total_chars > max_chars:
                raise ExtractionError("The document contains too much text to process.")
            if text:
                pages.append(PageText(text, index + 1))

    if not pages:
        raise ExtractionError(
            "No extractable text was found. Scanned PDFs need OCR, which is not supported."
        )
    damaged = tuple(page.page_number for page in pages if is_damaged(page.text))
    return Extraction(pages, page_count, page_count - len(pages), damaged)


def _extract_text(path: Path) -> Extraction:
    try:
        text = _clean(path.read_bytes().decode("utf-8-sig"))
    except UnicodeDecodeError as error:
        raise ExtractionError("The file is not valid UTF-8 text.") from error
    if not text:
        raise ExtractionError("The file contains no text.")
    return Extraction([PageText(text, None)])
