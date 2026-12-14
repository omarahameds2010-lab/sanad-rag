# SANAD v1.0.0 — Release Notes

**Release date:** 13 December 2026  
**Tag:** `v1.0.0`  
**Repository:** https://github.com/omarahameds2010-lab/sanad-rag

> **Post-release clarification.** The `v1.0.0` tag remains at `41e6ff6`; this
> living release note has been clarified after the paper review. The benchmark
> labels and canonical metrics are unchanged. See the `[Unreleased]` section of
> `CHANGELOG.md` and the revised paper.

## What this release is

SANAD v1.0 is an **evaluation-first Arabic retrieval release**. It packages a
frozen 319-question benchmark, the measured retrieval study behind the paper
draft, a reproducible evaluation path, and a classroom-study protocol. It is not
a claim of state-of-the-art Arabic RAG. The headline result is a set of
measurements, including negative ones.

## Headline numbers

Canonical run: `BAAI/bge-m3` + BM25, RRF 1:1, top-5, 544 chunks, CPU-only.

| Split | N | P@5 | R@5 | MRR@5 | Hit@5 | Zero-hit |
|---|---:|---:|---:|---:|---:|---:|
| all | 319 | 0.1931 | 0.9498 | 0.7799 | 0.9498 | 16 |
| dev (pre-v1) | 61 | 0.2098 | 0.9672 | 0.8413 | 0.9672 | 2 |
| test (v1 held out) | 258 | 0.1891 | 0.9457 | 0.7654 | 0.9457 | 14 |

Retrieval-only latency on the isolated 544-chunk collection: **p50 23.8 ms,
p95 25.2 ms** (stored canonical run). A later rerun measured 26.9/31.2 ms under
background load with identical quality.

### What did not work

| Arm | R@5 | MRR@5 | Reading |
|---|---:|---:|---|
| BM25-only | **0.9655** | **0.8365** | Best on every metric on this benchmark |
| RRF 1:2 | 0.9561 | 0.8067 | Recovers most hybrid loss, still behind BM25 |
| RRF 1:1 (canonical) | 0.9498 | 0.7799 | Frozen reference point |
| RRF 1:1 + reranker | 0.9075 | 0.7328 | Reranker hurts every metric |
| Semantic-only | 0.7743 | 0.6065 | 72 zero-hit questions |

Fixed-size 800 chunking breaks **strict full-evidence remapping** for
**52/319 questions (16.3%)**, while Arabic sentence-aware 800 preserves all 319
exact labels. Under a relaxed answer-sentence/80% criterion, all 319 questions
retain an answer-bearing chunk in every arm. The strict count is a
label-integrity cost, not proof that the answers are unavailable. These results
are explained in `docs/PAPER_DRAFT.md`; the short version is that this benchmark
is lexical and factual-heavy, so BM25 has an advantage, and the benchmark needs
paraphrase/dialect questions before semantic retrieval can be evaluated fairly.

## What is in the release

### Benchmark

- `benchmark/sanad_benchmark_v1.jsonl` — 319 rows with provenance metadata.
- `benchmark/schema.json` — JSON Schema.
- `benchmark/stats.json` — counts and distributions.
- `benchmark/source_manifest.json` — 18 ingested sources with SHA-256; 15 have
  labeled questions.
- `benchmark/baseline_predictions.jsonl` — canonical top-5 predictions.
- `benchmark/validate.py` — schema, stats, PII, duplicate-text, optional corpus
  evidence check.
- `benchmark/evaluate.py` — dependency-free P@k/R@k/Hit@k/MRR.
- `benchmark/results/baseline.{json,md}` — reference evaluation.
- `benchmark/README.md` — public dataset card (CC BY 4.0 annotations; full
  source texts not redistributed; short evidence excerpts included).

### Study and paper

- `paper/results/benchmark_v1_analysis.json` — raw per-question arm output.
- `paper/results/benchmark_v1_summary.json` — consolidated numbers.
- `paper/results/benchmark_v1_tables.md` — generated Markdown tables.
- `paper/results/lexical_overlap.{json,md}` — quartile analysis.
- `paper/results/bootstrap.json` — paired bootstrap intervals.
- `docs/PAPER_DRAFT.md` — full English draft.
- `paper/main.tex` — self-contained LaTeX draft; ACL-style conversion notes.
- `paper/references.bib`, `paper/generated/`, `paper/figures/`.

### Field study

- `field_study/PROTOCOL.md` — 5 teachers, 100 students, within-participant
  design.
- `field_study/CONSENT_FORMS.md` — guardian consent, student assent, teacher
  consent, interview guide.
- `field_study/questionnaires.md` — teacher pre/post, student post, observation
  and scoring sheets.
- `field_study/ANALYSIS_PLAN.md` — pre-specified outcomes and tests.
- `field_study/TESTIMONIAL_TEMPLATE.md` — permission form and bilingual quote
  templates.
- **No field data have been collected. Every result placeholder is `[TODO]`.**

### Reproducibility

```bash
# Fast path: no model, no Qdrant, no API key
python benchmark/validate.py --check-corpus
python benchmark/evaluate.py
python scripts/reproduce_v1.py

# Full path: cached models + isolated Qdrant directories
python scripts/reproduce_v1.py --full
```

The canonical run is isolated and does not touch the live Docker collection. The
public baseline evaluator expects `benchmark/baseline_predictions.jsonl` and
reproduces P@5 0.1931 / R@5 0.9498 / MRR@5 0.7799 on all 319 rows.

## What is not in this release

- **No Hugging Face upload yet.** The dataset card is ready; the upload needs
  the account owner's token and final approval.
- **No classroom result.** The study protocol is ready; approvals, consent, and
  data collection are pending.
- **No generation/faithfulness evaluation.** This release measures retrieval,
  not answer correctness or hallucination.
- **No claim of Arabic SOTA.** Single-domain, 319 questions, model-assisted
  construction, and a lexical bias are explicit limitations.
- **No new model training.** Cached `bge-m3` and `bge-reranker-base` only.

## Known issues

1. `q042` and `q141` share the exact question text `ما سر جمال الكناية؟` but
   point to different valid chunks. Both are kept and the validator warns.
2. 314/319 questions have one labeled chunk; P@5 is bounded near 0.2031.
3. 240/319 questions (75.2%) are factual; the benchmark does not yet test
   paraphrase or dialect retrieval fairly.
4. 127 questions and 407/544 chunks come from generated sources; generated
   questions are easier (R@5 0.9764 vs 0.9323).
5. No independent Arabic-teacher review of the benchmark questions yet.
6. The live 71k-point corpus, Gemini generation, frontend, and field study are
   out of scope for the benchmark numbers.

## Upgrade notes

- Use `benchmark/source_manifest.json` (18 sources) rather than the old
  `benchmark/sources.json`; `sources.json` is retained for compatibility.
- Benchmark annotations moved from the old README's MIT wording to **CC BY
  4.0**. The source texts keep their own licenses.
- The canonical benchmark is still RRF 1:1. RRF 1:2 is an ablation, not a
  retroactive change to the frozen result.
- `benchmark/evaluate.py` now writes repository-relative paths, so public result
  files no longer contain a developer's absolute Windows path.

## Licensing

- Code: MIT (`LICENSE`).
- Benchmark annotations: CC BY 4.0.
- Source texts: full texts not redistributed; the JSONL contains short verbatim evidence excerpts needed for label verification. See `NOTICE`.
- OpenITI-derived heritage texts: CC BY-NC-SA 4.0; not part of the 18-source
  benchmark.

## Citation

```bibtex
@misc{samir2026sanadbench,
  title  = {{SANAD-Bench}: Measuring Arabic Retrieval Before Claiming {RAG} Quality},
  author = {Samir, Omar Ahmed},
  year   = {2026},
  note   = {Benchmark v1.0},
  url    = {https://github.com/omarahameds2010-lab/sanad-rag}
}
```

See `CITATION.cff`.

## Verification

- `pytest`: **225 passed** (2026-12-13).
- `python benchmark/validate.py --check-corpus`: **319/319 rows valid**, evidence
  verbatim, no PII, one duplicate-text warning.
- `python benchmark/evaluate.py`: reproduces the canonical baseline.

**Status:** v1.0.0 repository release. Hugging Face upload and field study
remain blocked on the owner's account and real approvals, respectively. The
paper is a pre-submission draft and has not been compiled or peer-reviewed.
