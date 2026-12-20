# Demo workspace

`/demo` is a public, read-only workspace. Visitors can preview four sample documents, search them and ask questions with no account. Limits apply per visitor and for everyone together (see [SECURITY.md](SECURITY.md)).

## Load the samples

```bash
python -m app.seed_demo            # adds missing ones; --replace reloads all
```

**On Vercel + Supabase** there is no terminal: sign in as the administrator (your user id in `ADMIN_USER_IDS`) and press **Load sample documents** on the dashboard. The OCR sample is repaired by your browser right after loading: keep the tab open until it says the demo is ready.

The running backend indexes them in the background. The page shows a green dot when a document is searchable. Samples are rebuilt from source with `python scripts/build_demo_docs.py --bengali-font NotoSansBengali.ttf`.

## The samples

| File | Shows | Notes |
| --- | --- | --- |
| `hybrid-retrieval-primer.pdf` (5 pages) | English facts, multi-passage questions, page questions | Page 5 is about limitations |
| `ai-introduction-bn.pdf` (3 pages) | Bengali retrieval and cross-language questions | Each page is an image with an invisible exact-Unicode text layer, because Bengali PDFs drawn with shaped glyphs lose their text on extraction |
| `retrieval-metrics.pdf` (2 pages) | Tables and formulas | **All numbers are invented and labelled illustrative** |
| `digital-safety-bn-ocr.pdf` (2 pages) | OCR repair of damaged Bengali text | Extraction is garbled on purpose. After OCR, expect mostly correct text with some mistakes (a real run read the body well but garbled the title) |

## Questions

Each sample has 5 to 7 questions in `backend/demo_docs/manifest.json` with the expected answer, including one **that the document cannot answer**, where the correct behaviour is to say so. Kinds: fact, multi-passage, page-specific, table/formula, Bengali, not-in-document.

**Status of these questions:** the documents, their text extraction and the OCR step were checked here. The questions themselves were **not yet run against the live embedding model and Groq**, because those were unavailable in the build environment. Run each once after deployment and fix the `expect` text or the wording of any that fail.

## What the UI distinguishes

- Answered, with numbered citations that open the cited page.
- "Not found in the documents" badge when the passages do not contain the answer.
- "Read by OCR, may contain errors" on citations from OCR-repaired documents.
- "Documents not searchable yet" when indexing has not finished.
- Hybrid-order notice when the reranker is off.
