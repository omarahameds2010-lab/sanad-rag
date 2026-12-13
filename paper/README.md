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

The LaTeX source was compiled on 13 December 2026 with MiKTeX 25.12
(pdfTeX 3.141592653-2.6-1.40.28). The build produces a 15-page PDF without
LaTeX errors or unresolved citations. The source also remains compatible with
a standard TeX Live installation. If a package is missing, install it through
your TeX distribution rather than editing the measured tables.

## ACL-style conversion

For an ACL Rolling Review submission, download the official `acl.sty` and
replace the preamble block in `main.tex`:

```latex
\documentclass[11pt]{article}
\usepackage[review]{acl}
```

Keep the rest of the document. The generated tables and figures do not depend on
the class file. The current one-column layout is a readable fallback, not the
official ACL template.

## Generated files

Do **not** edit these by hand:

- `generated/main_results.tex`
- `generated/ablations.tex`
- `generated/chunking.tex`
- `generated/branches.tex`
- `generated/question_types.tex`
- `generated/source_types.tex`
- `generated/bootstrap.tex`
- `figures/ablations.dat`
- `figures/lexical_overlap.dat`
- `figures/chunking.dat`
- `figures/branch.dat`

They are produced from the measured JSON:

```bash
python scripts/analyze_benchmark_results.py
python scripts/write_error_analysis.py
python scripts/analyze_lexical_overlap.py
python scripts/bootstrap_benchmark.py
python scripts/make_paper_tables.py
python scripts/make_paper_figures.py
```

## Source of the numbers

Every retrieval number in the paper traces to:

- `paper/results/benchmark_v1_analysis.json` — raw per-question output;
- `paper/results/benchmark_v1_summary.json` — consolidated metrics;
- `paper/results/lexical_overlap.json` — quartile analysis;
- `paper/results/bootstrap.json` — paired bootstrap intervals;
- `paper/results/error_analysis.md` — manual zero-hit audit;
- `docs/benchmark_results.md` — canonical latency and run provenance.

If a number is not in those files, it is marked `[TODO]`, not estimated. The
field-study effects are not reported because the study has not been run.

## Figures

| Figure | File | Description |
|---|---|---|
| 1 | `figures/fig_pipeline.svg` | Retrieval path |
| 2 | `figures/fig_ablations.svg` | Retrieval ablations |
| 3 | `figures/fig_lexical_overlap.svg` | Recall by lexical-overlap quartile |
| 4 | `figures/fig_chunking.svg` | Chunking and evidence preservation |
| 5 | `figures/fig_branch.svg` | Recall by branch |

The SVGs are for the Markdown draft, GitHub, and slides. The LaTeX version uses
pgfplots with the `.dat` files so the figures stay vector and reproducible.

## Known limitations

The paper reports a small, single-domain, model-assisted benchmark. It is not a
claim of Arabic SOTA. See Section 8 of the draft and the dataset card
(`benchmark/README.md`).
