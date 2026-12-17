"""Generate LaTeX tables and pgfplots data from the measured JSON.

No number in the paper's generated tables is typed by hand. Re-run this after
``scripts/analyze_benchmark_results.py`` and ``scripts/bootstrap_benchmark.py``.

Outputs:
    paper/generated/*.tex
    paper/figures/*.dat
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "paper" / "results" / "benchmark_v1_summary.json"
BOOT = ROOT / "paper" / "results" / "bootstrap.json"
OVERLAP = ROOT / "paper" / "results" / "lexical_overlap.json"
RELAXED = ROOT / "paper" / "results" / "chunking_relaxed.json"
OUT = ROOT / "paper" / "generated"
FIG = ROOT / "paper" / "figures"


def pct(value: float) -> str:
    return f"{value:.4f}"


def write_table(name: str, lines: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main_table(summary: dict) -> None:
    rows = [
        ("All", summary["main"]["all"]),
        ("Dev (pre-v1)", summary["main"]["dev"]),
        ("Test (v1 held out)", summary["main"]["test"]),
    ]
    lines = [
        "\\begin{tabular}{lrrrrr}",
        "\\toprule",
        "Split & N & P@5 & R@5 & MRR@5 & Zero-hit \\\\",
        "\\midrule",
    ]
    for label, item in rows:
        lines.append(
            f"{label} & {item['n']} & {pct(item['precision_at_5'])} & "
            f"{pct(item['recall_at_5'])} & {pct(item['mrr_at_5'])} & "
            f"{item['zero_hit_questions']} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("main_results.tex", lines)


def ablation_table(summary: dict) -> None:
    order = [
        ("BM25-only", "bm25_only"),
        ("RRF 1:3", "rrf_1_3"),
        ("RRF 1:2", "rrf_1_2"),
        ("RRF 1:1 (canonical)", "rrf_1_1"),
        ("RRF 1:1 + reranker", "rrf_1_1_rerank"),
        ("RRF 2:1", "rrf_2_1"),
        ("Semantic-only", "semantic_only"),
    ]
    lines = [
        "\\begin{tabular}{lrrrrr}",
        "\\toprule",
        "Arm & P@5 & R@5 & MRR@5 & Hit@5 & Zero-hit \\\\",
        "\\midrule",
    ]
    for label, key in order:
        item = summary["ablations"][key]
        lines.append(
            f"{label} & {pct(item['precision_at_5'])} & {pct(item['recall_at_5'])} & "
            f"{pct(item['mrr_at_5'])} & {pct(item['hit_rate_at_5'])} & "
            f"{item['zero_hit_questions']} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("ablations.tex", lines)


def chunking_table(summary: dict, relaxed: dict) -> None:
    total = summary["main"]["all"]["n"]
    arms = [
        ("Arabic 800", "arabic_800", summary["chunking"]["arabic_800"]),
        ("Fixed-size 800", "baseline_800", summary["chunking"]["baseline_800"]),
        ("Arabic 1000", "arabic_1000", summary["chunking"]["arabic_1000"]),
    ]
    lines = [
        "\\begin{tabular}{lrrrrr}",
        "\\toprule",
        "Arm & Chunks & Strict pass & Strict failures & Strict preserved & Relaxed preserved \\\\",
        "\\midrule",
    ]
    for label, key, item in arms:
        preserved = 100.0 * item["n_questions"] / total
        relaxed_preserved = 100.0 * relaxed["arms"][key]["relaxed_preserved"] / total
        lines.append(
            f"{label} & {item['n_chunks']} & {item['n_questions']} & "
            f"{item['remap_failures']} & {preserved:.1f}\\% & "
            f"{relaxed_preserved:.1f}\\% \\\\"
        )
    lines += [
        "\\bottomrule",
        "\\end{tabular}",
        "",
        "\\par\\smallskip",
        "\\textit{Matched retrieval (same questions in both arms):}\\\\",
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "Matched arm & N & P@5 & R@5 & MRR@5 \\\\",
        "\\midrule",
    ]
    b = summary["matched_chunking"]["baseline_800_vs_arabic_800"]
    c = summary["matched_chunking"]["arabic_1000_vs_arabic_800"]
    lines += [
        f"Arabic 800 (vs fixed) & {b['arabic_800']['n']} & {pct(b['arabic_800']['precision_at_5'])} & {pct(b['arabic_800']['recall_at_5'])} & {pct(b['arabic_800']['mrr_at_5'])} \\\\",
        f"Fixed-size 800 & {b['baseline_800']['n']} & {pct(b['baseline_800']['precision_at_5'])} & {pct(b['baseline_800']['recall_at_5'])} & {pct(b['baseline_800']['mrr_at_5'])} \\\\",
        "\\midrule",
        f"Arabic 800 (vs 1000) & {c['arabic_800']['n']} & {pct(c['arabic_800']['precision_at_5'])} & {pct(c['arabic_800']['recall_at_5'])} & {pct(c['arabic_800']['mrr_at_5'])} \\\\",
        f"Arabic 1000 & {c['arabic_1000']['n']} & {pct(c['arabic_1000']['precision_at_5'])} & {pct(c['arabic_1000']['recall_at_5'])} & {pct(c['arabic_1000']['mrr_at_5'])} \\\\",
        "\\bottomrule",
        "\\end{tabular}",
    ]
    write_table("chunking.tex", lines)


def branch_table(summary: dict) -> None:
    lines = [
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "Branch & N & R@5 & MRR@5 & Zero-hit \\\\",
        "\\midrule",
    ]
    for branch, item in summary["breakdowns_rrf_1_1"]["branch"].items():
        lines.append(
            f"{branch} & {item['n']} & {pct(item['recall_at_5'])} & "
            f"{pct(item['mrr_at_5'])} & {item['zero_hit_questions']} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("branches.tex", lines)


def question_type_table(summary: dict) -> None:
    lines = [
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "Question type & N & R@5 & MRR@5 & Zero-hit \\\\",
        "\\midrule",
    ]
    for qtype, item in summary["breakdowns_rrf_1_1"]["question_type"].items():
        lines.append(
            f"{qtype} & {item['n']} & {pct(item['recall_at_5'])} & "
            f"{pct(item['mrr_at_5'])} & {item['zero_hit_questions']} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("question_types.tex", lines)


def source_type_table(summary: dict) -> None:
    lines = [
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "Source type & N & R@5 & MRR@5 & Zero-hit \\\\",
        "\\midrule",
    ]
    for name, item in summary["breakdowns_rrf_1_1"]["source_type"].items():
        lines.append(
            f"{name} & {item['n']} & {pct(item['recall_at_5'])} & "
            f"{pct(item['mrr_at_5'])} & {item['zero_hit_questions']} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("source_types.tex", lines)


def bootstrap_table(boot: dict) -> None:
    rows = [
        ("BM25-only - RRF 1:1", "bm25_only_minus_rrf_1_1", "recall_at_5"),
        ("BM25-only - RRF 1:1", "bm25_only_minus_rrf_1_1", "mrr_at_5"),
        ("RRF 1:2 - RRF 1:1", "rrf_1_2_minus_rrf_1_1", "recall_at_5"),
        ("RRF 1:2 - RRF 1:1", "rrf_1_2_minus_rrf_1_1", "mrr_at_5"),
        ("Reranker - RRF 1:1", "rerank_minus_rrf_1_1", "recall_at_5"),
        ("Reranker - RRF 1:1", "rerank_minus_rrf_1_1", "mrr_at_5"),
        ("Semantic-only - RRF 1:1", "semantic_only_minus_rrf_1_1", "recall_at_5"),
        ("Arabic 800 - fixed 800", "arabic_800_minus_baseline_800", "recall_at_5"),
        ("Arabic 800 - fixed 800", "arabic_800_minus_baseline_800", "mrr_at_5"),
        ("Arabic 1000 - Arabic 800", "arabic_1000_minus_arabic_800", "recall_at_5"),
        ("Arabic 1000 - Arabic 800", "arabic_1000_minus_arabic_800", "mrr_at_5"),
    ]
    lines = [
        "\\begin{tabular}{llrrr}",
        "\\toprule",
        "Comparison & Metric & $\\Delta$ & 95\\% CI low & 95\\% CI high \\\\",
        "\\midrule",
    ]
    for label, key, metric in rows:
        item = boot[key]["metrics"][metric] if "metrics" in boot[key] else boot[key][metric]
        lines.append(
            f"{label} & {metric.replace('recall_at_5', 'R@5').replace('mrr_at_5', 'MRR@5').replace('precision_at_5', 'P@5')} & "
            f"{item['observed_diff']:+.4f} & {item['ci95_low']:+.4f} & "
            f"{item['ci95_high']:+.4f} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("bootstrap.tex", lines)


def overlap_table(overlap: dict) -> None:
    groups = overlap["quartile_groups"]
    labels = ("Q1 low coverage", "Q2", "Q3", "Q4 high coverage")
    lines = [
        "\\begin{tabular}{lrrrr}",
        "\\toprule",
        "Arm & "
        + " & ".join(f"{label} (n={groups[label]['n']})" for label in labels)
        + " \\\\",
        "\\midrule",
    ]
    for arm_label, arm_key in (
        ("BM25-only", "bm25_only"),
        ("RRF 1:1", "rrf_1_1"),
        ("Semantic-only", "semantic_only"),
    ):
        values = " & ".join(
            f"{overlap['arms'][arm_key][label]['recall_at_5']:.4f}"
            for label in labels
        )
        lines.append(f"{arm_label} & {values} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write_table("overlap.tex", lines)


def dat_files(summary: dict, overlap: dict) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    arms = [
        ("BM25", "bm25_only"),
        ("RRF1:3", "rrf_1_3"),
        ("RRF1:2", "rrf_1_2"),
        ("RRF1:1", "rrf_1_1"),
        ("Rerank", "rrf_1_1_rerank"),
        ("RRF2:1", "rrf_2_1"),
        ("Semantic", "semantic_only"),
    ]
    (FIG / "ablations.dat").write_text(
        "\n".join(
            f"{i} {summary['ablations'][key]['recall_at_5']:.4f} {summary['ablations'][key]['mrr_at_5']:.4f}"
            for i, (_, key) in enumerate(arms)
        )
        + "\n",
        encoding="utf-8",
    )
    (FIG / "ablations_labels.tex").write_text(
        "\\def\\AblationLabels{" + ",".join(label for label, _ in arms) + "}\n",
        encoding="utf-8",
    )
    (FIG / "chunking.dat").write_text(
        "\n".join(
            [
                f"0 {summary['matched_chunking']['baseline_800_vs_arabic_800']['arabic_800']['recall_at_5']:.4f} {summary['matched_chunking']['baseline_800_vs_arabic_800']['arabic_800']['mrr_at_5']:.4f}",
                f"1 {summary['matched_chunking']['baseline_800_vs_arabic_800']['baseline_800']['recall_at_5']:.4f} {summary['matched_chunking']['baseline_800_vs_arabic_800']['baseline_800']['mrr_at_5']:.4f}",
                f"2 {summary['matched_chunking']['arabic_1000_vs_arabic_800']['arabic_1000']['recall_at_5']:.4f} {summary['matched_chunking']['arabic_1000_vs_arabic_800']['arabic_1000']['mrr_at_5']:.4f}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (FIG / "lexical_overlap.dat").write_text(
        "\n".join(
            f"{i} {overlap['arms']['bm25_only'][q]['recall_at_5']:.4f} "
            f"{overlap['arms']['semantic_only'][q]['recall_at_5']:.4f} "
            f"{overlap['arms']['rrf_1_1'][q]['recall_at_5']:.4f}"
            for i, q in enumerate(
                ("Q1 low coverage", "Q2", "Q3", "Q4 high coverage")
            )
        )
        + "\n",
        encoding="utf-8",
    )
    (FIG / "branch.dat").write_text(
        "\n".join(
            f"{i} {item['recall_at_5']:.4f}"
            for i, item in enumerate(
                sorted(
                    summary["breakdowns_rrf_1_1"]["branch"].values(),
                    key=lambda x: x["recall_at_5"],
                )
            )
        )
        + "\n",
        encoding="utf-8",
    )


def main() -> int:
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    boot = json.loads(BOOT.read_text(encoding="utf-8"))
    overlap = json.loads(OVERLAP.read_text(encoding="utf-8"))
    relaxed = json.loads(RELAXED.read_text(encoding="utf-8"))
    main_table(summary)
    ablation_table(summary)
    chunking_table(summary, relaxed)
    branch_table(summary)
    question_type_table(summary)
    source_type_table(summary)
    bootstrap_table(boot)
    overlap_table(overlap)
    dat_files(summary, overlap)
    print(f"wrote LaTeX tables to {OUT}")
    print(f"wrote pgfplots data to {FIG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
