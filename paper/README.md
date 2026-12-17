# SANAD-Bench paper

This directory contains the self-contained LaTeX draft, bibliography, generated
tables, and figure data for *SANAD-Bench: Measuring Arabic Retrieval Before
Claiming RAG Quality*.

## Build

From this directory:

```bash
pdflatex main
bibtex main
pdflatex main
pdflatex main
```

The draft uses only standard TeX Live packages: `booktabs`, `pgfplots`, `tikz`,
`natbib`, `hyperref`, `graphicx`, `geometry`, `microtype`, and `caption`.

The LaTeX source was last compiled on 17 December 2026 with MiKTeX 25.12
(pdfTeX 3.141592653-2.6-1.40.28). The build produces a 16-page PDF without
LaTeX errors or unresolved citations. The source also remains compatible with
a standard TeX Live installation. If a package is missing, install it through
your TeX distribution rather than editing the measured tables.

## arXiv source package

Upload a zip with `main.tex` at the root, together with `main.bbl`,
`references.bib`, `generated/*.tex`, and the files under `figures/` that the
plots read (`*.dat` and `ablations_labels.tex`). The LaTeX sources contain no
`%` comments, and `main.bbl` is included so citations resolve without depending
on BibTeX. The assembled `arxiv_submission.zip` is kept outside the repository
and compiles standalone at 16 pages.

## ACL-style conversion

For an ACL Rolling Review submission, download the official `acl.sty` and
replace the preamble block in `main.tex`:

```latex
\documentclass[11pt]{article}
\usepackage[review]{acl}
```

Keep the rest of the document. The generated tables and figures do not depend on
the class file. The current one-column layout is a readable fallback, not the
official ACL template. For double-blind review, prepare a separate anonymized
copy that removes the author block, acknowledgments, and self-identifying
repository links.

## Generated files

Do **not** edit these by hand:

- `generated/main_results.tex`
- `generated/ablations.tex`
- `generated/chunking.tex`
- `generated/branches.tex`
- `generated/question_types.tex`
- `generated/source_types.tex`
- `generated/bootstrap.tex`
- `generated/overlap.tex`
- `figures/ablations.dat`
- `figures/lexical_overlap.dat`
- `figures/chunking.dat`
- `figures/branch.dat`

They are produced from the measured JSON. From the repository root in
PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\analyze_benchmark_results.py
.\.venv\Scripts\python.exe scripts\write_error_analysis.py
.\.venv\Scripts\python.exe scripts\analyze_lexical_overlap.py
.\.venv\Scripts\python.exe scripts\analyze_chunking_relaxed.py
.\.venv\Scripts\python.exe scripts\verify_semantic_retrieval.py
.\.venv\Scripts\python.exe scripts\bootstrap_benchmark.py
.\.venv\Scripts\python.exe scripts\make_paper_tables.py
.\.venv\Scripts\python.exe scripts\make_paper_figures.py
```

## Source of the numbers

Every retrieval number in the paper traces to:

- `paper/results/benchmark_v1_analysis.json` — raw per-question output;
- `paper/results/benchmark_v1_summary.json` — consolidated metrics;
- `paper/results/lexical_overlap.json` — question-term coverage analysis;
- `paper/results/chunking_relaxed.json` — strict vs relaxed chunking preservation;
- `paper/results/semantic_verification.json` — brute-force cosine check;
- `paper/results/bootstrap.json` — paired bootstrap intervals;
- `paper/results/error_analysis.md` — manual zero-hit audit;
- `docs/benchmark_results.md` — canonical latency and run provenance.

If a number is not in those files, it is omitted or described as not yet
measured; it is not estimated. The field-study effects are not reported because
the study has not been run.

## Figures

| Figure | File | Description |
|---|---|---|
| 1 | `figures/fig_pipeline.svg` | Retrieval path |
| 2 | `figures/fig_ablations.svg` | Retrieval ablations |
| 3 | `figures/fig_lexical_overlap.svg` | Recall by question-term coverage quartile |
| 4 | `figures/fig_chunking.svg` | Chunking and evidence preservation |
| 5 | `figures/fig_branch.svg` | Recall by branch |

The SVGs are for the Markdown draft, GitHub, and slides. The LaTeX version uses
pgfplots with the `.dat` files so the figures stay vector and reproducible.

## Known limitations

The paper reports a small, single-domain, model-assisted benchmark. It is not a
claim of Arabic SOTA. It distinguishes strict full-evidence label preservation
from relaxed answer-sentence preservation; the 52/319 fixed-size number is a
label-integrity count, not a count of unanswerable questions. See Section 8 of
the draft and the dataset card (`benchmark/README.md`).
