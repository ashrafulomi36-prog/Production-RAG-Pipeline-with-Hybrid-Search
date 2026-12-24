# Architecture

## Separation

```
Browser ──> Next.js on Vercel (UI only)
   │  └── sign in / sign up ──> Supabase Auth ──> signed JWT
   │
   └── HTTPS + Authorization: Bearer <JWT> ──> FastAPI (a Vercel function) ──> services ──> rag pipeline
                                                           │              │
                                                      SQLite        embedding model,
                                                  (PostgreSQL ready) Qdrant, Groq
```

The browser calls the API directly, restricted by CORS. The frontend holds no
secrets: provider keys, the JWT secret and database URLs exist only in the backend.
The API verifies every token itself and derives the user from the verified `sub`
claim; see [docs/SECURITY.md](docs/SECURITY.md).

## Multi-user model

- `documents.owner_id` records who uploaded a file. Every service and repository
  query that returns documents is scoped by it, so another user's document answers
  like a missing one (404).
- Search and chat resolve the caller's document ids on the server
  (`services/workspace.py`) and pass only those to the retrievers, whose own
  "empty list means all" behaviour is therefore never reachable by a client.
- The **demo workspace** is the same code with a reserved owner id
  (`DEMO_OWNER_ID`) behind public, read-only, rate-limited `/api/demo/*` routes.
  Tokens carrying that id are rejected.
- Quotas (`usage_counters`) and a per-minute limiter protect Groq and the CPU.
- Schema upgrades for older databases run at startup (`db/migrate.py`);
  `python -m app.claim_legacy <user id>` assigns pre-auth documents to one user.

## Modules

### Backend (`backend/app`)

| Path | Responsibility | May depend on |
| --- | --- | --- |
| `main.py` | Build the app: database, storage, middleware, routers | everything below |
| `api/` | HTTP only: parse requests, call a service, shape responses and errors | services, models, core |
| `services/` | Upload validation, file storage, document lifecycle, indexing, search | repositories, db, rag, models, core |
| `repositories/` | Database queries | db, models, rag types |
| `db/` | SQLAlchemy engine and tables | nothing internal |
| `rag/` | Extraction, chunking, embeddings, vector store, retrieval; later generation | models, core (in `factory.py`) |
| `models/` | Pydantic schemas and shared enums | nothing internal |
| `core/` | Configuration, logging, errors, middleware, token verification (`auth.py`), rate limiting | nothing internal |

`rag/` must not import FastAPI or `api/`, so it can be evaluated on its own.

### Frontend (`frontend/src`)

| Path | Responsibility |
| --- | --- |
| `app/` | Routes: landing (`/`), `login`, `register`, public `demo`, and the signed-in `(workspace)` group: dashboard, documents, chat, search, pipeline |
| `components/landing/` | Hero graphic, pipeline and hybrid-retrieval visualisations, citation example |
| `components/workspace/` | Workspace provider (documents, API mode, source drawer), scope picker |
| `components/chat/`, `components/search/` | Chat with citation buttons; search results with technical details |
| `components/pdf/` | One-page PDF viewer (pdf.js), loaded only when a source is opened |
| `components/documents/`, `components/dashboard/` | Upload, list, index/OCR progress; dashboard widgets |
| `components/auth/`, `components/layout/` | Sign-in form; shell, navigation, theme toggle, route guard |
| `components/ui/` | shadcn/ui components |
| `lib/` | API client, Supabase client and auth context, configuration |

`lib/api.ts` offers the same `WorkspaceApi` interface for the signed-in workspace
and the public demo, so chat, search and the source viewer are shared. The route
guard is a convenience; the backend enforces access.

3D was deliberately not used: the hero is a light SVG and the visualisations use
CSS and Motion, with reduced-motion support, so no WebGL bundle is loaded.

`lib/api.ts` is the only place that calls the backend. Its types mirror the
Pydantic models and are kept in step by hand for now.

## Document ingestion (built)

```
POST /api/documents
  -> guard: origin and body size
  -> name, extension and MIME type checks
  -> stream to <id>.part with a size limit -> content check (PDF header / UTF-8)
  -> insert row (processing) -> rename to <id>.<ext>
  -> extract page by page -> chunk -> save chunks, mark ready
                             (extraction error: mark failed, keep the reason)
```

Processing happens inside the upload request. A rejected upload leaves no file or
row. A file that passes the checks but cannot be read is kept as `failed`.

### API

| Method and path | Success | Errors |
| --- | --- | --- |
| `POST /api/documents` (multipart field `file`) | 201, document with status `ready` or `failed` | 400, 403, 413, 415, 422 |
| `GET /api/documents?limit=&offset=` | 200, `items`, `total`, `max_upload_bytes` | 422 |
| `GET /api/documents/{id}` | 200, document with `chunk_count` | 404, 422 |
| `DELETE /api/documents/{id}` | 204 | 403, 404, 409, 422 |

Every error is `{"error": {"code": "...", "message": "..."}}`. The one exception
is a disallowed `Host` header, which gets a plain-text 400.

### Database

`documents`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID, primary key | |
| `original_filename` | string(255) | display only, never used as a path |
| `stored_filename` | string(64), unique | `<id>.<ext>`, not returned by the API |
| `file_type` | string(8) | `pdf`, `txt`, `md` |
| `file_size` | big integer | bytes |
| `status` | string(16) | `processing`, `ready`, `failed` |
| `uploaded_at` | timestamp, UTC, indexed | |
| `page_count` | integer, null | PDFs only |
| `pages_without_text` | integer, null | PDFs only, for partly scanned files |
| `error_message` | string(500), null | why extraction failed |

`document_chunks`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | integer, primary key | |
| `document_id` | UUID, foreign key, cascade delete | unique with `chunk_index` |
| `chunk_index` | integer | from 0 |
| `text` | text | |
| `page_start`, `page_end` | integer, null | 1-based PDF pages the chunk touches |
| `char_start`, `char_end` | integer | offsets into the pages joined by a blank line |

### Chunking

Chunks are measured in characters (default 1000, overlap 150) and prefer to end
at a paragraph, line, sentence or space. They may cross page breaks, so each
records its first and last page.

### Upload safety

- Server-generated file names, stored outside the frontend and never served back.
- Extension, MIME type, size and content are all checked on the server.
- Foreign `Origin` headers cannot upload or delete; unknown `Host` headers are refused.
- PDF parsing is serialised because PyMuPDF is not thread-safe.

There is no authentication yet, so run the API on localhost only.

## Indexing and retrieval (built)

```
ready document -> document_index row (pending)
  -> one worker thread: batch of chunks -> normalise (NFC, PDF repair)
     -> split into windows that fit the model
     -> "passage: " + window -> embed -> upsert to Qdrant -> save progress

query ─┬─> NFC -> "query: " + text -> embed -> Qdrant nearest ──┐
       └─> words -> BM25 over an in-memory index ──────────────┴─> RRF
      -> read text and references from SQLite -> rerank the best 20 -> top_k
```

**Windows.** The model reads at most 512 tokens, and a 1,000-character chunk can
be longer (badly extracted Bangla especially). Such a chunk gets several vectors,
each for an overlapping window measured with the model's own tokenizer
(`rag/windows.py`). Stored chunks and page references do not change, search
returns each chunk once with its best window's score, and the embedder raises an
error rather than cut text off. A query over the limit is rejected with 422.

SQLite is the source of truth; Qdrant holds only vectors, document ids and chunk
and window numbers, and can be rebuilt. The queue is the database, so work survives restarts.

- **Duplicates:** each window has a fixed vector id, so indexing again overwrites.
- **Failures:** a document is retried three times, then marked `failed` with a
  Retry button. A missing model or unavailable store does not use up retries.
- **Deletion:** the document's rows are removed at once and a `vector_cleanup`
  note is left for the worker, which does all vector writes. Search skips
  anything no longer in SQLite.
- **Startup:** interrupted and never-indexed documents are queued, as are those
  indexed with another model or missing vectors.
- **New model or text version:** documents are re-indexed into a new collection.
  A document's old vectors are removed only after all its new ones are stored.
  Search uses the new collection, so a document is not searchable until then.

`Retriever` (`rag/retrieval.py`) and `VectorStore` (`rag/vector_store.py`) are the
seams between the search stages; `Reranker` (`rag/reranking.py`) is the last one.

| Method and path | Success | Errors |
| --- | --- | --- |
| `POST /api/search` (`query`, `top_k` 1-20, `document_ids`) | 200, `results`, `model`, `unindexed_documents`, `reranked` | 403, 422, 503 |
| `POST /api/documents/{id}/index` | 202, document | 403, 404, 409, 422 |
| `POST /api/index/rebuild` | 202, `queued` | 403 |
| `GET /api/index/status` | 200, model, store, counts, problem | |

Document responses carry an `index` object (status, progress, error), or `null` if no text was extracted. Queries and text are not logged.

| Table | Columns |
| --- | --- |
| `document_index` | `document_id`, `status`, `model`, `indexed_chunks`, `total_chunks`, `truncated_chunks` (unused), `attempts`, `error_message`, `available_at` |
| `vector_cleanup` | `document_id`, `requested_at` |

### Hybrid search

- **Keyword ranking** (`rag/keyword.py`): BM25 over an inverted index held in
  memory and built from SQLite on the first search. It covers documents shown as
  Searchable; only new ones are read on later searches. Words keep Bangla vowel
  signs, scripts written together are split, Bangla digits equal ASCII digits,
  and very common words are ignored. It is rebuilt after a restart.
- **Fusion** (`rag/fusion.py`): each ranking gives a chunk `1 / (60 + rank)`,
  and the sums decide the order. Only ranks are used, because cosine and BM25
  scales differ. A chunk is identified by document id and chunk index, so it
  appears once. Each ranking is read 50 deep.
- **Response:** `score` is the fused score. `similarity` (cosine) and
  `keyword_score` (BM25) are `null` when that side did not return the chunk.

### Reranking

- **Model:** `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, pinned revision, its
  8-bit AVX2 ONNX export. It reads the query and one passage together, so it is
  more precise than comparing vectors, and much slower.
- **Flow:** the best `RERANK_CANDIDATES` (20) hybrid results, never fewer than
  `top_k`, are scored and re-sorted, then cut to `top_k`. Citations and the other
  scores are unchanged.
- **Long passages:** a query and passage over 512 tokens are scored in
  overlapping windows, and the best window counts. Nothing is cut off.
- **Fallback:** if the reranker is off, not installed, fails, or the query is
  longer than half its input, results keep the hybrid order and the response says
  `reranked: false`. A model that fails to load is not retried until restart.
- **Response:** `rerank_score` is the model's raw output (`null` if not
  reranked). `score` is still the RRF score, so it is not in order when
  `reranked` is true.

### Answering (built)

```
question -> the search above (top 5) -> numbered sources -> Groq -> check citations
```

| Method and path | Success | Errors |
| --- | --- | --- |
| `POST /api/chat` (`question`, `document_ids`) | 200, `answered`, `answer`, `citations`, `model`, `reranked`, `unindexed_documents` | 403, 422, 429, 502, 503 |

- **Named pages** (`rag/pages.py`): if the question names a page, its chunks are
  read from SQLite instead of searching. Chunks may span pages (inner page
  boundaries are not stored), so those wholly on a named page are chosen first,
  each document takes turns for the space, and every passage is sent with its
  page range. The response adds `pages` and `notice`.
- **Formulas** (`rag/formulas.py`): for sources on OCR'd pages, asymptotic
  expressions are read from the stored PDF's text layer when the question is
  answered, superscripts written `^` and subscripts `_`. A source gets one, listed
  under its page in `pdf_formulas`, only if its text has a garbled expression with
  the same variables and logarithms (or, with no letter left, the same length and
  digits); nothing is stored or re-indexed. A complexity question that names
  no page, over passages with two or more expressions, gets a `notice` set by the
  backend rather than relying on the model.
- **Client** (`rag/generation.py`): one `httpx` call with low reasoning effort and
  a strict JSON schema, `{found, answer, sources}`. Provider errors become fixed messages;
  the key, prompt and response body are never logged.
- **Neighbours:** the chunks just before and after the two best results come next,
  ahead of the other results. Search and ranking are unchanged.
- **Context** (`services/chat.py`): whole passages, best first, until an estimated
  4,500 tokens. Sources travel as JSON, so document text cannot break out, and the
  instructions say to treat it as data. That lowers the risk of prompt injection
  but cannot remove it.
- **Citations:** the model writes only source numbers, in the text and in `sources`. Filename and pages come
  from SQLite. Unknown numbers are removed.
- **Not found:** no passages (the model is not called), `found: false`, or no
  valid number. No score threshold is used: reranker scores are not calibrated.

### OCR for damaged pages (built)

- **Detection** (`rag/ocr.py`): a Bengali vowel sign or hasanta with no Bengali
  letter before it cannot occur in correct text. A page with at least 2, making
  up 0.5% of its Bengali characters, is flagged. Extraction is unchanged.
- **Engine:** Tesseract as built into PyMuPDF, `ben+eng` at 300 dpi, language
  data in `DATA_DIR/tessdata`. It drops most spaces between Bengali words, so
  they are rebuilt from the letter positions.
- **Job** (`services/ocr.py`, table `ocr_jobs`): offered at upload, run on
  request by the index worker when no indexing waits. Deletions are handled
  between pages; an interrupted job starts again.
- **Result:** flagged pages are replaced, page numbers kept, the document is
  chunked again, its old vectors and keyword entries are removed and it is
  indexed again.

| Method and path | Success | Errors |
| --- | --- | --- |
| `POST /api/documents/{id}/ocr` | 202, document | 403, 404, 409, 422, 503 |

Document responses carry an `ocr` object, or `null` if no page was flagged.

## RAG architecture

Ingestion:

```
upload -> parse -> chunk -> embed -> Qdrant        (built)
                      └──> BM25 index              (built)
          document and chunk metadata -> PostgreSQL
```

Query:

```
question ─┬─> dense search (Qdrant) ─┐
          └─> keyword search (BM25) ─┴─> RRF fusion -> cross-encoder rerank
                        -> prompt with numbered sources -> Groq
                        -> answer + citations                                  (all built)
```

Each stage should sit behind a small interface so it can be swapped or measured
separately. Chunks need to keep document id, page and position from the start,
because citations depend on them.

## Constraints: CPU only, 16 GB RAM

- Use small embedding and reranking models, loaded once and lazily.
- Embed in small batches, outside the request cycle.
- Rerank only a short candidate list.
- Run generation on Groq, not locally.
- Qdrant (embedded) and local files remain for development; on Vercel the same code runs on Postgres + pgvector and Supabase Storage.
