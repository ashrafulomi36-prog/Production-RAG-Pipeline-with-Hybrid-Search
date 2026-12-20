"""Split a passage that is too long for the model into overlapping windows.

Works on the copy that is sent to the model; stored chunks are not touched.
"""

import unicodedata
from collections.abc import Callable

from app.rag.chunking import break_point, overlap_start

OVERLAP_PERCENT = 15
_JOINERS = "\u200c\u200d"
# The next letter belongs to the same character after a virama or zero-width joiner.
_JOINS_NEXT = "\u09cd\u200d"


class TextTooLong(ValueError):
    """The model would have to cut this text off."""


def split_windows(text: str, fits: Callable[[str], bool]) -> list[str]:
    """Return windows that each satisfy ``fits`` and together cover ``text``.

    ``fits`` measures with the model's tokenizer; no character size is assumed.
    """
    if fits(text):
        return [text]
    windows: list[str] = []
    start, length = 0, len(text)
    while start < length:
        end = _window_end(text, start, fits)
        window = text[start:end].strip()
        if window:
            windows.append(window)
        if end >= length:
            break
        overlap = (end - start) * OVERLAP_PERCENT // 100
        following = max(overlap_start(text, end, overlap), start + 1)
        start = _character_start(text, following, start + 1)
    return windows


def _window_end(text: str, start: int, fits: Callable[[str], bool]) -> int:
    limit = len(text)
    while True:
        end = _longest_fit(text, start, limit, fits)
        if end == len(text):
            return end
        cut = break_point(text, start + (end - start) // 2, end)
        cut = _character_start(text, cut, start + 1)  # matters without a space nearby
        if fits(text[start:cut].strip()):
            return cut
        limit = cut - 1  # token counts are not strictly monotonic: try shorter


def _character_start(text: str, position: int, floor: int) -> int:
    """Move back so a letter keeps its vowel signs and conjuncts.

    Returns ``position`` unchanged if there is no such place down to ``floor``.
    """
    safe = position
    while safe > floor and _splits_character(text, safe):
        safe -= 1
    return position if _splits_character(text, safe) else safe


def _splits_character(text: str, position: int) -> bool:
    return (
        unicodedata.category(text[position]).startswith("M")
        or text[position] in _JOINERS
        or text[position - 1] in _JOINS_NEXT
    )


def _longest_fit(text: str, start: int, limit: int, fits: Callable[[str], bool]) -> int:
    """Binary search for the furthest end that fits."""
    low, high = start, limit
    while low < high:
        middle = (low + high + 1) // 2
        if fits(text[start:middle].strip()):
            low = middle
        else:
            high = middle - 1
    if low == start:
        raise TextTooLong("A single character is longer than the model can read.")
    return low
