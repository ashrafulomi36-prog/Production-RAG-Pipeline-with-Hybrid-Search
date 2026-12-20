"""Text embeddings. A *profile* pins everything that affects the vectors."""

import hashlib
import threading
from collections.abc import Sequence
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import Protocol

from app.rag.windows import TextTooLong

# Bump when the text sent to the model changes (app.rag.text or app.rag.windows),
# so documents are re-indexed.
TEXT_VERSION = 2


@dataclass(frozen=True)
class EmbeddingProfile:
    name: str
    repo: str
    revision: str
    model_file: str
    dimensions: int
    query_prefix: str
    passage_prefix: str

    @property
    def fingerprint(self) -> str:
        """Changes whenever vectors from the old settings stop being comparable."""
        digest = hashlib.sha256(repr((astuple(self), TEXT_VERSION)).encode()).hexdigest()
        return f"{self.name}-{digest[:8]}"


PROFILES = {
    profile.name: profile
    for profile in (
        EmbeddingProfile(
            name="e5-small-int8",
            repo="intfloat/multilingual-e5-small",
            revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
            model_file="onnx/model_qint8_avx512_vnni.onnx",
            dimensions=384,
            query_prefix="query: ",
            passage_prefix="passage: ",
        ),
    )
}


class ModelUnavailable(Exception):
    """The model files are not on disk or cannot be loaded."""


class Embedder(Protocol):
    fingerprint: str
    dimensions: int

    def available(self) -> bool: ...
    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
    def fits(self, passage: str) -> bool: ...


class FastEmbedEmbedder:
    """ONNX model on the CPU, loaded on first use. Never downloads at run time."""

    def __init__(
        self,
        profile: EmbeddingProfile,
        cache_dir: Path,
        *,
        batch_size: int,
        threads: int,
        auto_download: bool = False,
    ) -> None:
        self.auto_download = auto_download  # serverless: nothing is installed by hand
        self.profile = profile
        self.fingerprint = profile.fingerprint
        self.dimensions = profile.dimensions
        self.cache_dir = cache_dir
        self.batch_size = batch_size
        self.threads = threads
        self._model = None
        self._lock = threading.Lock()

    def download(self) -> None:
        """Fetch the pinned files. Only the setup command calls this."""
        self._snapshot(local_only=False)

    def available(self) -> bool:
        if self._model is not None:
            return True
        try:
            return (self._snapshot(local_only=True) / self.profile.model_file).is_file()
        except ModelUnavailable:
            if not self.auto_download:
                return False
        try:  # first use on a fresh machine: fetch the pinned files once
            return (self._snapshot(local_only=False) / self.profile.model_file).is_file()
        except ModelUnavailable:
            return False

    def fits(self, passage: str) -> bool:
        """Whether the model reads all of this passage."""
        return self._fits(self.profile.passage_prefix + passage)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed([self.profile.passage_prefix + text for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._embed([self.profile.query_prefix + text])[0]

    def _fits(self, text: str) -> bool:
        # The tokenizer is set to the model's limit; anything cut off "overflows".
        return not self._load().model.tokenizer.encode(text).overflowing

    def _embed(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        if not all(self._fits(text) for text in texts):  # never truncate silently
            raise TextTooLong("The text is longer than the model can read.")
        return [vector.tolist() for vector in model.embed(texts, batch_size=self.batch_size)]

    def _snapshot(self, *, local_only: bool) -> Path:
        from huggingface_hub import snapshot_download

        try:
            return Path(
                snapshot_download(
                    self.profile.repo,
                    revision=self.profile.revision,
                    cache_dir=self.cache_dir,
                    local_files_only=local_only,
                    allow_patterns=[
                        self.profile.model_file,
                        "config.json",
                        "tokenizer.json",
                        "tokenizer_config.json",
                        "special_tokens_map.json",
                    ],
                )
            )
        except Exception as error:
            raise ModelUnavailable("The embedding model is not installed.") from error

    def _load(self):
        with self._lock:
            if self._model is None:
                if not self.available():
                    raise ModelUnavailable("The embedding model is not installed.")
                try:
                    self._model = self._create()
                except Exception as error:
                    raise ModelUnavailable("The embedding model could not be loaded.") from error
            return self._model

    def _create(self):
        # Imported here: these libraries are slow to import and not always needed.
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        registered = f"ragflow/{self.profile.name}"
        if registered not in {m["model"] for m in TextEmbedding.list_supported_models()}:
            TextEmbedding.add_custom_model(
                model=registered,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=self.profile.repo),
                dim=self.profile.dimensions,
                model_file=self.profile.model_file,
            )
        return TextEmbedding(
            registered,
            specific_model_path=str(self._snapshot(local_only=True)),
            threads=self.threads,
        )
