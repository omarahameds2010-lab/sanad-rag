# سند — Frontend

The product frontend for **SANAD**, an Arabic-first, evidence-first retrieval
layer. It is a React + TypeScript + Vite app served in Arabic (RTL) or English
(LTR). The browser talks to the FastAPI backend through a same-origin `/api`
proxy; the API key stays in the dev server or the production Nginx container.

> **Scope of this UI:** the answer path is `POST /query/extractive` only.
> There is no LLM synthesis, no streaming, and no saved conversation. The UI
> shows the actual retrieved passages, source IDs, branch labels, chunk IDs,
> ranking scores, and retrieval latency. It never invents a title or excerpt.

## Requirements

| Tool | Version |
|---|---|
| Node.js | 20 or newer (tested with 26.x) |
| npm | 10 or newer |
| Python | 3.11 or newer (for the SANAD API) |
| Docker | Optional, for Qdrant and the production stack |

The frontend itself only needs Node. A running SANAD API is required for Ask,
Memory, and Developer tools; the Library and About views use the generated
catalog and do not call the API.

## Quick start (Windows, Linux, macOS)

### 1. Start the SANAD API

From the repository root, create a Python environment and install the backend:

```powershell
# Windows PowerShell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit the root `.env`:

```dotenv
QDRANT_URL=http://localhost:6333
EMBEDDING_MODEL=bge-m3
SANAD_API_KEYS=replace-with-a-long-random-key
```

Start Qdrant and build the 39-source index once. The ingestion script reads
process environment variables, not `.env`, so pass them explicitly:

```powershell
# Windows PowerShell
docker compose up -d qdrant
$env:EMBEDDING_MODEL='bge-m3'; $env:QDRANT_URL='http://localhost:6333'
.\.venv\Scripts\python.exe scripts\ingest_corpus.py --dry-run
.\.venv\Scripts\python.exe scripts\ingest_corpus.py --chunker structured --fresh
```

```bash
# Linux / macOS
docker compose up -d qdrant
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/ingest_corpus.py --dry-run
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/ingest_corpus.py --chunker structured --fresh
```

`--fresh` deletes the target collection before ingesting; run it only when you
intend to rebuild the index. The manifest at
`data/knowledge/corpus_manifest.json` is the allow-list: every file is
SHA-256-verified before embedding, and filler or unlisted files are rejected.
The clean corpus is 39 sources and 42,099,096 characters. A fresh structured
ingest produces 70,233 chunks in the bge-m3 collection; the release collection
also retains 891 legacy chunks (71,124 points total).

Start the API (use the same key that is in `SANAD_API_KEYS`):

```powershell
# Windows PowerShell
$env:QDRANT_URL='http://localhost:6333'
$env:EMBEDDING_MODEL='bge-m3'
$env:SANAD_API_KEYS='replace-with-a-long-random-key'
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

```bash
# Linux / macOS
QDRANT_URL=http://localhost:6333 \
EMBEDDING_MODEL=bge-m3 \
SANAD_API_KEYS=replace-with-a-long-random-key \
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Check it:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok","qdrant_ok":true,"db_ok":true}
```

### 2. Start the frontend

```powershell
# Windows PowerShell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

```bash
# Linux / macOS
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Set these values in `frontend/.env.local`:

```dotenv
VITE_API_BASE_URL=/api
SANAD_API_URL=http://127.0.0.1:8000
SANAD_API_KEY=replace-with-a-long-random-key
```

- `VITE_API_BASE_URL` is the browser-visible path and must stay `/api`.
- `SANAD_API_URL` is read by the Vite dev-server proxy only.
- `SANAD_API_KEY` is read by the Vite dev-server proxy only. It must match one
  entry in the backend's `SANAD_API_KEYS`. Never rename it to
  `VITE_SANAD_API_KEY`, and never put it in localStorage.

Open <http://127.0.0.1:5173>. The first BM25 request can take several seconds
while the full-collection index warms; later queries are normally sub-second.

### 3. Production build

```bash
cd frontend
npm run build
npm run preview   # http://127.0.0.1:3000, using the same proxy
```

`npm run build` runs the catalog generator, `tsc --noEmit`, and Vite. The
output is in `frontend/dist/`. A static-only deployment must add a reverse
proxy for `/api`; do not expose the backend key in the browser bundle.

## Architecture

```
Browser (Arabic RTL / English LTR)
        │  GET /health, POST /api/query/extractive
        ▼
Vite dev proxy  ── or ──  frontend Nginx (production)
        │  injects X-API-Key server-side
        ▼
FastAPI (127.0.0.1:8000 / api:8000)
        │  hybrid BM25 + vector retrieval
        ▼
Qdrant collection (bge-m3, 1024 dimensions)
```

- **Ask** uses `POST /query/extractive`; the browser sends the question,
  optional `branch`, optional `source_ids`, `top_k`, and the advanced flags.
- **Library** reads `src/data/sourceCatalog.ts`, generated from
  `data/knowledge/corpus_manifest.json`. It shows real source IDs, titles,
  branches, and character counts.
- **Memory** reads `GET /learning/stats` and `GET /learned`, teaches with
  `POST /learn`, and deletes with `DELETE /learned/{id}`. Deletion is
  two-step in the UI (no `confirm()` dialog). Filters are server-side
  (debounced, cancellable) and results are paged. The API key still never
  reaches the browser: the same-origin proxy adds it.
- **About** documents the method, limitations, and licensing.
- **Developer tools** keeps the original lab views (ingest, evaluate,
  benchmark) for development; it is not part of the student-facing path.

### Same-origin proxy requirement

The browser never sends an API key. In development, `vite.config.ts` proxies
`/api/*` to `SANAD_API_URL` and adds `X-API-Key` from `SANAD_API_KEY`. In
production, `frontend/nginx.conf` is rendered by the official Nginx image at
container start; it proxies `/api/` to `http://api:8000/` and injects the
runtime `SANAD_API_KEY`.

If you run the built `dist/` behind another server, reproduce that proxy rule.
A direct browser call to a different API origin will fail unless you add a
server-side proxy; adding CORS alone is not the intended security model.

## Docker (production)

From the repository root, set both values in `.env`:

```dotenv
# Backend allow-list. Generate with: openssl rand -hex 32
SANAD_API_KEYS=replace-with-a-long-random-key
# Frontend BFF key. Use one entry from SANAD_API_KEYS.
SANAD_API_KEY=replace-with-a-long-random-key
```

Then:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The `frontend` container builds with `VITE_API_BASE_URL=/api`, then serves
Nginx on port 80 internally. The root Nginx service exposes the site on ports
80/443. The key is present only in the frontend container's environment and
the rendered Nginx config; it is **not** baked into `dist/assets/*.js`.

## Scripts

| Command | Purpose |
|---|---|
| `npm run generate:catalog` | Regenerate the 39-source catalog from the manifest |
| `npm run dev` | Start Vite on `:5173` with the `/api` proxy |
| `npm run build` | Type-check and build `dist/` |
| `npm run preview` | Preview the production build on `:3000` |

`predev` and `prebuild` run `generate:catalog` automatically. Do not hand-edit
`src/data/sourceCatalog.ts`; fix the manifest and regenerate.

## Source catalog and titles

Titles come only from `corpus_manifest.json`. If a manifest title is missing
or unreliable, use the real source ID and the actual retrieved excerpt; never
invent a book title, author, edition, or date. The current catalog contains
39 sources across the branches in the manifest. The four OpenITI editions are:

- `sibawayh_kitab_v1` — الكتاب لسيبويه
- `jahiz_bayan_v1` — البيان والتبيين
- `ibn_manzur_lisan_v1` — لسان العرب
- `zabidi_taj_v1` — تاج العروس من جواهر القاموس

## Security notes

- No `VITE_` variable contains a secret.
- No API key is stored in `localStorage`, `sessionStorage`, a cookie, or the
  JS bundle.
- `SANAD_API_KEY` is a server-side proxy credential, not a user credential.
- The backend's `SANAD_API_KEYS` is a comma-separated allow-list. If it is
  unset, the API runs without authentication (dev fail-open), so never expose
  an unset-key deployment publicly.
- Rotate the key if it has ever appeared in a screenshot, log, or commit.

## Tests and checks

Frontend:

```bash
npm run build
```

Backend (from the repository root):

```powershell
# Windows PowerShell
$env:EMBEDDING_MODEL='hash-dev'
$env:QDRANT_URL='local'
$env:SANAD_API_KEYS='demo-key-123'
.\.venv\Scripts\python.exe -m pytest tests/ -q
```

```bash
# Linux / macOS
EMBEDDING_MODEL=hash-dev QDRANT_URL=local SANAD_API_KEYS=demo-key-123 \
  python -m pytest tests/ -q
```

The suite currently has **117 tests**; all pass. The API server must be
stopped before running tests against embedded Qdrant because the local store
takes an exclusive file lock.

## Licensing

- **SANAD code:** MIT. See the root `LICENSE`.
- **OpenITI heritage texts:** CC BY-NC-SA 4.0. They are not public domain and
  may not be used commercially without separate permission. See
  `docs/HERITAGE_SOURCES.md` for the OpenITI commit, editions, hashes, and
  license. Keep this distinction when redistributing the frontend with corpus
  files or screenshots of retrieved text.

## Troubleshooting

| Symptom | Check |
|---|---|
| `401` / `403` from `/api` | `SANAD_API_KEY` must be set and match one `SANAD_API_KEYS` entry |
| `502` from `/api` | API is not running, or `SANAD_API_URL` / `api:8000` is wrong |
| Empty results | Query is valid but no passage matched; try a broader question or clear filters |
| First query is slow | BM25 warms the full 71k-point collection; later queries are faster |
| Library shows 39 but Ask errors | The API is down; Library is static and does not need it |
| Docker browser gets HTML for `/api` | The frontend container's Nginx template was not rendered; check `SANAD_API_KEY` is set |
