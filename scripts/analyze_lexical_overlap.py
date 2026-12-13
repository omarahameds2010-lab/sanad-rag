"""Explain the BM25-vs-semantic result with a lexical-overlap analysis.

For every Benchmark v1 question we compute the token Jaccard overlap between
the normalized question and its labeled chunk, split the questions into
quartiles, and report each retrieval arm per quartile. This is a diagnostic,
not a new benchmark: the labels and the frozen run are unchanged.

Reads  : paper/results/benchmark_v1_analysis.json
Writes : paper/results/lexical_overlap.json
         paper/results/lexical_overlap.md
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from remap_golden_ids import chunk_golden_sources, load_golden  # noqa: E402

from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402

RAW = ROOT / "paper" / "results" / "benchmark_v1_analysis.json"
OUT_JSON = ROOT / "paper" / "results" / "lexical_overlap.json"
OUT_MD = ROOT / "paper" / "results" / "lexical_overlap.md"
GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"


def tokens(text: str) -> set[str]:
    return {token for token in normalize_for_retrieval(text).split() if token}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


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
    }


def main() -> int:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    golden = load_golden(GOLDEN)
    chunks = chunk_golden_sources(
        golden, chunker="arabic", max_chunk_chars=800, overlap_sentences=1
    )
    overlap = {}
    for question in golden["questions"]:
        gold_chunk_id = question["relevant_chunk_ids"][0]
        source_id, _, index = gold_chunk_id.partition("::")
        gold_text = chunks[source_id][int(index)]
        overlap[question["id"]] = round(
            jaccard(tokens(question["question"]), tokens(gold_text)), 4
        )

    values = sorted(overlap.values())
    q1 = statistics.quantiles(values, n=4)[0]
    q2 = statistics.quantiles(values, n=4)[1]
    q3 = statistics.quantiles(values, n=4)[2]

    def quartile(value: float) -> str:
        if value <= q1:
            return "Q1 low overlap"
        if value <= q2:
            return "Q2"
        if value <= q3:
            return "Q3"
        return "Q4 high overlap"

    arms = raw["arms"]["arabic_800"]["configs"]
    result: dict = {
        "quartile_cutoffs": {"q1": round(q1, 4), "q2": round(q2, 4), "q3": round(q3, 4)},
        "arms": {},
    }
    for arm_name in ("bm25_only", "semantic_only", "rrf_1_1", "rrf_1_2"):
        groups: dict[str, list[dict]] = defaultdict(list)
        for row in arms[arm_name]["rows"]:
            groups[quartile(overlap[row["id"]])].append(row)
        result["arms"][arm_name] = {
            name: aggregate(items) for name, items in sorted(groups.items())
        }

    result["overlap_by_question"] = overlap
    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Lexical overlap analysis",
        "",
        "Question-to-gold-chunk token Jaccard quartiles.",
        "",
        "| Arm | Quartile | N | P@5 | R@5 | MRR@5 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for arm_name, groups in result["arms"].items():
        for name, item in groups.items():
            lines.append(
                f"| {arm_name} | {name} | {item['n']} | "
                f"{item['precision_at_5']:.4f} | {item['recall_at_5']:.4f} | "
                f"{item['mrr_at_5']:.4f} |"
            )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    for arm_name, groups in result["arms"].items():
        print(arm_name, {name: (item["n"], item["recall_at_5"]) for name, item in groups.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
