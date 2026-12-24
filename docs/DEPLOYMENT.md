# Deployment: GitHub + Vercel + Supabase

Nothing to rent, install or run yourself. Your code is on **GitHub**, the website and the API run on **Vercel**, and
all data (accounts, documents, vectors, chats) lives in **Supabase**. The only other account is a free **Groq** key for the
language model, because neither Vercel nor Supabase hosts one.

```mermaid
flowchart LR
  B[Browser] --> W[Vercel project 1: Next.js website]
  B -->|"Bearer token"| A[Vercel project 2: FastAPI as a function]
  B -->|sign in, chat history| S[(Supabase)]
  A --> P[(Postgres + pgvector)]
  A --> T[(Storage: the uploaded files)]
  A -->|question + passages| G[Groq API]
  A -. checks the token .-> S
```

**How it works without a server.** A Vercel function lives for one request and has no disk, so:

- files go to Supabase Storage and text, chunks and vectors to Supabase Postgres (pgvector);
- indexing is done in **short steps**: after an upload the website asks the API to embed for about 20 seconds at a time until the
  document shows *Searchable* (you will see the progress);
- the first request after a quiet period is slower (a **cold start**): the function loads, and the very first time it also downloads the
  embedding model (about 120 MB) into temporary storage;
- OCR runs **in your browser** (Tesseract compiled to WebAssembly, served by the website itself), because Tesseract cannot be installed on Vercel. The reranker is off by default.

Details of what this costs you: [LIMITATIONS.md](LIMITATIONS.md).

## What you need (all free)

GitHub, Vercel (Hobby plan), Supabase (Free plan) and a [Groq](https://console.groq.com/keys) API key.

## Step 1: Push the code to GitHub

Done through the terminal steps you already have: the repository root contains `backend/` and `frontend/`.

## Step 2: Supabase

1. **New project.** Pick a region near you. Save the database password. Special characters are fine (the API encodes them), and the `[ ]` brackets in Supabase's template are not part of the password.
2. **SQL Editor → New query.** Run these files from `supabase/migrations/`, one after the other (paste the whole file, press Run):
   1. `20261218000000_enable_vector.sql`
   2. `20261217000000_chat_history.sql`
3. **Authentication → Providers.** Keep Email on. Decide whether new users must confirm their email (default: yes).
4. Collect these values (menu names move around; look in Project Settings → API, and Connect or Database for the connection string):

   | Value | Used for | Secret? |
   | --- | --- | --- |
   | Project URL `https://<ref>.supabase.co` | both Vercel projects | no |
   | anon / publishable key | website | no (public by design) |
   | **service_role key** | API only | **yes: it bypasses every access rule** |
   | JWT secret (or the project's JWKS URL `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`) | API only | **yes** |
   | Connection string, **Transaction pooler**, URI | API only | **yes** |

   Use the **pooler** string (port 6543, host `...pooler.supabase.com`), not the "direct connection": the direct one is IPv6-only on the free plan and Vercel cannot reach it. Replace `[YOUR-PASSWORD]` with your password.

## Step 3: Vercel project 1, the API

1. vercel.com → **Add New → Project** → import your GitHub repository.
2. **Project Name:** `ragflow-api` (this decides the address `ragflow-api.vercel.app`; if it is taken, use another and remember it).
3. **Root Directory:** `backend`. Framework: FastAPI or Other.
4. **Environment Variables** (Production). No quotes:

   ```
   ENVIRONMENT=production
   ALLOWED_HOSTS=ragflow-api.vercel.app
   CORS_ORIGINS=https://ragflow-app.vercel.app
   DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
   SUPABASE_URL=https://<ref>.supabase.co
   SUPABASE_SERVICE_KEY=<service_role key>
   AUTH_JWT_SECRET=<JWT secret>
   GROQ_API_KEY=<your Groq key>
   ```
   Vercel sets `VERCEL` itself, which turns serverless mode on. `CORS_ORIGINS` is the website's address from Step 4 (you can fix it afterwards).
5. **Deploy.** Then open `https://ragflow-api.vercel.app/api/health`. It should answer `{"status":"ok",...}`.
   If it shows an error page, open the project's **Logs**: the message names what is missing ("Serverless mode needs ...").

## Step 4: Vercel project 2, the website

1. **Add New → Project** → the same repository again.
2. **Project Name:** `ragflow-app`. **Root Directory:** `frontend`. Framework: Next.js.
3. **Environment Variables:**

   ```
   NEXT_PUBLIC_API_URL=https://ragflow-api.vercel.app
   NEXT_PUBLIC_SUPABASE_URL=https://<ref>.supabase.co
   NEXT_PUBLIC_SUPABASE_ANON_KEY=<anon key>
   ```
   Never the service_role key here.
4. **Deploy.**

(Netlify can host the website instead: `netlify.toml` is included. The API must stay on Vercel; Netlify has no Python.)

## Step 5: Connect the two

1. Check `CORS_ORIGINS` in the API project is exactly the website's address (`https://ragflow-app.vercel.app`, no slash at the end).
2. Supabase → **Authentication → URL Configuration:** Site URL = the website address; add `<website>/login` to Redirect URLs.
3. Vercel reads environment variables at **deploy time**: after changing one, press **Redeploy** on that project.

## Step 6: First use, in your browser

1. Open the website → **Create an account** → confirm the email if asked → sign in.
2. Supabase → **Authentication → Users:** copy your user's **UID**. In the API project add `ADMIN_USER_IDS=<that uid>` and **Redeploy**.
3. Sign in again. The dashboard now shows **Public demo → Load sample documents**. Click it and wait: the first run downloads the model, so allow a few minutes, and your browser then reads the damaged Bengali sample with OCR (keep the tab open). When it says the demo is ready, open `/demo` while signed out.
4. Try your own document: upload a PDF, watch it go from *Preparing* to *Searchable*, ask a question, click a citation. If a PDF's Bengali text is stored scrambled, its card offers **Read with OCR**; it runs on your device, about a second per page.

## Verify before you share the link

- [ ] `/api/health` answers on the API address; `/docs` there answers 404.
- [ ] A request to `/api/documents` without sign-in gives 401.
- [ ] Register, upload a PDF, reach *Searchable*, ask a question, open a citation and see the cited page.
- [ ] Refresh: your chat is still in the sidebar. A second account cannot see your chats or documents.
- [ ] `/demo` works signed out. After the visitor chat limit it answers with a clear message.
- [ ] Supabase → Table editor: none of `documents`, `document_chunks`, `usage_counters`, `chunk_vectors` can be read with the anon key (the API closes them itself on every start).
- [ ] Browser tools show no secret in any page or request.

## Free-tier facts (checked 16 December 2026; re-check before relying on them)

| Service | Limits that matter |
| --- | --- |
| **Vercel Hobby** | Non-commercial personal use only. Python functions up to 500 MB, 2 GB memory and 300 s on Hobby (this project asks for 60 s). Two projects from one repository are fine. |
| **Supabase Free** | Projects **pause after a week of inactivity** (sign-in and everything else fail until you restore it), 500 MB database, no automatic backups. Check the current file-size limit for Storage uploads; this app accepts at most 10 MB per file. |
| **Groq** | Free-plan rate limits are per account and change; see the console. Per-user and demo quotas protect the allowance. |

The function bundle is about 350 MB (onnxruntime, PyMuPDF and NumPy are the big parts) against the 500 MB limit. Do not add large dependencies to `backend/requirements.txt`.

## Troubleshooting

| What you see | Usual cause |
| --- | --- |
| API shows an error page; log says `Serverless mode needs ...` | An environment variable is missing in the API project |
| Startup says `DATABASE_URL is incomplete` or `malformed` | The value in Vercel is cut short. It must be the whole address: `postgresql://USER:PASSWORD@HOST:6543/postgres`. Copy it again from Supabase and replace only `[YOUR-PASSWORD]` |
| Log ends with `cannot import name 'vc_handler'` | Not a separate problem: Vercel's runtime reports this when the app failed to start. Read the first error above it in the log |
| Log shows `qdrant-client` or `build_engine(settings.sqlalchemy_url)` | Vercel is running an older version of the code. Push the latest code to GitHub's `main` branch and redeploy |
| Log says `password authentication failed` or `could not translate host name` | Wrong password, special characters not URL-encoded, or the direct (IPv6) connection string instead of the pooler |
| Website says "Could not reach the API" or the console shows a CORS error | `CORS_ORIGINS` is not exactly the website address, or you did not redeploy the API |
| API answers 400 "Invalid host header" | `ALLOWED_HOSTS` does not contain the API address (host name only, no `https://`) |
| Every request is 401 | `AUTH_JWT_SECRET` does not match the project's JWT secret (watch for spaces), or the project only has asymmetric keys: use `AUTH_JWKS_URL` |
| Upload says the file store is unavailable | `SUPABASE_SERVICE_KEY` is wrong, or it is the anon key |
| Documents stay *Preparing* | Keep the tab open (it drives indexing); open the API project's Logs. A model download that is rate limited needs a free Hugging Face token as `HF_TOKEN` |
| Build fails on a package ("no matching wheel") | The Python version: `backend/.python-version` pins 3.12, which the pinned packages are built for |
| Deployment fails: "exceeds 500 MB" | Something large was added to `backend/requirements.txt` |
| First question after a quiet hour takes 10 to 30 seconds | Cold start; later ones are faster |

## Updating

Push to GitHub: Vercel redeploys both projects. New database changes come as new files in `supabase/migrations/`; run them in the SQL editor.
