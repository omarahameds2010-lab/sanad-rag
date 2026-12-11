# Benchmark Results

Every row below comes from an actual run of `scripts/run_evaluation.py` — none are hand-typed. The `run_id` links back to the stored row in `data/sanad.db` (`evaluation_runs` table) for full traceability. All three canonical rows are real `BAAI/bge-m3` runs against Qdrant server 1.20.0 (Docker), retrieval-only, on the same 16-question golden set with `top-k=5`.

## Run 1 — audited 23-source corpus (722 chunks)

- **Corpus:** 23 SHA-256-pinned sources from `data/knowledge/corpus_manifest.json`, 722 chunks (the same chunk ids as the live library at the time).
- **Embedding:** `BAAI/bge-m3`, 1024 dimensions, normalized, no query/passage prefix.
- **Retrieval:** cosine, top-k=5, Arabic chunker (max 800 chars, 1-sentence overlap), no reranker, no query expansion.
- **LLM:** none — pure retrieval; latency is query embedding + vector search.
- **Host:** Windows 11 Pro (10.0.26300), AMD Ryzen 7 5700 (8C/16T), 15.8 GB RAM, CPU-only.
- **Golden set:** 16 manually verified questions (`data/golden_dataset/sanad_library_golden.json`).

## Run 2 — audited 35-source wave (891 chunks)

The 12 remaining audited files were promoted into the manifest, adding 169 genuine chunks (722 → 891). No synthetic or duplicated content was added; an exact/near-duplicate check against the 23-source corpus found no matches.

Two content/engineering corrections were made during this wave:

- The fully vocalized, punctuation-free poem `نظم الآجرومية` first produced 2 chunks (max 11,522 chars). The Arabic chunker now splits punctuation-free sentences at word boundaries, producing 18 chunks (max 800). The 23 earlier sources' chunk boundaries were verified byte-identical before/after that fix (722/722), so the golden labels remain valid.
- `duaa_quran_bank.txt` was mislabeled: it began with 394 proverb lines before its duaa section. Those lines were moved into `amthal_hikam.txt`, and the duaa source now contains 153 lines of supplications and Quranic lessons. An earlier 35-source pass (`b0877c18`) ran before this correction; it is superseded by the run below and retained in the database and `docs/DEV_BENCHMARKS.md` for audit history.

## Run 3 — 39-source heritage wave (71,124 points)

The four OpenITI heritage editions were cleaned, hashed, and added to the manifest. The live `sanad_chunks_arabic_1024` collection now holds **71,124 points**: 70,233 structured heritage chunks plus 891 legacy Arabic chunks. The collection is green; the manifest contains 39 sources and 42,099,096 verified clean-text characters.

This run scored the existing 39-source collection with `--no-ingest` and `--retrieval-only`. It did not re-embed the corpus, call an LLM, use a reranker, or enable query expansion. The stored chunker axis is `arabic` because that was the harness flag; the collection itself is the mixed 39-source index described above.

| Timestamp | Config | Chunker | Reranker | Embedding | LLM | N | Precision@k | Recall@k | p50 latency (s) | p95 latency (s) | Dev-only? | run_id |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-27T20:46:36.269005+00:00 | bge-m3-arabic-23 | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 16 | 0.1875 | 0.9375 | 0.3156 | 0.6182 | False | 0b5110ff-bb90-4ca2-8a9e-752caffd2497 |
| 2026-10-27T21:20:48.094022+00:00 | bge-m3-arabic-35 | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 16 | 0.1875 | 0.9375 | 0.3639 | 0.6194 | False | 64e2df16-eb01-4de7-947e-d4df65ce3a56 |
| 2026-10-28T14:01:29.654471+00:00 | bge-m3-39-source-heritage | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 16 | 0.2 | 1.0 | 0.2664 | 0.4707 | False | 781b69e5-9693-4ee7-ba9c-412f005b9f14 |

**Reading:** Run 3 recalls a relevant chunk for all 16 questions (recall@5 = 1.0) and places 16 relevant chunks across 80 slots (precision@5 = 0.2). The golden set has roughly one labeled relevant chunk per question, so recall is the more informative metric here; precision is bounded by the label design. Adding the four heritage editions raised recall from 0.9375 to 1.0 without reducing precision, but this is not evidence that every ranked passage is equally useful. The dev HashEmbedding baseline on the same 16 questions was 0.150 / 0.750; bge-m3 raised recall by 0.25 absolute on the 39-source index.

**Latency:** Run 3 p50 is 0.2664 s and p95 0.4707 s on CPU. Query embedding dominates; Qdrant search is sub-millisecond at this corpus size. The lower latency than Run 2 is consistent with warm caches and the run order, not a controlled speedup. A strict millisecond SLO needs a GPU or a smaller embedding model.

**Reproduce the current 39-source run:**

```bash
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/run_evaluation.py \
  --golden data/golden_dataset/sanad_library_golden.json \
  --config bge-m3-39-source-heritage --retrieval-only --no-ingest
```

The 23-source row used the manifest at commit `1588f34`; that corpus is a subset of the current 39-source manifest, and the `run_id` remains the canonical trace. Run 2 is kept as the pre-heritage baseline; Run 3 is the current release row.

## Run 4 - 61-question golden set: precision experiments (2026-12-10)

Same 61 questions (`data/golden_dataset/sanad_library_golden.json`), same 71,124-point `sanad_chunks_arabic_1024` collection (Docker Qdrant), `BAAI/bge-m3`, Arabic chunker, retrieval-only, top-k=5, no query expansion. The recorded baseline (Precision@5 0.1902, Recall@5 0.8689) is reproduced exactly by `repro-baseline`. The reranker row uses the locally cached `BAAI/bge-reranker-base` (no model download); every row ran with `HF_HUB_OFFLINE=1`.

| Timestamp | Config | Chunker | Reranker | Embedding | LLM | N | Precision@k | Recall@k | p50 latency (s) | p95 latency (s) | Dev-only? | run_id |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-10T21:00:25.519234+00:00 | repro-baseline | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 61 | 0.1902 | 0.8689 | 0.2414 | 0.3574 | False | 0ffa6fff-11f3-4cea-bb92-543ad3fa2ce0 |
| 2026-12-10T21:01:30.384214+00:00 | rerank-bge-reranker-base | arabic | BAAI/bge-reranker-base | BAAI/bge-m3 | none (retrieval-only) | 61 | 0.1639 | 0.7705 | 0.3138 | 0.3994 | False | 528007c7-59cb-4d71-9314-51b6b40e2849 |
| 2026-12-10T21:03:33.501688+00:00 | rrf-1-1-recheck | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 61 | 0.1902 | 0.8689 | 0.2429 | 0.3735 | False | c22c81b5-dd26-4f01-a54c-a6836505b633 |
| 2026-12-10T21:04:21.902529+00:00 | rrf-sem2-kw1 | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 61 | 0.1443 | 0.6475 | 0.2277 | 0.3181 | False | e07d8e6b-ee5b-4bea-b2cd-8aea211a01af |
| 2026-12-10T21:05:11.931007+00:00 | rrf-sem1-kw2 | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 61 | 0.1934 | 0.8852 | 0.2182 | 0.3171 | False | 4f9831d1-c55d-4b35-9041-4118d22c9ead |
| 2026-12-10T21:06:05.086209+00:00 | rrf-sem1-kw3 | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 61 | 0.1934 | 0.8852 | 0.2319 | 0.3003 | False | 2680912a-65c2-4095-82df-6dbd239d5916 |

**Arms and methods (all rows measured, none hand-typed):**

- **Baseline** - equal-weight RRF (semantic rank + BM25 rank, damping k=60), no reranker. Reproduced at 0.1902 / 0.8689; `rrf-1-1-recheck` confirms the weighted-RRF code with default weights (1.0, 1.0) is behavior-identical.
- **A. Reranking always on** - `CrossEncoderReranker` (`BAAI/bge-reranker-base`) over the top-10 RRF candidates, cut to 5. **Rejected:** Precision@5 fell 0.1902 -> 0.1639 and Recall@5 fell 0.8689 -> 0.7705. On this corpus the cross-encoder demotes chunks that the hybrid ranking had right.
- **B1. RRF 2:1 semantic:keyword** - `--semantic-weight 2 --keyword-weight 1`. **Rejected:** 0.1443 / 0.6475, far below baseline.
- **B2. RRF 1:2 semantic:keyword** - `--semantic-weight 1 --keyword-weight 2`. **Adopted:** Precision@5 0.1902 -> 0.1934 and Recall@5 0.8689 -> 0.8852 (recall improved, so the halt rule "recall drops by at most 0.02" is satisfied with room to spare).
- **B3. RRF 1:3 (exploratory)** - identical metrics to 1:2 (0.1934 / 0.8852); the gain plateaus, so 1:2 is kept as the smallest winning weight.

**Reading:** the golden set labels one relevant chunk for 56 of 61 questions and two for the other 5, so the arithmetic Precision@5 ceiling is (56*0.2 + 5*0.4)/61 = 0.2164; 0.1934 is close to it, which is why the absolute precision gain is small (12% of the remaining headroom). The direction is consistent: BM25 matters more than the semantic half for these exact-term Arabic questions, and down-weighting the semantic ranking (1:2) helps. This is a single 61-question set, so the 0.0032 precision gain should be treated as a small, measured effect rather than a large one.

**Arm C (chunking variants) - deferred, not run.** Golden `relevant_chunk_ids` are `{source_id}::{i}` indices that depend on the exact chunking. The golden file stores no per-ID evidence text (only chunk IDs and reference answers), so a deterministic remap could only be checked by containment against the old chunk text - circular, not an independent relevance re-verification - and re-chunking would mutate the shared 71k-point collection used for every other row. Deferred until the golden IDs are re-derived with evidence spans.

**Reproduce the adopted arm:**

```bash
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python scripts/run_evaluation.py \
  --golden data/golden_dataset/sanad_library_golden.json \
  --config rrf-sem1-kw2 --retrieval-only --no-ingest \
  --semantic-weight 1 --keyword-weight 2
```

## Run 5 - controlled chunking experiment (2026-12-10)

Method: same 61-question golden set, `BAAI/bge-m3`, Arabic chunker (1-sentence overlap), retrieval-only, top-k=5, no reranker, no query expansion. Each arm re-ingests only the 13 golden source documents into its own **isolated temporary Qdrant directory** - the shared Docker collection was never touched - and the golden `relevant_chunk_ids` are recomputed per arm from the stored verbatim evidence with `scripts/remap_golden_ids.py`. Halt rule: adopt only if Precision@5 improves and Recall@5 drops at most 0.02 versus the 800-char arm re-measured in the same isolated setup.

Live 71k-point collection baseline for context (not used for the halt rule): Precision@5 0.1902, Recall@5 0.8689, p50 0.234s, p95 0.382s.

| Chunk size | Method | N | Precision@5 | Recall@5 | p50 latency (s) | p95 latency (s) | Remap changed | Remap failed | run_id | Decision |
|---|---|---|---|---|---|---|---|---|---|---|
| 500 | arabic chunker 500 chars / 1 overlap sentence, bge-m3, no reranker, no expansion, top_k=5 | - | - | - | - | - | 49 | 1 | - | skipped (remap failed) |
| 650 | arabic chunker 650 chars / 1 overlap sentence, bge-m3, no reranker, no expansion, top_k=5 | - | - | - | - | - | 41 | 1 | - | skipped (remap failed) |
| 800 | arabic chunker 800 chars / 1 overlap sentence, bge-m3, no reranker, no expansion, top_k=5 | 61 | 0.2131 | 0.9836 | 0.0269 | 0.0303 | 0 | 0 | 834eaf6c-0a09-4010-ab5d-c52a228e01fa | baseline |
| 1000 | arabic chunker 1000 chars / 1 overlap sentence, bge-m3, no reranker, no expansion, top_k=5 | 61 | 0.2164 | 0.9754 | 0.0237 | 0.0268 | 38 | 0 | 215c6247-d8b3-4a56-b076-8680b1ca7597 | **adopted** |

**Decision: adopted 1000 chars** (Precision@5 0.2131 -> 0.2164, Recall@5 0.9836 -> 0.9754).
Note: a single 61-question set; treat small gains as measured effects, not as broad evidence.

## Run 6 - Benchmark v1 (2026-12-11)

Method: SANAD Benchmark v1 (`docs/BENCHMARK_V1.md`), 319 questions over 18 golden sources (544 chunks), `BAAI/bge-m3`, Arabic chunker (800 chars / 1-sentence overlap), retrieval-only, top-k=5, no reranker, no query expansion, one warm-up query. Ingested into an **isolated temporary Qdrant directory** -- the shared Docker collection was never touched -- and scored with `scripts/run_benchmark_v1.py`; the `run_id` links to the stored row in `data/sanad.db`.

| Timestamp | Config | Chunker | Reranker | Embedding | LLM | N | Precision@k | Recall@k | p50 latency (s) | p95 latency (s) | Dev-only? | run_id |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-11T20:30:13.807838+00:00 | benchmark-v1 | arabic | none | BAAI/bge-m3 | none (retrieval-only) | 319 | 0.1931 | 0.9498 | 0.0238 | 0.0252 | False | ce0b9435-8162-42a2-a3d3-ba8f443a8838 |

**Reading:** 319 questions, 5 of them with more than one labeled chunk (overlap or duplicated source text), so Precision@5 is bounded by the label design and Recall@5 is the more informative metric. This is the first Benchmark v1 run: the set is larger and more branch-diverse than the 61-question set, so its numbers supersede the old rows as the benchmark reference rather than contradicting them.
