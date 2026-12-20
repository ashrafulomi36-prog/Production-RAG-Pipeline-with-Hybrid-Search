"""Cross-encoder reranking: the model reads the query and a passage together."""

import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.rag.windows import TextTooLong, split_windows


@dataclass(frozen=True)
class RerankerProfile:
    name: str
    repo: str
    revision: str
    model_file: str


# Apache-2.0 model, trained on MS MARCO data that is for non-commercial research.
# The quint8 AVX2 export runs on any recent x86 CPU.
MMARCO = RerankerProfile(
    name="mmarco-minilm-int8",
    repo="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    revision="1427fd652930e4ba29e8149678df786c240d8825",
    model_file="onnx/model_quint8_avx2.onnx",
)


class RerankerUnavailable(Exception):
    """The model files are not on disk or cannot be loaded."""


class Reranker(Protocol):
    def available(self) -> bool: ...
    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """One score per passage, higher is more relevant."""
        ...


class FastEmbedReranker:
    """ONNX model on the CPU, loaded on first use. Never downloads at run time."""

    def __init__(
        self,
        profile: RerankerProfile,
        cache_dir: Path,
        *,
        batch_size: int,
        threads: int,
        auto_download: bool = False,
    ) -> None:
        self.auto_download = auto_download
        self.profile = profile
        self.cache_dir = cache_dir
        self.batch_size = batch_size
        self.threads = threads
        self._model = None
        self._broken = False  # a failed load is not retried until restart
        self._lock = threading.Lock()

    def download(self) -> None:
        """Fetch the pinned files. Only the setup command calls this."""
        self._snapshot(local_only=False)

    def available(self) -> bool:
        if self._model is not None:
            return True
        if self._broken:
            return False
        try:
            return (self._snapshot(local_only=True) / self.profile.model_file).is_file()
        except RerankerUnavailable:
            if not self.auto_download:
                return False
        try:
            return (self._snapshot(local_only=False) / self.profile.model_file).is_file()
        except RerankerUnavailable:
            return False

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """A passage too long to read at once is scored by its best window."""
        model = self._load()
        tokenizer = model.model.tokenizer
        # Leave at least half of the model's input for the passage.
        if len(tokenizer.encode(query).ids) > tokenizer.truncation["max_length"] // 2:
            raise TextTooLong("The query is too long to rerank.")

        def fits(passage: str) -> bool:  # anything cut off "overflows"
            return not tokenizer.encode(query, passage).overflowing

        windows = [split_windows(passage, fits) for passage in passages]
        pairs = [(query, window) for group in windows for window in group]
        scores = iter(model.rerank_pairs(pairs, batch_size=self.batch_size))
        return [max(float(next(scores)) for _ in group) for group in windows]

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
            raise RerankerUnavailable("The reranking model is not installed.") from error

    def _load(self):
        with self._lock:
            if self._model is None:
                if not self.available():
                    raise RerankerUnavailable("The reranking model is not available.")
                try:
                    self._model = self._create()
                except Exception as error:
                    self._broken = True
                    raise RerankerUnavailable("The reranking model could not be loaded.") from error
            return self._model

    def _create(self):
        # Imported here: these libraries are slow to import and not always needed.
        from fastembed.common.model_description import ModelSource
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        registered = f"ragflow/{self.profile.name}"
        if registered not in {m["model"] for m in TextCrossEncoder.list_supported_models()}:
            TextCrossEncoder.add_custom_model(
                model=registered,
                sources=ModelSource(hf=self.profile.repo),
                model_file=self.profile.model_file,
            )
        return TextCrossEncoder(
            registered,
            specific_model_path=str(self._snapshot(local_only=True)),
            threads=self.threads,
        )
