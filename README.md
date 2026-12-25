<div align="center">

# RAGFlow

**Ask your documents. Get cited answers.**

Upload PDFs, text and Markdown, search them by meaning *and* exact words, and see the page every answer came from. Works in English and Bengali.

[Live demo](#live-demo) · [Architecture](ARCHITECTURE.md) · [Deployment](docs/DEPLOYMENT.md) · [Security](docs/SECURITY.md) · [Limitations](docs/LIMITATIONS.md)

</div>

## Live demo

**Not deployed yet.** A public demo (`/demo`, no account needed) is built in; the link will be added here after the checklist in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#verify-before-you-share-the-link) passes. Until then, run it locally (below).

## Screenshots

*Screenshots are added after the first deployment; see [docs/screenshots](docs/screenshots).*

## What it does

| | |
| --- | --- |
| **Hybrid search** | Dense vectors (multilingual-e5-small) and BM25 with Bengali-aware tokens, merged by Reciprocal Rank Fusion, then re-scored by a cross-encoder |
| **Grounded answers** | Groq `openai/gpt-oss-120b` may use only the retrieved passages, or says it cannot answer |
| **Page citations** | Numbered sources open the original PDF at the cited page, with the passage shown |
| **Bengali + OCR** | Bengali tokenization; damaged Bengali PDF pages are re-read with Tesseract, on the server locally and **in your browser** (WebAssembly) on Vercel |
| **Chat history** | Saved per user in Supabase with a ChatGPT-style sidebar: pinned and recent chats, View all, rename, pin, delete, and Ctrl/Cmd+K search |
| **Side-by-side evidence** | Click a citation (or hover it for a preview) and the original page opens next to the answer |
| **Private by default** | Sign-in, per-user documents and search, rate limits and quotas |
| **Recruiter demo** | Read-only sample workspace with four documents and ready-made questions, no sign-up |
| **Visual pipeline** | An interactive view of every stage, plus a live rank-fusion example |

```mermaid
flowchart LR
  U[Upload] --> X[Extract / OCR] --> C[Chunk] --> E[Embed]
  E --> V[(Qdrant)]
  C --> K[(BM25)]
  Q[Question] --> V & K
  V & K --> F[Rank fusion] --> R[Rerank] --> P[Context] --> G[Groq answer] --> T[Page citations]
```

## How hybrid search works

A question runs two searches. **Meaning search** compares embedding vectors, so "getting my money back" finds a passage about refunds. **Keyword search** (BM25) finds exact terms such as error codes or names. Each returns a ranked list. **Reciprocal Rank Fusion** gives every passage `1 / (60 + rank)` from each list and adds them up, so passages both methods like rise to the top without matching score scales. A cross-encoder then re-reads the best 20 candidates against the question, and the top few go to the model.

## How citations work

The model sees numbered passages and writes only source numbers. Filenames and pages come from the passages that were really retrieved, not from the model. An answer that cites none of them is reported as "not found". A citation shows which passage was used, not that it supports every word: open it and check. See [ARCHITECTURE.md](ARCHITECTURE.md#answering-built).

## Technology

| Layer | Stack |
| --- | --- |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, shadcn/ui, Motion, pdf.js, Supabase Auth client |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Uvicorn, PyJWT |
| RAG | PyMuPDF, Tesseract, FastEmbed (multilingual-e5-small), embedded Qdrant, BM25, RRF, mMARCO cross-encoder, Groq |
| Data | SQLite (PostgreSQL-ready), files on disk |
| Hosting | GitHub, Vercel (website and API) and Supabase (accounts, documents, vectors, chat history). Nothing else to run |

## Local setup

Needs Node.js 20.9+ and Python 3.12 or 3.13. PowerShell, from the repository root:

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m app.download_model     # once, needs internet
.\.venv\Scripts\python.exe -m app.seed_demo          # optional: the sample documents
cd ..

# Frontend
cd frontend
npm install
copy .env.example .env.local     # add your Supabase URL and anon key to sign in
cd ..
```

Run in two terminals:

```powershell
cd backend;  .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
cd frontend; npm run dev          # http://localhost:3000
```

Open `/demo` for the sample workspace (no account). To use the signed-in workspace, create a free Supabase project, put its URL and anon key in `frontend/.env.local` and its JWT secret in `.env` as `AUTH_JWT_SECRET` ([details](DEVELOPMENT.md#sign-in-during-development)). Chat needs a free Groq key in `.env` as `GROQ_API_KEY`. Models, uploads and the index live in `backend/data/` (git-ignored). Without the embedding model, uploads wait to be indexed; without the reranker, search uses hybrid order.

### OCR for damaged Bengali PDFs (optional)

Some PDFs show Bengali correctly but store it scrambled. Such pages are flagged on upload. Run `python -m app.download_ocr` once (about 5 MB), then press **Run OCR** under the document. Only flagged pages are read, in the background. OCR makes mistakes: in one check 53 of 63 Bengali words on a page were exact, and English words, code and formulas on flagged pages suffer. **Fully scanned (image-only) PDFs are not supported.**

## Deployment

Only GitHub, Vercel and Supabase (plus a free Groq key for the language model). The website and the Python API are two Vercel projects; accounts, uploaded files, vectors and chat history live in Supabase (Postgres with pgvector, and Storage). There is no server, no Docker and no disk: indexing runs in short steps that the website drives. Step-by-step guide, free-tier limits and troubleshooting: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). OCR runs in the browser on Vercel and the reranker is off by default; see the limitations. The guide includes the free-tier limits as read on 16 December 2026 (including Oracle's reported cut to 2 OCPU / 12 GB, idle-instance reclamation and Supabase's weekly pause) and an ARM64 model-file warning: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). `python -m app.check_deploy` verifies a server before you publish.

## Environment variables

Templates: [`.env.example`](.env.example) and [`frontend/.env.example`](frontend/.env.example); reference: [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md). Only `NEXT_PUBLIC_*` values reach the browser, and none is a secret.

## Security design

Supabase issues the token; the API verifies it on every request and takes the user id only from the verified `sub`. Documents, search, chat and file preview are owner-scoped on the server; the demo is a separate read-only scope with its own limits; per-user rate limits and daily quotas protect the model allowance. Details and honest gaps: [docs/SECURITY.md](docs/SECURITY.md).

## Testing

| Check | Result |
| --- | --- |
| Backend (`pytest`) | **362 passed**, plus **17 more** that run on a real PostgreSQL with pgvector (`pip install pgserver psycopg2-binary`): the Supabase storage and vector layers, the admin demo loading, and the chat-history access rules. 20 are deselected (they need the real models or a Groq key) |
| Security tests | cross-user access, forged and expired tokens, algorithm confusion, quotas, rate limits, demo isolation, legacy-database upgrade |
| Real-HTTP smoke test | run once against a production-mode server: auth, 404 isolation, demo, file preview, CORS, host check |
| Frontend | `typecheck`, `lint`, `next build` and `npm test` (history helpers) pass |
| Chat-history database rules | Run on a real PostgreSQL: another user can neither read nor change your chats |
| Browser / device testing | **not done**; follow [docs/QA-CHECKLIST.md](docs/QA-CHECKLIST.md) |
| Live deployment on Vercel + Supabase | **not done yet**; the serverless mode is tested against a real PostgreSQL and a fake of Supabase Storage |

```powershell
cd backend;  .\.venv\Scripts\python.exe -m pytest
cd frontend; npm run typecheck; npm run lint; npm run build
```

## Known limitations

Fully scanned PDFs, tables and formulas, uneven multilingual reranking, single-process design, free-tier hosting caveats and more: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Licensing

AGPL-3.0 (PyMuPDF requires it for a public service). The reranker was trained on MS MARCO-derived data for non-commercial research; do not assume commercial use is free. Groq and Supabase process data too. See [docs/LICENSING.md](docs/LICENSING.md).

## Future improvements

Streaming answers with verified citations, an offline retrieval-quality benchmark, PostgreSQL and a Qdrant server for scale-out, full-scan OCR, account deletion and export, and browser tests.
