"""Keyword (BM25) retrieval over an in-memory inverted index.

The index is a cache built from the stored chunks: it is never saved, and it is
brought up to date by ``sync`` before searching.
"""

import math
import re
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from functools import lru_cache
from uuid import UUID

from app.rag.text import normalize
from app.rag.vector_store import Hit

K1 = 1.5  # how quickly repeating a word stops adding to the score
B = 0.75  # how strongly long chunks are discounted

_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_JOINERS = str.maketrans("", "", "\u200c\u200d")
# Bangla and other scripts are separate words even when written together.
_WORDS = re.compile("[\u0980-\u09ff]+|[^\\s\u0980-\u09ff]+")
# Words so common that matching them says nothing about a passage.
_STOPWORDS = frozenset(
    normalize(
        "a an and are as at be by can did do does for from had has have how i if in is it "
        "its me my of on or our so that the their them there these they this to was we "
        "were what when where which who why will with you your "
        "অথবা আছে আমার আমি আর এ এই একটি এবং ও ওই করতে করব করা করে কি কী কে কোন "
        "টা টি তা তাই থেকে না বা যে যদি সে হবে হয় হলে"
    ).split()
)


@lru_cache(maxsize=4096)
def _is_word_character(char: str) -> bool:
    # Letters, numbers and marks. ``\w`` leaves out Bangla vowel signs.
    return unicodedata.category(char)[0] in "LMN"


def tokenize(text: str) -> list[str]:
    text = normalize(text).casefold().translate(_JOINERS).translate(_DIGITS)
    cleaned = "".join(char if _is_word_character(char) else " " for char in text)
    return [word for word in _WORDS.findall(cleaned) if word not in _STOPWORDS]


Key = tuple[UUID, int]  # document id, chunk index


class KeywordIndex:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._postings: dict[str, dict[Key, int]] = {}
        self._lengths: dict[Key, int] = {}
        self._documents: dict[UUID, list[tuple[Key, Iterable[str]]]] = {}

    def sync(
        self, document_ids: Iterable[UUID], load: Callable[[UUID], Sequence[tuple[int, str]]]
    ) -> None:
        """Hold exactly these documents. ``load`` returns (chunk index, text) pairs.

        Only ids not held yet are read. Call ``discard`` if a document's chunks change.
        """
        wanted = set(document_ids)
        with self._lock:
            for document_id in set(self._documents) - wanted:
                self._remove(document_id)
            for document_id in wanted - set(self._documents):
                self._add(document_id, load(document_id))

    def discard(self, document_id: UUID) -> None:
        """Forget a document whose chunks changed; the next ``sync`` reads it again."""
        with self._lock:
            if document_id in self._documents:
                self._remove(document_id)

    def search(
        self, query: str, limit: int, document_ids: Sequence[UUID] | None = None
    ) -> list[Hit]:
        """Chunks sharing at least one word with the query, best first."""
        allowed = set(document_ids) if document_ids else None
        scores: dict[Key, float] = {}
        with self._lock:
            total = len(self._lengths)
            if not total:
                return []
            average = sum(self._lengths.values()) / total or 1
            for word in dict.fromkeys(tokenize(query)):
                found = self._postings.get(word, {})
                rarity = math.log(1 + (total - len(found) + 0.5) / (len(found) + 0.5))
                for key, count in found.items():
                    if allowed is not None and key[0] not in allowed:
                        continue
                    norm = K1 * (1 - B + B * self._lengths[key] / average)
                    scores[key] = scores.get(key, 0.0) + rarity * count * (K1 + 1) / (count + norm)
        best = sorted(scores.items(), key=lambda item: (-item[1], str(item[0][0]), item[0][1]))
        return [Hit(document_id, index, score) for (document_id, index), score in best[:limit]]

    def _add(self, document_id: UUID, chunks: Sequence[tuple[int, str]]) -> None:
        added = []
        for index, text in chunks:
            key = (document_id, index)
            counts = Counter(tokenize(text))
            for word, count in counts.items():
                self._postings.setdefault(word, {})[key] = count
            self._lengths[key] = sum(counts.values())
            added.append((key, tuple(counts)))
        self._documents[document_id] = added

    def _remove(self, document_id: UUID) -> None:
        for key, words in self._documents.pop(document_id):
            del self._lengths[key]
            for word in words:
                found = self._postings[word]
                del found[key]
                if not found:
                    del self._postings[word]
