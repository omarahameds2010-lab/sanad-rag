# SANAD Benchmark v1

Benchmark v1 is the frozen, evidence-backed Arabic retrieval benchmark of this
repository. It is built from the audited SANAD corpus and scored by the same
evaluation harness used for every other number in `docs/benchmark_results.md`.

## Dataset

| Property | Value |
|---|---|
| Benchmark questions (`data/golden_dataset/sanad_library_golden.json`) | **319** |
| Total golden questions incl. the 4-question harness smoke set (`sample_golden.json`) | **323** |
| Ingested source documents | **18** |
| Sources with at least one labeled question | **15** |
| Sources without a labeled question (intentional distractors) | **3** (`alfiyya_study_v1`, `diwan_selections_v1`, `duaa_quran_bank_v1`) |
| Chunks at the frozen configuration | 544 |
| Frozen configuration | Arabic chunker, `max_chunk_chars=800`, `overlap_sentences=1` |
| Methodological split | `dev` 61 (pre-v1) / `test` 258 (v1 additions) |
| Questions with more than one labeled chunk | 5 (all pre-v1; none of the 258 v1 additions) |

Every question stores `question`, `relevant_chunk_ids` (the exact ingestion
chunk IDs `{source_id}::{index}`), `reference_answer`, and verbatim `evidence`
passages quoted from the referenced chunks. The public package adds
`source_question_id`, `source_id`, `branch`, `question_type`, `source_type`, and
`split`; see `benchmark/README.md`.

### Distribution of all 319 questions

Branch counts in the public package:

| Branch | Questions |
|---|---:|
| balagha | 64 |
| lugha | 61 |
| nahw | 55 |
| sarf | 44 |
| arood | 43 |
| sira | 20 |
| quran | 19 |
| adab | 13 |

Question types: factual 240, other 23, i'rab 18, reasoning 15, transformation 6,
extraction 6, correction 4, classification 4, comparison 3. The benchmark is
factual-heavy; this is a documented validity limitation, not a neutral sample of
Arabic QA.

The 12 i'rab additions drawn from the Quran/hadith section are grouped under
`nahw` in the public branch metadata; the 18-source corpus has no dedicated
hadith source.

## How it was built (frozen methodology)

1. **Spec, not hand-typed IDs.** Each addition is stored in
   `data/golden_dataset/benchmark_v1_spec.json` with a locator:
   `{source_id, chunk, sentences: [first, last]}` plus the question and
   reference answer.
2. **Deterministic resolution.** `scripts/build_benchmark_v1.py` re-chunks
   every source exactly like ingestion (Arabic chunker, 800 chars, 1-sentence
   overlap), slices the evidence sentences verbatim out of the chunk, and
   locates that evidence across all sources with
   `scripts/remap_golden_ids.locate_evidence`. The located IDs become
   `relevant_chunk_ids` - never guessed.
3. **Append-only.** Existing questions are never modified; the builder skips
   any id already present.
4. **Audited sources only.** Added sources (`alfiyya_study_v1`, `balagha_v1`,
   `diwan_selections_v1`, `duaa_quran_bank_v1`, `fiqh_lugha_v1`) are copied
   from `data/knowledge/` only after their SHA-256 and char count match
   `data/knowledge/corpus_manifest.json`.
5. **Executable verification.** `tests/test_golden_dataset.py` re-chunks the
   sources and checks that every chunk ID exists, every `evidence` passage is a
   verbatim substring of its referenced chunk(s), every reference answer is
   supported by the referenced chunks (>= 80% of content words present), the
   remap tool reproduces the stored IDs under the unchanged configuration, the
   spec reproduces the golden file, and every manifest source matches its
   SHA-256.

## Measured result (Run 6)

Full row and method: `docs/benchmark_results.md` (Run 6). Summary:

| Metric | Value |
|---|---|
| Questions (N) | 319 |
| Embedding | `BAAI/bge-m3` (1024d) |
| Chunker | Arabic, 800 chars, 1-sentence overlap |
| top_k | 5 |
| Reranker / query expansion | none / off |
| Precision@5 | 0.1931 |
| Recall@5 | 0.9498 |
| p50 retrieval latency | 0.0238 s |
| p95 retrieval latency | 0.0252 s |
| run_id | `ce0b9435-8162-42a2-a3d3-ba8f443a8838` |

The run ingests the golden sources into an **isolated temporary Qdrant
directory** - the shared Docker collection is never touched - and uses the
locally cached `BAAI/bge-m3` with `HF_HUB_OFFLINE=1`. Retrieval is the hybrid
RRF path (semantic + BM25, equal weights), retrieval-only, one warm-up query.

## Reproduce

```powershell
# 1. The dataset is frozen: the spec must reproduce the golden file
.venv\Scripts\python.exe scripts\build_benchmark_v1.py --check

# 2. IDs must remap to themselves under the unchanged configuration
.venv\Scripts\python.exe scripts\remap_golden_ids.py data\golden_dataset\sanad_library_golden.json --dry-run

# 3. Every evidence/answer/ID promise is executable
.venv\Scripts\python.exe -m pytest tests\test_golden_dataset.py -q

# 4. Re-measure (cached model; isolated Qdrant; ~minutes on CPU)
$env:HF_HUB_OFFLINE='1'; $env:EMBEDDING_MODEL='bge-m3'
.venv\Scripts\python.exe scripts\run_benchmark_v1.py
```

Step 4 writes `data/experiments/benchmark_v1.json` (gitignored runtime output)
and stores the run in `data/sanad.db`; add `--append-doc` to append the
generated section to `docs/benchmark_results.md`.

## Limits

- **Single corpus, single domain.** 18 ingested sources of Arabic
  language/education material (15 with labeled questions); results do not
  generalize to legal, medical, or web Arabic.
- **Precision is label-bounded.** Most questions label one chunk, so the
  arithmetic Precision@5 ceiling is `(314*0.2 + 5*0.4)/319 = 0.2031`; 0.1931 is
  close to it and the absolute headroom is small.
- **Lexical and factual bias.** 240/319 questions are factual, and BM25-only
  beats the hybrid and semantic-only retrievers on this frozen set. The
  benchmark needs paraphrase and dialect questions before semantic retrieval can
  be evaluated fairly. See `docs/PAPER_DRAFT.md` and
  `paper/results/lexical_overlap.md`.
- **Chunking is frozen at 800 chars.** The ingestion default is 1000 chars
  (adopted in Run 5); the benchmark re-ingests at 800 because that is what the
  stored IDs are labeled at. Numbers from different chunk sizes are not
  interchangeable.
- **Latency is an isolated-collection latency.** 544 chunks on CPU is not the
  live 71k-point collection; do not compare 0.0238 s with the 0.23 s live
  figures.
- **Mechanical verification, not scholarly review.** Evidence containment,
  answer coverage and ID reproducibility are enforced by tests; a human
  Arabic-language specialist has not reviewed every item.
- **Hadith is underrepresented** (12 additions): the audited corpus has no
  dedicated hadith source, only the hadith i'rab section of
  `irab_quran_hadith_v1`.
- **Generated banks.** Several sources (`gen_*`) are machine-generated; their
  content still needs human review (see `docs/SHOWCASE.md`).
- **No reranker, no query expansion** in this run: it is the frozen baseline,
  not the best configuration.
