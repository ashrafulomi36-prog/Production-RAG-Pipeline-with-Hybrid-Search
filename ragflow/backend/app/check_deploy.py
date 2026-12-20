"""Check that this machine can run RAGFlow: ``python -m app.check_deploy``.

Run it on the server after ``python -m app.download_model`` (and optionally
``python -m app.download_ocr``). It loads the real models, runs them once, and
reports speed and memory, so an unsuitable CPU or a missing setting shows up
before any visitor does. Exit code 0 means every check passed.
"""

import os
import platform
import resource
import sys
import time

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from app.core.config import get_settings  # noqa: E402
from app.rag.extraction import PDF_LOCK  # noqa: E402
from app.rag.factory import build_embedder, build_reranker  # noqa: E402
from app.rag.ocr import TesseractOcr  # noqa: E402

FAILED: list[str] = []


def report(ok: bool, label: str, detail: str = "") -> None:
    print(f"[{'ok' if ok else 'FAIL'}] {label}{(' - ' + detail) if detail else ''}")
    if not ok:
        FAILED.append(label)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / ((sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5))


def peak_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return usage / (1024 * 1024) if sys.platform == "darwin" else usage / 1024


def main() -> int:
    settings = get_settings()
    print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, {os.cpu_count()} CPUs")
    try:
        import onnxruntime

        print(f"onnxruntime {onnxruntime.__version__}, providers {onnxruntime.get_available_providers()}")
    except ImportError:
        pass

    for name in ("data_dir", "upload_dir", "qdrant_path"):
        folder = getattr(settings, name)
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-test"
        try:
            probe.write_text("x")
            probe.unlink()
            report(True, f"{name} is writable", str(folder))
        except OSError as error:
            report(False, f"{name} is writable", str(error))

    report(bool(settings.auth_jwt_secret or settings.auth_jwks_url), "authentication is configured")
    report(bool(settings.groq_api_key), "GROQ_API_KEY is set")
    report(settings.environment == "production", "ENVIRONMENT=production", settings.environment)

    embedder = build_embedder(settings)
    if not embedder.available():
        report(False, "embedding model is installed", "run: python -m app.download_model")
    else:
        try:
            started = time.perf_counter()
            query = embedder.embed_query("How long are refunds accepted?")
            load = time.perf_counter() - started
            near = embedder.embed_passages(["Refunds are accepted within thirty days of purchase."])[0]
            far = embedder.embed_passages(["The stadium opens at six in the evening."])[0]
            report(cosine(query, near) > cosine(query, far), "embeddings rank a related passage higher", f"first call {load:.1f} s, {embedder.profile.model_file}")
            bn = embedder.embed_query("যন্ত্র শিখন কত প্রকার?")
            bn_near = embedder.embed_passages(["যন্ত্র শিখন প্রধানত তিন প্রকার।"])[0]
            bn_far = embedder.embed_passages(["আজ আকাশ পরিষ্কার ছিল।"])[0]
            report(cosine(bn, bn_near) > cosine(bn, bn_far), "Bengali embeddings rank a related passage higher")
        except Exception as error:  # a model file this CPU cannot run
            report(False, "embedding model runs", f"{type(error).__name__}: {error}")

    if settings.reranker_enabled:
        reranker = build_reranker(settings)
        if not reranker.available():
            report(False, "reranker is installed", "run: python -m app.download_model (or set RERANKER_ENABLED=false)")
        else:
            try:
                started = time.perf_counter()
                scores = reranker.score(
                    "How long are refunds accepted?",
                    ["Refunds are accepted within thirty days of purchase."] * 10
                    + ["The stadium opens at six in the evening."] * 10,
                )
                took = time.perf_counter() - started
                report(min(scores[:10]) > max(scores[10:]), "reranker puts the relevant passage first", f"20 passages in {took:.1f} s, {reranker.profile.model_file}")
            except Exception as error:
                report(False, "reranker runs", f"{type(error).__name__}: {error}")
    else:
        print("[--] reranker disabled")

    ocr = TesseractOcr(settings.tessdata_dir, PDF_LOCK)
    print(f"[{'ok' if ocr.available() else '--'}] OCR {'ready' if ocr.available() else 'not installed (optional): python -m app.download_ocr'}")

    print(f"peak memory so far: {peak_mb():.0f} MB")
    print("ALL CHECKS PASSED" if not FAILED else f"{len(FAILED)} CHECK(S) FAILED: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
