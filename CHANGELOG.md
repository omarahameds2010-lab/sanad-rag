# Changelog

All notable changes to SANAD are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
semantic versioning for the public benchmark and repository releases.

## [Unreleased]

### Changed

- Replaced token Jaccard with **question-term coverage** as the primary
  lexical diagnostic in the paper. Jaccard is retained as a reference in
  `paper/results/lexical_overlap.json`. BM25 is best or tied in all four
  coverage quartiles, so measured overlap alone does not explain its advantage.
- The paper now reports **strict full-evidence remapping** separately from a
  **relaxed answer-sentence/80% criterion**. Fixed-size 800 fails the strict
  remap for 52/319 questions, while all 319 retain an answer-bearing chunk
  under the relaxed criterion. The strict count is a label-integrity cost, not
  proof that the answers are unavailable.
- Named `BAAI/bge-reranker-base` in the paper and clarified that the
  `bge-m3` weakness explanation is an assumption, not a measured mechanism.
- Clarified the vector store: `requirements.txt` pins `qdrant-client==1.19.1`
  and Benchmark v1 uses an isolated embedded directory; “Qdrant 1.20.0” in
  earlier runs refers to the Docker server, not the benchmark client.
- Added verified references for BGE-M3, C-Pack, Mr. TyDi, and MIRACL; linked
  the BM25 result to BEIR.
- Unified the paper's run commands on PowerShell and updated licensing wording:
  the JSONL contains short verbatim evidence excerpts, not full source texts.
- Replaced unfinished placeholders in the manuscript with an explicit
  **Future Work** subsection. The field study, independent expert review, and
  commercial-use licensing review are now described as future work, with no
  implied result or approval.
- Removed `%` comments from the LaTeX sources and from generated table files,
  and updated `scripts/make_paper_tables.py` to stop writing them. Prepared a
  standalone arXiv source zip with `main.tex`, `main.bbl`, `references.bib`,
  generated tables, and figure data; it compiles at 16 pages without unresolved
  citations.

### Added

- `scripts/analyze_chunking_relaxed.py` and
  `paper/results/chunking_relaxed.json`.
- `scripts/verify_semantic_retrieval.py` and
  `paper/results/semantic_verification.json`: brute-force cosine reproduces the
  stored Qdrant semantic top-5 exactly for 319/319 questions; vectors are unit
  length and `embed`/`embed_query` agree.
- `paper/generated/overlap.tex` for the coverage table.

### Fixed

- Removed the dangling claim that Section 6.4 evaluates normalization; the
  paper now states that normalization is held fixed and not separately tested.
- Corrected the Figure 3 caption and axis label so they describe coverage, not
  a causal overlap explanation.

## [1.0.0] - 2026-12-13

### Added

- **SANAD-Bench v1 public package** (`benchmark/`):
  - 319 Arabic questions with reference answers, verbatim evidence, and exact
    chunk-level labels.
  - Provenance fields: `source_question_id`, `source_id`, `branch`,
    `question_type`, `source_type`, `split`.
  - Methodological `dev`/`test` split: 61 pre-v1 questions / 258 held-out v1
    additions.
  - JSON Schema, `stats.json`, and `source_manifest.json` for 18 ingested
    sources (15 with labeled questions).
  - `validate.py` for schema, statistics, duplicate text, PII, and optional
    evidence-in-corpus checks.
  - `evaluate.py` for dependency-free P@k, R@k, Hit@k, and MRR, overall and by
    split, branch, question type, and source type.
  - Canonical `baseline_predictions.jsonl` and `results/baseline.{json,md}`.
- **Reproducible retrieval study**:
  - BM25-only, semantic-only, RRF 1:1/1:2/2:1/1:3, and RRF 1:1 + reranker.
  - Arabic 800, fixed-size 800, and Arabic 1000 chunking arms with strict
    evidence remapping.
  - Lexical-overlap quartile analysis (the primary diagnostic was replaced by
    question-term coverage in the Unreleased revision; Jaccard is retained as a
    reference).
  - Paired bootstrap 95% confidence intervals.
  - Scripts: `run_benchmark_v1_analysis.py`, `analyze_benchmark_results.py`,
    `analyze_lexical_overlap.py`, `bootstrap_benchmark.py`,
    `make_paper_tables.py`, `make_paper_figures.py`.
- **Paper materials**:
  - `docs/PAPER_DRAFT.md` (English manuscript with real measured numbers).
  - `paper/main.tex` (self-contained LaTeX draft; ACL-style conversion noted).
  - `paper/references.bib` with DOI/arXiv-linked references.
  - `paper/generated/` tables generated from experiment JSON.
  - `paper/figures/` dependency-free SVG figures and pgfplots data.
- **Field-study package** (`field_study/`):
  - Pre-specified protocol for 5 teachers and 100 students.
  - Bilingual guardian consent, student assent, teacher consent, interview
    guide, and testimonial permission.
  - Teacher/student questionnaires, observation sheet, scoring rubric.
  - Analysis plan with primary/secondary outcomes, missing-data rules, effect
    sizes, inter-rater reliability, and a negative-case file.
  - **No field data have been collected.**
- `CITATION.cff`, `scripts/reproduce_v1.py`, and a public dataset card in
  `benchmark/README.md`.

### Changed

- Benchmark annotations are released under **CC BY 4.0**. The previous
  benchmark README said MIT; that was inconsistent with the intended
  annotation license. Full source texts are not redistributed and remain under
  their own terms; the JSONL includes short verbatim evidence excerpts.
- Documentation now distinguishes **18 ingested sources** from **15 sources
  with labeled questions**. Three sources are intentional distractors:
  `alfiyya_study_v1`, `diwan_selections_v1`, `duaa_quran_bank_v1`.
- The canonical benchmark remains **RRF 1:1** so that reported numbers are
  comparable to the frozen v1 run. RRF 1:2 is reported as an ablation because
  one earlier 61-question evaluation adopted it; it is not silently
  substituted.

### Fixed

- `docs/learning.md`: repaired 14 mojibake lines and corrected the stale
  `1,834` verified-entry count to `1,876` in the affected section.
- Benchmark source-type tables now use the labels `curated` and `generated`
  instead of the raw boolean strings `False` and `True`.
- The evaluator writes repository-relative paths in public result files instead
  of machine-specific absolute paths.

### Measured results

Canonical run (319 questions, 544 chunks, CPU-only):

| Metric | Value |
|---|---:|
| Precision@5 | 0.1931 |
| Recall@5 | 0.9498 |
| MRR@5 | 0.7799 |
| Hit@5 | 0.9498 |
| Zero-hit questions | 16 |
| p50 retrieval latency | 23.8 ms |
| p95 retrieval latency | 25.2 ms |

Held-out `test` split (258 questions): P@5 0.1891, R@5 0.9457, MRR@5 0.7654.

Notable negative results:

- BM25-only: P@5 0.1962, R@5 0.9655, MRR@5 0.8365 (better than RRF 1:1 on
  every metric; MRR difference +5.7 points, 95% CI +2.3 to +9.0).
- Semantic-only: P@5 0.1580, R@5 0.7743, MRR@5 0.6065.
- RRF 1:1 + reranker: P@5 0.1843, R@5 0.9075, MRR@5 0.7328 (reranker harms
  every metric; R@5 difference −4.2 points, 95% CI −7.8 to −0.8).
- Fixed-size 800 chunking breaks strict full-evidence remapping for 52/319
  questions (16.3%); Arabic 800 preserves all 319 exact labels. Under the
  relaxed criterion added later, all 319 questions retain an answer-bearing
  chunk.

### Known issues

- One exact duplicate question text at `q042`/`q141`; both rows are kept because
  they point to different valid chunks. See the dataset card.
- 314/319 questions have a single labeled chunk, so P@5 is bounded near 0.2031.
- The benchmark is lexical and factual-heavy (240/319 factual); it does not yet
  contain sufficient paraphrase/dialect questions to evaluate semantic retrieval
  fairly.
- No independent Arabic-teacher review of the benchmark questions yet.
- No generation, faithfulness, or hallucination evaluation.
- The field study has not been approved or run.

### Test status

- `225 passed` (pytest, 2026-12-13).

## [0.9.0] and earlier

Earlier work is documented in `docs/benchmark_results.md`,
`docs/learning.md`, and the Git history. The repository had a 16-question
golden set, a 39-source heritage corpus, multi-tenant `/chat`, feedback capture,
and a learned-memory layer before the 319-question Benchmark v1 package.
