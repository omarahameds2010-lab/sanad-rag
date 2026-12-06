# SANAD Setup Guide

This guide installs the SANAD API and the evidence-first frontend on Windows,
Linux, or macOS. Commands are given for both PowerShell and a POSIX shell.
Run everything from the repository root unless a step says otherwise.

## 0. Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | 3.11+ | The API and ingestion scripts |
| Node.js | 20+ | The React/Vite frontend |
| npm | 10+ | Ships with Node |
| Docker | Current | Qdrant and the production stack; Docker Desktop on Windows/macOS |
| Git | Current | Clone and version checks |

CPU-only is supported. `bge-m3` embedding on CPU is slower than on a GPU but
does not require one.

## 1. Clone and enter the project

```bash
git clone https://github.com/omarahameds2010-lab/sanad-rag.git
cd sanad-rag
```

## 2. Create a virtual environment

```powershell
# Windows PowerShell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

If PowerShell blocks activation, run
`Set-ExecutionPolicy -Scope Process Bypass` for the current shell, or call
`.\.venv\Scripts\python.exe` explicitly as shown below.

## 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

For tests, lint, type checks, and the security audit, use the development
requirements instead; they include the runtime pins plus pytest/ruff/mypy:

```bash
pip install -r requirements-dev.txt
```

CI uses `requirements-ci.txt`, which intentionally omits the large torch
dependency. Use the normal requirements for real `bge-m3` embeddings.

## 4. Start the vector store

The release collection is a Qdrant server collection. Start the Docker service:

```bash
docker compose up -d qdrant
```

Check it:

```bash
curl http://localhost:6333/healthz
```

For a small local/dev index you can instead use embedded Qdrant by setting
`QDRANT_URL=local`; no Docker service is needed. Embedded Qdrant takes an
exclusive file lock, so stop the API before running tests against it.

## 5. Set environment variables

Create `.env` from the example (never commit it):

```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

```bash
# Linux / macOS
cp .env.example .env
```

Set at least:

```dotenv
QDRANT_URL=http://localhost:6333
EMBEDDING_MODEL=bge-m3
SANAD_API_KEYS=replace-with-a-long-random-key
```

- `SANAD_API_KEYS` is a comma-separated allow-list. If it is unset, the API
  runs **without authentication** (dev fail-open). Never expose that mode
  publicly.
- `EMBEDDING_MODEL=hash-dev` is a dev stub; it is not suitable for real
  retrieval-quality claims.
- Scripts read process environment variables directly; the API also reads
  `.env`. When a script needs a value, export it in the shell as shown below.

## 6. Ingest the audited 39-source corpus

The manifest is the only allow-list. It contains 39 sources and 42,099,096
clean-text characters, and every file is SHA-256-verified before embedding.
Unlisted, filler, and local-only shards are rejected.

```powershell
# Windows PowerShell
$env:EMBEDDING_MODEL='bge-m3'
$env:QDRANT_URL='http://localhost:6333'
.\.venv\Scripts\python.exe scripts\ingest_corpus.py --dry-run
.\.venv\Scripts\python.exe scripts\ingest_corpus.py --chunker structured --fresh
```

```bash
# Linux / macOS
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/ingest_corpus.py --dry-run
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/ingest_corpus.py --chunker structured --fresh
```

`--fresh` deletes the target collection first. A fresh structured ingest
produces 70,233 chunks in `sanad_chunks_arabic_1024`; the release collection
also retains 891 legacy chunks, for 71,124 points total. Re-running without
`--fresh` replaces matching source/chunk IDs.

The four OpenITI editions are already cleaned in `data/knowledge/` and pinned
in the manifest. `scripts/prepare_heritage.py` can rebuild them from the raw
OpenITI release, but those raw files are large, gitignored, and subject to
CC BY-NC-SA 4.0; see `docs/HERITAGE_SOURCES.md` before redistributing them.

## 7. Start the API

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

Verify:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok","qdrant_ok":true,"db_ok":true}
```

The API reference is at <http://127.0.0.1:8000/docs>. Protected endpoints
require `X-API-Key` when `SANAD_API_KEYS` is set. The frontend never sends that
key itself; its dev proxy or production Nginx injects it.

## 8. Start the frontend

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

Set `frontend/.env.local`:

```dotenv
VITE_API_BASE_URL=/api
SANAD_API_URL=http://127.0.0.1:8000
SANAD_API_KEY=replace-with-a-long-random-key
```

`SANAD_API_KEY` must match one entry in the root `SANAD_API_KEYS`. It is read
only by the Vite dev server and must never be renamed to a `VITE_` variable or
stored in the browser. Open <http://127.0.0.1:5173>.

The first Ask request may take several seconds while the full-collection BM25
index warms; warm queries are normally sub-second.

## 9. Run the tests

Stop the API first if it uses embedded Qdrant (exclusive lock).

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

The current suite has **117 tests**; all pass. A server-backed run can point
`QDRANT_URL` at the Docker service instead.

Frontend checks:

```bash
cd frontend
npm run build
```

This regenerates the source catalog from the manifest, runs `tsc --noEmit`,
and builds `dist/`.

## 10. Reproduce the real benchmark

The canonical results are in `docs/benchmark_results.md`; do not copy
dev/HashEmbedding numbers into that file. With the 39-source collection
already indexed:

```bash
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/run_evaluation.py \
  --golden data/golden_dataset/sanad_library_golden.json \
  --config bge-m3-39-source-heritage --retrieval-only --no-ingest
```

The current release row is `781b69e5-9693-4ee7-ba9c-412f005b9f14`: 16
questions, Precision@5 0.2, Recall@5 1.0, p50 0.2664 s, p95 0.4707 s. The
first BM25 query after a cold start is slower than the benchmark's warm run.

## 11. Production Docker

Set both keys in the root `.env`:

```dotenv
# Backend allow-list
SANAD_API_KEYS=replace-with-a-long-random-key
# Frontend server-side proxy key; use one entry from SANAD_API_KEYS
SANAD_API_KEY=replace-with-a-long-random-key
```

Then:

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

The frontend is built with `VITE_API_BASE_URL=/api`; its Nginx container
proxies `/api/` to `http://api:8000/` and injects `X-API-Key` at runtime. The
root Nginx service exposes ports 80/443. No secret is baked into the browser
bundle. If you deploy `dist/` behind another server, reproduce the same
`/api` proxy rule.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `401`/`403` from `/api` | Set `SANAD_API_KEY` in `frontend/.env.local` and make it match `SANAD_API_KEYS` |
| `502` from `/api` | API is not running, or `SANAD_API_URL` / `api:8000` is wrong |
| `ModuleNotFoundError` | Activate the venv or call `.venv/Scripts/python.exe` explicitly |
| Qdrant lock error in tests | Stop the API using embedded Qdrant before running pytest |
| First query is slow | BM25 is warming over the full collection; warm queries are faster |
| Empty evidence | The query is valid but no passage matched; clear filters or broaden it |
| `bge-m3` download fails | Check network access; the model is downloaded once by sentence-transformers |
| Docker `/api` returns HTML | The frontend Nginx template was not rendered; check `SANAD_API_KEY` is set |

## Licensing

SANAD **code** is MIT; see `LICENSE`. The OpenITI heritage **texts** are
CC BY-NC-SA 4.0, not public domain, and commercial use requires separate
permission. See `docs/HERITAGE_SOURCES.md` for editions, commit, hashes, and
attribution.
