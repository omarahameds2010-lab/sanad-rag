"""Write a readable audit of every zero-hit question in the frozen run.

This is a diagnostic, not a re-labeling. It prints the labeled evidence and the
actual top-5 so a human can see whether the miss is a retrieval failure, a
competing definition, or a label-granularity issue.

Reads  : paper/results/benchmark_v1_summary.json
Writes : paper/results/error_analysis.md
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "paper" / "results" / "benchmark_v1_summary.json"
BENCH = ROOT / "benchmark" / "sanad_benchmark_v1.jsonl"
OUT = ROOT / "paper" / "results" / "error_analysis.md"

CATEGORIES = {
    # Canonical RRF 1:1, 16 zero-hit questions.
    "balagha_b07": "competing_definition",
    "balagha_b08": "competing_definition",
    "balagha_b11": "competing_definition",
    "balagha_b12": "competing_definition",
    "balagha_b14": "multi_chunk_or_list",
    "balagha_b18": "competing_definition",
    "balagha_b25": "competing_definition",
    "balagha_b48": "competing_definition",
    "lugha_b10": "competing_definition",
    "lugha_b19": "lexical_distractor",
    "quran_b10": "competing_definition",
    "quran_b13": "competing_definition",
    "irab3": "label_granularity",
    "examnahw4": "competing_definition",
    "hadith_b03": "competing_definition",
    "arood_b15": "competing_definition",
    # BM25-only additions. ``arood_b15``, ``quran_b10``, ``lugha_b19`` and
    # ``irab3`` also miss in RRF 1:1 and keep the category above.
    "irab1": "competing_definition",
    "vocab1": "lexical_distractor",
    "adab_b05": "competing_definition",
    "arood_b04": "chunk_boundary_or_list",
    "arood_b22": "competing_definition",
    "adab_b16": "chunk_boundary_or_list",
    "balagha_b09": "competing_definition",
}


def main() -> int:
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    bench = [
        json.loads(line)
        for line in BENCH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_source_question = {row["source_question_id"]: row for row in bench}
    lines = [
        "# Zero-hit audit (manual reading)",
        "",
        "This file lists every zero-hit question in the frozen run. The category is",
        "a manual reading of the gold evidence and the retrieved top-5; it is not a",
        "new label and it is not used to change the benchmark.",
        "",
        "Categories: `competing_definition` (another chunk defines the same term),",
        "`lexical_distractor` (a generated bank entry outranks the curated source),",
        "`chunk_boundary_or_list` (the answer is a list or spans a boundary),",
        "`multi_chunk_or_list` (a valid answer is spread over more than one chunk),",
        "`label_granularity` (a valid example chunk is not the labeled rule chunk).",
        "",
    ]
    for key, title in (
        ("rrf_1_1_zero_hit", "Canonical RRF 1:1 (16 zero-hit)"),
        ("bm25_only_zero_hit", "BM25-only (11 zero-hit)"),
    ):
        rows = summary["errors"][key]
        lines += [
            f"## {title}",
            "",
            "| ID | Branch | Gold chunk | Retrieved top-5 | Category | Question |",
            "|---|---|---|---|---|---|",
        ]
        for row in rows:
            category = CATEGORIES.get(row["id"], "unclassified")
            retrieved = ", ".join(f"`{cid}`" for cid in row["retrieved"][:5])
            question = row["question"].replace("|", "\\|")
            gold = by_source_question.get(row["id"], {}).get(
                "relevant_chunk_ids", ["unknown"]
            )
            gold_text = ", ".join(f"`{cid}`" for cid in gold)
            lines.append(
                f"| `{row['id']}` | {row['branch']} | {gold_text} | "
                f"{retrieved} | {category} | {question} |"
            )
        lines.append("")

    lines += [
        "## Reading",
        "",
        "- Most misses are **competing definitions**: the same term appears in a generated",
        "  exam bank or a neighboring chunk, and the retriever ranks that chunk instead of",
        "  the labeled curated one.",
        "- `irab3` is a **label-granularity** case: the retrieved Quranic example contains",
        "  the pronoun and is educationally valid, but the label points to the general rule.",
        "- `arood_b04` and `adab_b16` are **list/boundary** cases: the answer is a list or",
        "  a long chunk, and the exact evidence is not ranked.",
        "- The distribution shifts between arms: RRF 1:1 misses mostly rhetoric (8), while",
        "  BM25-only misses mostly prosody (4). Fixing one branch can break another.",
        "",
        "The full per-question output is in `paper/results/benchmark_v1_analysis.json`.",
    ]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
