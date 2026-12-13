"""Turn the raw Benchmark v1 analysis into paper-ready tables.

Reads ``paper/results/benchmark_v1_analysis.json`` and writes
``paper/results/benchmark_v1_summary.json`` plus a Markdown table file.
All values are computed from per-question rows; nothing is typed by hand.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "paper" / "results" / "benchmark_v1_analysis.json"
OUT_JSON = ROOT / "paper" / "results" / "benchmark_v1_summary.json"
OUT_MD = ROOT / "paper" / "results" / "benchmark_v1_tables.md"
BENCH = ROOT / "benchmark" / "sanad_benchmark_v1.jsonl"
SPLIT_BY_SOURCE_ID = {
    row["source_question_id"]: row["split"]
    for row in (
        json.loads(line)
        for line in BENCH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
}


def aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    n = len(rows)
    return {
        "n": n,
        "precision_at_5": round(sum(r["precision_at_5"] for r in rows) / n, 4),
        "recall_at_5": round(sum(r["recall_at_5"] for r in rows) / n, 4),
        "mrr_at_5": round(sum(r["mrr_at_5"] for r in rows) / n, 4),
        "hit_rate_at_5": round(sum(r["hit_at_5"] for r in rows) / n, 4),
        "evidence_hit_rate_at_5": round(
            sum(r["evidence_hit_at_5"] for r in rows) / n, 4
        ),
        "zero_hit_questions": sum(1 for r in rows if not r["hit_at_5"]),
    }


def grouped(rows: list[dict], key: str) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[str(row[key])].append(row)
    return {name: aggregate(items) for name, items in sorted(groups.items())}


def source_type_group(rows: list[dict]) -> dict:
    groups = grouped(rows, "generated_source")
    return {
        "curated": groups.get("False", {"n": 0}),
        "generated": groups.get("True", {"n": 0}),
    }


def split_of(row: dict) -> str:
    return SPLIT_BY_SOURCE_ID[row["id"]]


def main() -> int:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    main_arm = raw["arms"]["arabic_800"]
    configs = main_arm["configs"]
    rows_1_1 = configs["rrf_1_1"]["rows"]
    rows_bm25 = configs["bm25_only"]["rows"]
    rows_1_2 = configs["rrf_1_2"]["rows"]
    rows_rerank = configs["rrf_1_1_rerank"]["rows"]

    for row in rows_1_1:
        row["split"] = split_of(row)
    for row in rows_bm25:
        row["split"] = split_of(row)
    for row in rows_1_2:
        row["split"] = split_of(row)
    for row in rows_rerank:
        row["split"] = split_of(row)

    summary: dict = {
        "main": {
            "all": aggregate(rows_1_1),
            "dev": aggregate([r for r in rows_1_1 if r["split"] == "dev"]),
            "test": aggregate([r for r in rows_1_1 if r["split"] == "test"]),
        },
        "ablations": {
            name: aggregate(config["rows"]) for name, config in configs.items()
        },
        "ablations_by_split": {
            name: {
                "dev": aggregate([r for r in config["rows"] if split_of(r) == "dev"]),
                "test": aggregate([r for r in config["rows"] if split_of(r) == "test"]),
            }
            for name, config in configs.items()
        },
        "breakdowns_rrf_1_1": {
            "branch": grouped(rows_1_1, "branch"),
            "question_type": grouped(rows_1_1, "question_type"),
            "source_type": source_type_group(rows_1_1),
        },
        "breakdowns_bm25_only": {
            "branch": grouped(rows_bm25, "branch"),
            "question_type": grouped(rows_bm25, "question_type"),
            "source_type": source_type_group(rows_bm25),
        },
        "chunking": {
            "arabic_800": {
                "n_chunks": main_arm["n_chunks"],
                "n_questions": main_arm["n_questions_evaluated"],
                "remap_failures": main_arm["n_remap_failures"],
                "rrf_1_1": aggregate(rows_1_1),
            },
            "baseline_800": {
                "n_chunks": raw["arms"]["baseline_800"]["n_chunks"],
                "n_questions": raw["arms"]["baseline_800"]["n_questions_evaluated"],
                "remap_failures": raw["arms"]["baseline_800"]["n_remap_failures"],
                "rrf_1_1": aggregate(
                    raw["arms"]["baseline_800"]["configs"]["rrf_1_1"]["rows"]
                ),
            },
            "arabic_1000": {
                "n_chunks": raw["arms"]["arabic_1000"]["n_chunks"],
                "n_questions": raw["arms"]["arabic_1000"]["n_questions_evaluated"],
                "remap_failures": raw["arms"]["arabic_1000"]["n_remap_failures"],
                "rrf_1_1": aggregate(
                    raw["arms"]["arabic_1000"]["configs"]["rrf_1_1"]["rows"]
                ),
            },
        },
        "errors": {
            "rrf_1_1_zero_hit": [
                {
                    "id": row["id"],
                    "question": row["question"],
                    "question_type": row["question_type"],
                    "branch": row["branch"],
                    "source_id": row["source_id"],
                    "retrieved": row["retrieved"],
                }
                for row in rows_1_1
                if not row["hit_at_5"]
            ],
            "bm25_only_zero_hit": [
                {
                    "id": row["id"],
                    "question": row["question"],
                    "question_type": row["question_type"],
                    "branch": row["branch"],
                    "source_id": row["source_id"],
                    "retrieved": row["retrieved"],
                }
                for row in rows_bm25
                if not row["hit_at_5"]
            ],
        },
        "changes_1_2_vs_1_1": {
            "improved": [
                {
                    "id": row["id"],
                    "question": row["question"],
                    "old_mrr": next(
                        r["mrr_at_5"] for r in rows_1_1 if r["id"] == row["id"]
                    ),
                    "new_mrr": row["mrr_at_5"],
                }
                for row in rows_1_2
                if row["mrr_at_5"]
                > next(r["mrr_at_5"] for r in rows_1_1 if r["id"] == row["id"])
            ],
            "worsened": [
                {
                    "id": row["id"],
                    "question": row["question"],
                    "old_mrr": next(
                        r["mrr_at_5"] for r in rows_1_1 if r["id"] == row["id"]
                    ),
                    "new_mrr": row["mrr_at_5"],
                }
                for row in rows_1_2
                if row["mrr_at_5"]
                < next(r["mrr_at_5"] for r in rows_1_1 if r["id"] == row["id"])
            ],
        },
        "duplicate_question_texts": [
            {
                "question": question,
                "ids": [r["id"] for r in rows_1_1 if r["question"] == question],
            }
            for question, count in Counter(r["question"] for r in rows_1_1).items()
            if count > 1
        ],
    }

    # Matched chunking comparison: the subset where both arms have labels.
    def matched(base_arm: str) -> dict:
        base_rows = raw["arms"][base_arm]["configs"]["rrf_1_1"]["rows"]
        base_ids = {r["id"] for r in base_rows}
        arabic_subset = [r for r in rows_1_1 if r["id"] in base_ids]
        return {
            "n_matched": len(base_ids),
            "arabic_800": aggregate(arabic_subset),
            base_arm: aggregate(base_rows),
        }

    summary["matched_chunking"] = {
        "baseline_800_vs_arabic_800": matched("baseline_800"),
        "arabic_1000_vs_arabic_800": matched("arabic_1000"),
    }

    OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    def table(title: str, values: dict) -> list[str]:
        lines = [
            f"### {title}",
            "",
            "| Arm | N | P@5 | R@5 | MRR@5 | Hit@5 | Evidence-hit@5 | Zero-hit |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for name, item in values.items():
            lines.append(
                f"| {name} | {item['n']} | {item['precision_at_5']:.4f} | "
                f"{item['recall_at_5']:.4f} | {item['mrr_at_5']:.4f} | "
                f"{item['hit_rate_at_5']:.4f} | {item['evidence_hit_rate_at_5']:.4f} | "
                f"{item['zero_hit_questions']} |"
            )
        return [*lines, ""]

    md = ["# SANAD-Bench v1 generated tables", ""]
    md += table("Main benchmark (stored labels)", {
        "all": summary["main"]["all"],
        "dev (61)": summary["main"]["dev"],
        "test (258)": summary["main"]["test"],
    })
    md += table("Retrieval ablations (all 319)", summary["ablations"])
    md += table("Chunking (matched subsets)", {
        "arabic 800 (matched)": summary["matched_chunking"]["baseline_800_vs_arabic_800"]["arabic_800"],
        "baseline 800": summary["matched_chunking"]["baseline_800_vs_arabic_800"]["baseline_800"],
        "arabic 800 (matched 1000)": summary["matched_chunking"]["arabic_1000_vs_arabic_800"]["arabic_800"],
        "arabic 1000": summary["matched_chunking"]["arabic_1000_vs_arabic_800"]["arabic_1000"],
    })
    for key, title in (
        ("branch", "Branch breakdown (RRF 1:1)"),
        ("question_type", "Question-type breakdown (RRF 1:1)"),
        ("source_type", "Source-type breakdown (RRF 1:1)"),
    ):
        md += table(title, summary["breakdowns_rrf_1_1"][key])
    OUT_MD.write_text("\n".join(md), encoding="utf-8")

    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(f"zero-hit RRF 1:1: {len(summary['errors']['rrf_1_1_zero_hit'])}")
    print(f"zero-hit BM25-only: {len(summary['errors']['bm25_only_zero_hit'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
