# Development

Setup and run commands are in [README.md](README.md).

## Tools

- Node.js 20.9 or newer, npm
- Python 3.12 or 3.13
- Git
- Docker (optional: only for the extra local services in infrastructure/docker-compose.yml)

## Dependencies

- Backend: exact pins in `backend/requirements.txt` (runtime) and
  `requirements-dev.txt` (tests). Always install into `backend/.venv`.
- Frontend: `frontend/package-lock.json` is committed. Use `npm ci` for a clean,
  reproducible install.
- Add UI components with `npx shadcn@latest add <name>`.

## Checks

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest

cd ..\frontend
npm run typecheck
npm run lint
npm run build
```

Retrieval quality with the real models (needs both downloaded, about 3 minutes):

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -m model -s
```

English-to-English and Bangla-to-Bangla must put the right passage in the top 3
for 90% of queries, with dense, hybrid and reranked search. Cross-language, mixed
and Banglish cases are only reported, as are first-place figures for each method.
The set is small (16 topics), so treat it as a smoke test, not a benchmark.

## Sign-in during development

The workspace needs a Supabase project (free): copy `frontend/.env.example` to
`frontend/.env.local` and fill the URL and anon key, and put the project's JWT
secret in `.env` as `AUTH_JWT_SECRET`. Without them the workspace pages show
"Sign-in is not set up", while `/demo` and the landing page still work. Seed the
demo with `python -m app.seed_demo`. Backend tests sign their own tokens and need
no Supabase.

Security and demo tests: `tests/test_auth.py`, `tests/test_demo.py`,
`tests/test_demo_docs.py`. Check a machine's models with `python -m app.check_deploy`. Serverless mode (`SERVERLESS=true`) is covered by `tests/test_serverless.py`, which needs `pip install pgserver psycopg2-binary`.

## Chat history

Run `supabase/migrations/20261217000000_chat_history.sql` once in the Supabase SQL editor ([docs/CHAT-HISTORY.md](docs/CHAT-HISTORY.md)).
Frontend unit tests: `npm test` (pure helpers). `npm run dev` and `npm run build` first copy the OCR engine from `node_modules` into `public/ocr` (`scripts/copy-ocr-assets.mjs`); the Bengali and English language data in `public/ocr/lang` is committed (Tesseract `tessdata_fast` 4.1.0, Apache-2.0, checksums as in `backend/app/download_ocr.py`). The row-level-security test needs `pip install pgserver psycopg2-binary`
and is skipped otherwise.

## Chat

The default tests use a fake model: no key, network or quota. To try the real
one (needs `GROQ_API_KEY`; 4 requests; sends only made-up text):

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -m llm -s
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Needed for chat only |
| `LLM_MODEL` | `openai/gpt-oss-120b` | A Groq model with strict structured output |
| `CHAT_TOP_K` | 5 | Passages retrieved for an answer (1 to 10) |

## OCR

The default tests use a fake engine. `pytest -m model` also reads a generated
Bengali page with the real one, after `python -m app.download_ocr`.

## Ingestion settings

Set in `.env`; defaults are shown in `.env.example`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `MAX_UPLOAD_MB` | 10 | Largest file accepted (1 to 100) |
| `MAX_PDF_PAGES` | 1000 | Longer PDFs are marked failed |
| `CHUNK_SIZE` | 1000 | Characters per chunk |
| `CHUNK_OVERLAP` | 150 | Must be less than half the chunk size |
| `DATA_DIR` | `backend/data` | Uploads and the SQLite file |
| `DATABASE_URL` | SQLite in `DATA_DIR` | Any SQLAlchemy URL |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Host names the API answers to |

Chunk settings apply to new uploads only. Chunks longer than the model reads are
split into windows while indexing, so no setting can cause text to be cut off.

## Indexing settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `EMBEDDING_PROFILE` | `e5-small-int8` | Model and text settings (`app/rag/embeddings.py`) |
| `EMBEDDING_BATCH_SIZE` | 4 | Chunks embedded at a time |
| `EMBEDDING_THREADS` | 2 | CPU threads for the model |
| `INDEXING_WORKER` | `true` | Run the background indexer |
| `QDRANT_URL`, `QDRANT_API_KEY` | empty | Use a Qdrant server instead of embedded mode |
| `RERANKER_ENABLED` | `true` | Rerank search results (about 4 s and 400 MB) |
| `RERANK_CANDIDATES` | 20 | Hybrid results the reranker reads (1 to 50); time grows with it |

The reranker shares `EMBEDDING_BATCH_SIZE` and `EMBEDDING_THREADS`. After
installing or repairing it, run `python -m app.download_model` and restart.

Changing the profile re-indexes every document into a new collection.

### Qdrant: embedded mode

By default Qdrant runs inside the backend and stores its data in
`backend/data/qdrant/`. This is for **single-process local use**: only one
process can open the folder, so run one backend. Qdrant warns that embedded mode
is not meant for more than 20,000 points (here, one or more per chunk). The folder can be
deleted while the backend is stopped; it is rebuilt from SQLite at the next start.

`QDRANT_URL` switches to a server. That path has not been run against a real
server.

### Database notes

Missing tables are created at startup, so upgrading from Phase 2 keeps your
data. There are no migrations yet, so after an existing table definition changes, stop the backend and delete `backend/data/` (this also
deletes your uploads). Add Alembic before keeping data you care about.

For PostgreSQL, install a driver (`pip install "psycopg[binary]"`) and set
`DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/ragflow`. This
path has not been tested.

Run a single backend process: startup treats unfinished work as interrupted.

## Configuration

Copy `.env.example` to `.env` in the repository root to override backend
defaults. Real environment variables take priority over the file.

To point the frontend at another API address, copy `frontend/.env.example` to
`frontend/.env.local`. `NEXT_PUBLIC_*` values are visible to anyone using the
site, so never put a secret there.

## Production

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): GitHub, Vercel and Supabase only. Local development keeps using SQLite, embedded Qdrant and local files; set `VECTOR_BACKEND=pgvector` and `DATABASE_URL` to try Postgres locally.

## Optional services

Set `POSTGRES_PASSWORD` in `.env`, then from the repository root:

```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
docker compose --env-file .env -f infrastructure/docker-compose.yml down
```

Docker Desktop on Windows uses a few GB of RAM; stop it when you are not using it.
The Qdrant service has no API key and listens on localhost only.

## Next.js note

This project uses Next.js 16 with Cache Components enabled, which differs from
older versions. The matching docs are in `frontend/node_modules/next/dist/docs/`.
