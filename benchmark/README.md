---
annotations_creators:
- machine-generated
language:
- ar
license: cc-by-4.0
multilinguality:
- monolingual
size_categories:
- n<1K
source_datasets:
- original
task_categories:
- question-answering
- text-retrieval
task_ids:
- open-domain-qa
- passage-retrieval
pretty_name: SANAD Arabic RAG Benchmark v1
tags:
- arabic
- rag
- retrieval
- education
- evidence-attribution
---

# SANAD Arabic RAG Benchmark v1

**319 Arabic questions with reference answers, verbatim evidence passages, and exact chunk-level relevance labels, built over an audited Arabic educational corpus.**

This is a retrieval benchmark, not an answer-generation benchmark. Each row asks: *given this Arabic question and a fixed corpus, which chunk contains the evidence?* The labels are tied to the ingestion configuration and can be verified deterministically.

- **Language:** Arabic (Modern Standard Arabic, with some classical educational content)
- **Domain:** Arabic language education: grammar (*nahw*), morphology (*sarf*), rhetoric (*balagha*), prosody (*arood*), lexicology (*lugha*), literature (*adab*), Quranic vocabulary, and prophetic biography (*sira*)
- **Size:** 319 questions; 18 ingested source documents; 544 chunks at the frozen configuration; 15 sources referenced by at least one question
- **Splits:** 61 `dev` (pre-v1 questions, used for earlier tuning) + 258 `test` (v1 additions, held out from those choices)
- **Labels:** one or more `{source_id}::{chunk_index}` IDs per question; 314 questions have a single labeled chunk and 5 have more than one
- **Annotations license:** CC BY 4.0
- **Source texts:** full texts not redistributed; the JSONL includes short verbatim evidence excerpts; see [Provenance and licensing](#provenance-and-licensing)

## Quick start

Paths in this section are relative to the SANAD repository root. On Hugging Face the contents of `benchmark/` are the dataset repository root, so use `python evaluate.py` instead of `python benchmark/evaluate.py`.

The public package includes a standalone evaluator that does not need Qdrant, an embedding model, or an API key:

```bash
python benchmark/evaluate.py
```

Expected output (canonical baseline, RRF 1:1):

| Split | N | P@5 | R@5 | MRR@5 | Hit@5 |
|---|---:|---:|---:|---:|---:|
| all | 319 | 0.1931 | 0.9498 | 0.7799 | 0.9498 |
| dev | 61 | 0.2098 | 0.9672 | 0.8413 | 0.9672 |
| test | 258 | 0.1891 | 0.9457 | 0.7654 | 0.9457 |

The evaluator reads `benchmark/baseline_predictions.jsonl` by default. To score your own retriever, write one JSON object per line with an `id` and a `retrieved_chunk_ids` list of chunk IDs, then run:

```bash
python benchmark/evaluate.py --predictions path/to/your_predictions.jsonl --k 5
```

Validate the packaged labels against the corpus (requires the repository sources):

```bash
python benchmark/validate.py --check-corpus
```

## Files

| File | Description |
|---|---|
| `sanad_benchmark_v1.jsonl` | 319 rows; one JSON object per line |
| `schema.json` | JSON Schema for a benchmark row |
| `stats.json` | Counts by split, branch, question type, and source type |
| `source_manifest.json` | All 18 ingested sources with SHA-256, branch, and `has_labeled_questions` |
| `baseline_predictions.jsonl` | Canonical top-5 predictions used by the evaluator |
| `validate.py` | Schema, stats, PII, duplicate-text, and optional evidence-in-corpus checks |
| `evaluate.py` | Standalone P@k, R@k, Hit@k, MRR; overall and grouped |
| `results/baseline.json` | Machine-readable baseline evaluation |
| `results/baseline.md` | Human-readable baseline evaluation |

In the GitHub repository, the old `sources.json` is retained for compatibility; `source_manifest.json` is authoritative and is the file shipped with this public package.

## Row format

```json
{
  "id": "q001",
  "source_question_id": "sarf1",
  "question": "ما هو فعل الأمر من الفعل أخذ؟",
  "reference_answer": "الأمر من أخذ هو خذ.",
  "evidence": ["تصريف الفعل أخذ: الماضي أخذ والمضارع يأخذ والأمر خذ. مصدر الفعل أخذ هو أخذ."],
  "relevant_chunk_ids": ["gen_sarf_tables_p1_v1::1"],
  "source_id": "gen_sarf_tables_p1_v1",
  "branch": "sarf",
  "question_type": "factual",
  "source_type": "generated",
  "split": "dev"
}
```

Fields:

- `id` — stable public ID (`q001`–`q319`).
- `source_question_id` — original builder ID, kept for traceability.
- `question` — Arabic question.
- `reference_answer` — short reference answer; not a generation target.
- `evidence` — one or more **verbatim** passages copied from the source.
- `relevant_chunk_ids` — exact chunk labels after the frozen Arabic chunker.
- `source_id` — source document ID.
- `branch` — curriculum branch.
- `question_type` — coarse type (`factual`, `reasoning`, `i'rab`, `transformation`, `extraction`, `correction`, `classification`, `comparison`, `other`).
- `source_type` — `curated` or `generated`.
- `split` — `dev` or `test`.

## Corpus and chunking

The frozen retrieval configuration is:

- Arabic sentence-aware chunker
- 800 characters maximum per chunk
- 1-sentence overlap
- 544 chunks over 18 source documents
- 409,142 source characters

Chunk IDs have the form `{source_id}::{index}`. **The index changes if the chunker changes.** To re-label a different chunking configuration, re-chunk the sources and locate the stored `evidence` substrings; do not copy old indices. The repository script `scripts/remap_golden_ids.py` implements this strict remap and reports questions whose evidence is no longer contained in any chunk.

The strict remap requires the full evidence passage in one chunk. Under that criterion the fixed-size 800 baseline fails for 52/319 questions (16.3%), while Arabic 800 preserves all 319 labels. Under a relaxed criterion (the answer-bearing sentence or at least 80% of the evidence's normalized token occurrences in one chunk), all 319 questions retain an answer-bearing chunk. The strict count is a label-integrity cost, not proof that the answers are unavailable; see `paper/results/chunking_relaxed.json`.

Three of the 18 ingested sources have no labeled question:

- `alfiyya_study_v1`
- `diwan_selections_v1`
- `duaa_quran_bank_v1`

They remain in the collection as distractors. The benchmark therefore has **18 ingested sources and 15 labeled sources**; do not describe it as "18 sources of questions."

## Baseline and ablations

The canonical run uses `BAAI/bge-m3` (1024-d, normalized) plus BM25, fused with reciprocal rank fusion (RRF, `k=60`, equal 1:1 weights, top-5). Measured on 319 questions, 544 chunks, CPU-only:

| Arm | P@5 | R@5 | MRR@5 | Zero-hit |
|---|---:|---:|---:|---:|
| BM25-only | 0.1962 | 0.9655 | 0.8365 | 11 |
| RRF 1:3 | 0.1944 | 0.9561 | 0.8102 | 14 |
| RRF 1:2 | 0.1944 | 0.9561 | 0.8067 | 14 |
| RRF 1:1 (canonical) | 0.1931 | 0.9498 | 0.7799 | 16 |
| RRF 1:1 + reranker | 0.1843 | 0.9075 | 0.7328 | 29 |
| RRF 2:1 | 0.1699 | 0.8339 | 0.7167 | 53 |
| Semantic-only | 0.1580 | 0.7743 | 0.6065 | 72 |

**Negative results are part of the benchmark.** On this lexical educational question set, BM25-only is stronger than the hybrid and semantic-only retrievers; a `BAAI/bge-reranker-base` cross-encoder reduces every metric. The benchmark is dominated by factual questions (240/319, 75.2%) and generated sources (127 questions; 407/544 chunks). These are limitations, not claims about Arabic retrieval in general. See the paper draft (`docs/PAPER_DRAFT.md`) for the full analysis, bootstrap intervals, question-term coverage quartiles, and error analysis.

## Provenance and licensing

- **Annotations** (questions, reference answers, evidence, chunk labels, metadata) are released under **CC BY 4.0**.
- **Full source texts are not redistributed** in this benchmark package. They remain in the SANAD repository under their own terms. The JSONL includes short verbatim evidence excerpts needed to verify the labels; those excerpts remain subject to the source terms.
- **Code** (`validate.py`, `evaluate.py`, harness scripts) is MIT-licensed.
- **OpenITI-derived heritage texts** in the live corpus are **CC BY-NC-SA 4.0**, not public domain. They are not part of the 18-source benchmark. Commercial use of those texts requires separate permission or replacement with public-domain editions. See the repository `NOTICE`.
- **No personal data:** the package is checked for emails, phone-like sequences, and URLs. The benchmark contains educational questions and short evidence passages only.

Attribution for the benchmark:

> Omar Ahmed Samir. *SANAD Arabic RAG Benchmark v1.* 2026. https://github.com/omarahameds2010-lab/sanad-rag

## Known issues and limitations

1. **One exact duplicate question text** appears at `q042` and `q141` (`ما سر جمال الكناية؟`). The rows point to different source chunks with near-identical answers. Both are kept; a retriever that returns the other valid chunk is penalized by the current single-chunk label. This affects 2/319 rows (0.6%).
2. **Label granularity.** 314/319 questions have one labeled chunk, so Precision@5 is bounded near 0.2031. Recall@5, MRR@5, and Hit@5 are more informative than P@5.
3. **Lexical bias.** Questions often reuse the terms of the answer. BM25 therefore has an advantage. The benchmark needs paraphrase, dialect, and synonym questions before semantic retrieval can be evaluated fairly.
4. **Generated sources.** 127 questions and 74.8% of chunks come from generated exam/vocabulary material. Generated questions are easier (R@5 0.9764 vs 0.9323 for curated). The benchmark is not a pure human-authored corpus.
5. **Model-assisted construction; no independent teacher review yet.** The v1 questions were built from a curated specification with model assistance and verified deterministically against the corpus, but a panel of Arabic teachers has not reviewed them. The `annotations_creators` field is therefore `machine-generated`, not `expert-generated`. This is a required step before claiming classroom validity.
6. **Retrieval only.** No generation, faithfulness, or hallucination evaluation is included. A retrieved passage is necessary but not sufficient for a good answer.
7. **Single domain and small size.** 319 questions, one educational corpus. Do not generalize to Arabic retrieval or Arabic RAG as a whole.
8. **Latency is not a benchmark claim.** The 23.8 ms p50 / 25.2 ms p95 retrieval latency was measured on a 544-chunk isolated collection; it is not comparable to a live 71k-point index or end-to-end generation.

## Reproducing the canonical run

From the repository root in PowerShell, with cached models and no external Qdrant server:

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:EMBEDDING_MODEL = "bge-m3"
.\.venv\Scripts\python.exe scripts\run_benchmark_v1.py --append-doc
```

The canonical run is isolated in a temporary embedded Qdrant directory; it does not touch the live Docker collection. The full ablation, coverage, and chunking study is:

```powershell
.\.venv\Scripts\python.exe scripts\run_benchmark_v1_analysis.py
.\.venv\Scripts\python.exe scripts\analyze_benchmark_results.py
.\.venv\Scripts\python.exe scripts\analyze_lexical_overlap.py
.\.venv\Scripts\python.exe scripts\analyze_chunking_relaxed.py
.\.venv\Scripts\python.exe scripts\verify_semantic_retrieval.py
.\.venv\Scripts\python.exe scripts\bootstrap_benchmark.py
```

## Citation

If you use the benchmark, cite the paper and the dataset. BibTeX:

```bibtex
@misc{samir2026sanadbench,
  title  = {{SANAD-Bench}: Measuring Arabic Retrieval Before Claiming {RAG} Quality},
  author = {Samir, Omar Ahmed},
  year   = {2026},
  note   = {Benchmark v1.0},
  url    = {https://github.com/omarahameds2010-lab/sanad-rag}
}
```

A `CITATION.cff` is included in the repository root.

## Contact and contributions

- Issues and corrections: https://github.com/omarahameds2010-lab/sanad-rag/issues
- Maintainer: Omar Ahmed Samir
- Contributions of **verified** corrections to labels are welcome. Please include the source passage, the proposed chunk, and a short justification. Do not submit questions that contain personal data.

## Version

**v1.0 — December 2026.** Labels for the 319 v1 questions are frozen. Corrections that change a label require a new version and a documented reason; they are not applied silently.
