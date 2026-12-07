# Bulk ingestion

Large-corpus ingestion that is safe, resumable and traceable. Entry point:
`scripts/ingest_bulk.py`; implementation: `src/ingestion/bulk.py`.

## Why it exists

`scripts/ingest_corpus.py` is the benchmark entry point: it verifies the
audited manifest and ingests it source by source. A long teaching-corpus run
needs more: checkpoints, dedup, a reject log and a rollback handle. Bulk
ingestion adds exactly that without changing the public API, the embedding
model, the chunker contract or existing payload fields.

## Usage

```powershell
# Plan only: quality-check the audited manifest, write nothing
.\.venv\Scripts\python.exe scripts/ingest_bulk.py --dry-run

# Pilot tranche: first 2 documents, checkpointed
.\.venv\Scripts\python.exe scripts/ingest_bulk.py --limit 2

# New sources (not yet in the manifest)
.\.venv\Scripts\python.exe scripts/ingest_bulk.py --source raw\new_book.txt --branch adab

# Resume: run the exact same command again after a crash or Ctrl+C
.\.venv\Scripts\python.exe scripts/ingest_bulk.py --limit 2

# Roll back one batch (requires exclusive access to the vector store)
.\.venv\Scripts\python.exe scripts/ingest_bulk.py --rollback batch_20261207_150000

# Isolated pilot: write to a throwaway Qdrant directory, never the live store
.\.venv\Scripts\python.exe scripts/ingest_bulk.py --qdrant-path data/qdrant_pilot --limit 2
```

`SANAD`'s embedding model and Qdrant target come from `EMBEDDING_MODEL` and
`QDRANT_URL`, like every other ingestion path.

## Runtime state (never committed)

Written under `data/ingestion/` (gitignored):

- `manifest.json` — per document: `source_id`, path, SHA-256, chars,
  status (`ingested` / `rejected` / `failed` / `rolled_back`), chunk count,
  chunker, embedding model, `ingest_batch_id`, timestamp. Written
  atomically after every document.
- `rejects.jsonl` — one line per rejected document with all reasons
  (`empty`, `too-short`, `mojibake`, `not-mostly-arabic`,
  `template-repetition`, `single-line-inflation`), its hash and size.

Re-running the same command resumes: a document is skipped only when its
content hash, chunker and embedding model all match the stored record.

## Deduplication

- **Document level:** the content hash in the state manifest.
- **Near-duplicate documents:** a 64-permutation MinHash signature over
  normalized word 5-shingles is stored per document; a new document whose
  estimated Jaccard similarity is >= 0.90 to an ingested one is rejected as
  `near-duplicate-of:<source_id>` (logged, never silently dropped). This
  catches OCR/formatting variants that an exact hash misses. The comparison
  is a linear scan over stored documents (fine for thousands; LSH banding is
  the documented scale-up).
- **Chunk level:** `ingest_document(..., chunk_dedup_hashes=...)` receives a
  set shared across the batch; a chunk whose retrieval-normalized hash was
  already seen is not embedded or upserted. Chunk IDs keep their original
  index, so existing golden-dataset IDs never shift. Normal ingestion
  (no set passed) behaves exactly as before.

## Batch tagging and rollback

Every point written by a bulk run carries `ingest_batch_id` in its payload
(via the existing metadata mechanism — no schema change). `--rollback`
deletes points by that payload filter and marks the manifest entries
`rolled_back`, so a later run re-ingests them.

The rollback scrolls collections without a payload index; fine at the
current scale, but create an index on `ingest_batch_id` before using it on a
multi-million-point deployment.

## Tranche workflow (recommended)

1. `--dry-run` over the target sources.
2. Run the golden evaluation baseline (`scripts/run_evaluation.py`).
3. `--limit N` for the first tranche.
4. Re-run the golden evaluation; compare Recall@K and latency.
5. Stop if Recall@K drops or latency degrades noticeably; otherwise commit
   and continue with the next tranche.
6. Record each tranche in the commit message or a tranche log.

New content is *ingested*, not necessarily *improved*: quality can only be
claimed if the golden set has questions covering that content. Otherwise
report "ingested, not yet evaluated".

## Known limits

- Near-duplicate detection uses MinHash over word shingles with a linear
  scan; very short documents have coarse signatures, and LSH banding is the
  next step for hundreds of thousands of documents.
- Quality filters are heuristic and conservative; they log and reject, never
  rewrite text.
- The embedded Qdrant mode is single-process: stop the dev API server before
  running an ingestion that writes to `data/qdrant_local`, or use the Docker
  Qdrant service, or `--qdrant-path` for an isolated pilot.
- PDF/DOCX are not supported by this entry point; convert to UTF-8 text
  first.
