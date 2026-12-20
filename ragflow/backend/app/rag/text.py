"""Text preparation for the embedding model.

The stored chunk text is never changed. These functions only build the copy that
is sent to the model.
"""

import re
import unicodedata

# Damage seen when PyMuPDF reads Bangla PDFs printed by Chromium: a space appears
# inside a reph (RA + VIRAMA, space, consonant). Correct Bangla never has it.
#
# A second problem, a doubled vowel sign AA (U+09BE), is deliberately not
# repaired: removing it lowered English-to-Bangla ranking in our retrieval check.
_PDF_REPAIRS = (
    (re.compile("(?<=\u09b0\u09cd) (?=[\u0995-\u09b9\u09dc-\u09df])"), ""),
)


def normalize(text: str) -> str:
    """Canonical Unicode form, so visually identical Bangla compares equal."""
    return unicodedata.normalize("NFC", text)


def embedding_text(text: str, *, from_pdf: bool) -> str:
    text = normalize(text)
    if from_pdf:
        for pattern, replacement in _PDF_REPAIRS:
            text = pattern.sub(replacement, text)
    return text
