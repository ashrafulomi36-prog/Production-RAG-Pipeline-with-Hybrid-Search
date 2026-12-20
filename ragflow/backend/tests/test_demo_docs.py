"""The sample documents shipped for the demo stay valid and keep demonstrating what they claim."""

import json
from pathlib import Path

from app.rag.extraction import extract
from app.services.validation import FileType

DEMO = Path(__file__).resolve().parents[1] / "demo_docs"
MANIFEST = json.loads((DEMO / "manifest.json").read_text(encoding="utf-8"))
ENTRIES = {entry["file"]: entry for entry in MANIFEST["documents"]}


def read(name: str):
    return extract(DEMO / name, FileType.PDF, max_pages=100, max_chars=1_000_000)


def test_every_manifest_file_exists_and_has_good_questions():
    assert len(ENTRIES) >= 3
    for name, entry in ENTRIES.items():
        assert (DEMO / name).is_file()
        questions = entry["questions"]
        assert 5 <= len(questions) <= 8, name
        assert any(q["kind"] == "absent" for q in questions), f"{name} needs an unanswerable question"
        assert all(q["text"].strip() and q["expect"].strip() for q in questions)
    assert not {p.name for p in DEMO.glob("*.pdf")} - set(ENTRIES)  # nothing unlisted


def test_english_samples_have_real_text_on_every_page():
    primer = read("hybrid-retrieval-primer.pdf")
    assert primer.page_count == 5 and primer.pages_without_text == 0
    assert "limitations" in primer.pages[4].text.lower()  # the page-specific question
    assert "60" in " ".join(p.text for p in primer.pages)
    metrics = read("retrieval-metrics.pdf")
    text = " ".join(p.text for p in metrics.pages)
    for needle in ("0.74", "0.77", "Hybrid + rerank", "Recall@k"):
        assert needle in text


def test_bengali_sample_keeps_exact_unicode_text():
    sample = read("ai-introduction-bn.pdf")
    assert sample.page_count == 3 and not sample.damaged_pages
    text = " ".join(" ".join(page.text.split()) for page in sample.pages)
    assert "যন্ত্র শিখন প্রধানত তিন প্রকার" in text
    assert "ব্যক্তিগত তথ্যের সুরক্ষা" in " ".join(sample.pages[2].text.split())


def test_ocr_sample_is_flagged_for_repair():
    sample = read("digital-safety-bn-ocr.pdf")
    assert sample.damaged_pages == (1, 2)
    assert ENTRIES["digital-safety-bn-ocr.pdf"]["ocr"] is True


def test_invented_numbers_are_labelled_as_illustrative():
    text = " ".join(p.text for p in read("retrieval-metrics.pdf").pages).lower()
    assert "illustrative" in text


def test_model_file_overrides_change_the_index_fingerprint():
    from app.core.config import Settings
    from app.rag.factory import build_embedder, build_reranker

    plain = build_embedder(Settings(_env_file=None))
    custom = build_embedder(Settings(_env_file=None, embedding_model_file="onnx/other.onnx"))
    assert custom.profile.model_file == "onnx/other.onnx"
    assert custom.profile.fingerprint != plain.profile.fingerprint  # documents get indexed again
    ranked = build_reranker(Settings(_env_file=None, reranker_model_file="onnx/other.onnx"))
    assert ranked.profile.model_file == "onnx/other.onnx"
