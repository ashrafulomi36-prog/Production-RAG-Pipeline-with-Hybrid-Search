"""A predictable stand-in for the embedding model, so tests stay fast."""

import hashlib
import re

from app.rag.embeddings import ModelUnavailable
from app.rag.windows import TextTooLong

DIMENSIONS = 64
PRIVATE = "secret document text"  # must never reach logs


class FakeEmbedder:
    """Bag-of-words vectors: texts that share words score higher."""

    dimensions = DIMENSIONS

    token_limit = 100  # about one token per eight characters of each word

    def __init__(self, fingerprint: str = "fake-1") -> None:
        self.fingerprint = fingerprint
        self.installed = True
        self.failures = 0  # how many coming passage batches should fail
        self.passages: list[str] = []
        self.queries: list[str] = []
        self.on_batch = lambda: None  # lets a test act while a batch is embedded

    def available(self) -> bool:
        return self.installed

    def embed_passages(self, texts):
        if not self.installed:
            raise ModelUnavailable("The embedding model is not installed.")
        if self.failures:
            self.failures -= 1
            raise RuntimeError(PRIVATE)
        if not all(self.fits(text) for text in texts):
            raise TextTooLong("The text is longer than the model can read.")
        self.passages.extend(texts)
        self.on_batch()
        return [_vector(text) for text in texts]

    def embed_query(self, text):
        if not self.installed:
            raise ModelUnavailable("The embedding model is not installed.")
        self.queries.append(text)
        return _vector(text)

    def fits(self, passage):
        return sum((len(word) + 7) // 8 for word in passage.split()) <= self.token_limit


def _vector(text: str) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[0] = 0.1  # never all zero
    for word in re.findall(r"[^\W_]+", text.lower()):
        vector[1 + hashlib.sha256(word.encode()).digest()[0] % (DIMENSIONS - 1)] += 1.0
    length = sum(v * v for v in vector) ** 0.5
    return [v / length for v in vector]
