# SANAD Arabic RAG Benchmark v1

A reusable Arabic retrieval benchmark: **319 questions** with reference answers, verbatim evidence and chunk-level relevance labels, built over an audited Arabic corpus.

## Files

- `sanad_benchmark_v1.jsonl` - one JSON object per line:
  `{"id", "question", "reference_answer", "evidence": [verbatim quotes], "relevant_chunk_ids": ["source_id::chunk_index"]}`
- `sources.json` - every corpus source with file path, branch, character count and SHA-256.

## How to reproduce

1. Check out the repository and verify the corpus: `python scripts/audit_corpus.py`.
2. Ingest the audited corpus (see `docs/setup.md`) with `BAAI/bge-m3` and the Arabic chunker at 800 chars / 1-sentence overlap (the label configuration).
3. Run the harness on this file (see `scripts/run_benchmark_v1.py` / `docs/BENCHMARK_V1.md`) and compute Precision@5 / Recall@5.
4. Reference result (Benchmark v1 run): Precision@5 0.1931, Recall@5 0.9498, p50 0.0238 s, p95 0.0252 s over 544 chunks in an isolated Qdrant directory - see `docs/benchmark_results.md`.

Every question's `relevant_chunk_ids` was computed deterministically by chunking the source exactly like ingestion and locating the stored evidence (`scripts/remap_golden_ids.py`); nothing was guessed.

## Licensing

- The **annotations** (questions, answers, evidence, labels) follow the repository's MIT license.
- The **source texts** keep their own licenses: OpenITI heritage texts are CC BY-NC-SA 4.0 (`docs/HERITAGE_SOURCES.md`), and other `data/knowledge` files are listed in `NOTICE`. Do not redistribute the corpus without checking those terms.

## Limits

Single Arabic corpus; labels usually reference one chunk, so Precision@5 is bounded (~0.20); verification is mechanical (evidence containment, answer-token coverage), not scholarly review; question coverage is uneven across branches (hadith is under-represented because the audited corpus has no dedicated hadith source).
