# Known limitations

**Retrieval and answers**
- Fully scanned (image-only) PDFs are rejected. OCR only repairs PDFs whose Bengali text is damaged on extraction.
- OCR makes mistakes, mostly in titles, English words and formulas. Citations to OCR text are labelled.
- The reranker is an mMARCO cross-encoder. Do not assume it works equally well for Bengali, mixed-language or romanised Bengali ("Banglish") queries; those are reported, not guaranteed.
- Tables and formulas are flattened to text. Questions about one cell can fail.
- Chat is not streamed: citations are verified after the whole answer exists.
- A citation shows which passage the model used, not that it supports every word.

**Architecture**
- One backend process (embedded Qdrant, SQLite, in-memory BM25 index that grows with the corpus). Scaling out needs a Qdrant server and PostgreSQL.
- Rate limiting is per process and resets on restart.
- No migrations framework: new columns are added by a small startup step.

**Hosting (free tiers)**
- Supabase pauses idle free projects after a week; Vercel Hobby is for non-commercial use. See [DEPLOYMENT.md](DEPLOYMENT.md).
- **On Vercel OCR runs in the browser**, not on the server (Tesseract cannot be installed there): the person who uploaded the document presses **Read with OCR**, keeps the tab open while their device reads the pages (about a second each on a laptop, slower on a phone), and the text is sent back. A closed tab can carry on later. The first run downloads about 3 MB of engine and 2.5 MB of language data. The **reranker is off by default**, so results use hybrid order unless you set `RERANKER_ENABLED=true` (a second model to fetch, a slower question).
- **Cold starts.** The first request after a quiet period loads the function and, on a new instance, the embedding model: expect 10 to 30 seconds once.
- **Indexing needs an open tab.** The website drives it in steps; if you close the tab midway, it resumes when you open the workspace again. Large PDFs take several steps.
- Keyword search is rebuilt in memory on each function instance from the asker's own passages, so very large collections (many thousands of passages) slow searching down; vector search is exact.
- Rate limits that live in memory (per minute) are per function instance, so they are looser than on one server; the daily quotas are stored in the database and are exact.
- Model files are downloaded from Hugging Face on a new instance; if that is rate limited, set `HF_TOKEN`.
- This serverless setup was tested against a real PostgreSQL with pgvector and a fake of Supabase Storage, but **not yet deployed to Vercel** with a real Supabase project.

**Front end**
- The UI has type checks, lint and a production build, but **no automated browser tests**, and it has not been tested on real devices. Use [QA-CHECKLIST.md](QA-CHECKLIST.md).
- The PDF preview needs a modern browser; if it cannot draw a page the cited passage is still shown.
- Light and dark themes exist; high-contrast mode is untested.
- Chat history needs the SQL migration in Supabase; it is not saved in the public demo, and the sidebar has no cross-device live sync (reload to see chats made elsewhere).
- Answers are not streamed; the "thinking" steps on screen are an estimate of the real stages, and the quick letter-by-letter reveal of a new answer is only a visual effect.
