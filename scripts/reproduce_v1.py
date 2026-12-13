"""One-command reproduction for the SANAD-Bench v1 analysis.

The default path is fast and offline: it validates the packaged labels, scores
the packaged baseline predictions, and regenerates the paper tables/figures from
the stored experiment JSON. It does not load an embedding model.

The full path re-runs the retrieval study from scratch. It requires the cached
``BAAI/bge-m3`` and ``BAAI/bge-reranker-base`` models, the repository's corpus,
and enough disk space for isolated Qdrant directories. It does not touch the
live Docker collection.

Usage:
    python scripts/reproduce_v1.py
    python scripts/reproduce_v1.py --check-corpus
    python scripts/reproduce_v1.py --full
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def run(label: str, args: list[str]) -> None:
    print(f"\n== {label} ==")
    print("$ " + " ".join(args))
    result = subprocess.run(args, cwd=ROOT)
    if result.returncode != 0:
        raise SystemExit(f"{label} failed with exit code {result.returncode}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check-corpus",
        action="store_true",
        help="re-chunk the 18 sources and verify every evidence passage",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="re-run the expensive retrieval ablation before regenerating tables",
    )
    args = parser.parse_args()

    validate_args = [PY, "benchmark/validate.py"]
    if args.check_corpus:
        validate_args.append("--check-corpus")
    run("Validate benchmark package", validate_args)
    run("Score packaged baseline predictions", [PY, "benchmark/evaluate.py"])

    if args.full:
        run(
            "Run the full retrieval ablation (cached models required)",
            [PY, "scripts/run_benchmark_v1_analysis.py"],
        )

    run("Regenerate paper tables", [PY, "scripts/analyze_benchmark_results.py"])
    run("Regenerate zero-hit audit", [PY, "scripts/write_error_analysis.py"])
    run("Regenerate lexical-overlap analysis", [PY, "scripts/analyze_lexical_overlap.py"])
    run("Regenerate bootstrap intervals", [PY, "scripts/bootstrap_benchmark.py"])
    run("Regenerate LaTeX tables and pgfplots data", [PY, "scripts/make_paper_tables.py"])
    run("Regenerate SVG figures", [PY, "scripts/make_paper_figures.py"])

    print("\n[OK] reproduction finished")
    print("  benchmark/results/baseline.md")
    print("  paper/results/benchmark_v1_tables.md")
    print("  paper/generated/*.tex")
    print("  paper/figures/*.svg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
