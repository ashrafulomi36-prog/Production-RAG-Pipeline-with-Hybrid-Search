"""Setup command: ``python -m app.download_model``. Needs internet once."""

import os
import sys

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from app.core.config import get_settings  # noqa: E402
from app.rag.factory import build_embedder, build_reranker  # noqa: E402


def main() -> int:
    settings = get_settings()
    embedder = build_embedder(settings)
    print(f"Downloading {embedder.profile.repo} into {settings.model_dir} ...")
    embedder.download()
    size = len(embedder.embed_query("test"))
    print(f"Model ready ({size} dimensions).")
    if settings.reranker_enabled:
        reranker = build_reranker(settings)
        print(f"Downloading {reranker.profile.repo} ...")
        reranker.download()
        reranker.score("test", ["test"])
        print("Reranker ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
