"""Paired bootstrap comparisons for the Benchmark v1 retrieval arms.

The benchmark is a fixed set of questions; the bootstrap resamples questions
(not documents) to estimate how stable a metric difference is. This is a
descriptive stability check, not a claim about unseen corpora.

Writes: paper/results/bootstrap.json
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "paper" / "results" / "benchmark_v1_analysis.json"
OUT = ROOT / "paper" / "results" / "bootstrap.json"
SEED = 20261213
N_BOOT = 10_000


def pairs(rows_a: list[dict], rows_b: list[dict], metric: str) -> list[tuple[float, float]]:
    b = {row["id"]: row[metric] for row in rows_b}
    return [(row[metric], b[row["id"]]) for row in rows_a]


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def bootstrap_diff(values: list[tuple[float, float]], rng: random.Random) -> dict:
    n = len(values)
    observed = mean([a for a, _ in values]) - mean([b for _, b in values])
    diffs = []
    for _ in range(N_BOOT):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        diffs.append(mean([a for a, _ in sample]) - mean([b for _, b in sample]))
    diffs.sort()
    return {
        "n_pairs": n,
        "observed_diff": round(observed, 4),
        "ci95_low": round(diffs[int(0.025 * N_BOOT)], 4),
        "ci95_high": round(diffs[int(0.975 * N_BOOT)], 4),
        "bootstrap_mean": round(mean(diffs), 4),
        "n_bootstrap": N_BOOT,
        "seed": SEED,
    }


def main() -> int:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    arms = raw["arms"]
    main = arms["arabic_800"]["configs"]

    result: dict = {}
    rng = random.Random(SEED)
    comparisons = [
        ("bm25_only_minus_rrf_1_1", "bm25_only", "rrf_1_1"),
        ("rrf_1_2_minus_rrf_1_1", "rrf_1_2", "rrf_1_1"),
        ("rerank_minus_rrf_1_1", "rrf_1_1_rerank", "rrf_1_1"),
        ("semantic_only_minus_rrf_1_1", "semantic_only", "rrf_1_1"),
    ]
    for name, arm_a, arm_b in comparisons:
        result[name] = {}
        for metric in ("recall_at_5", "mrr_at_5", "precision_at_5"):
            result[name][metric] = bootstrap_diff(
                pairs(main[arm_a]["rows"], main[arm_b]["rows"], metric), rng
            )

    # Matched chunking comparisons.
    baseline_rows = arms["baseline_800"]["configs"]["rrf_1_1"]["rows"]
    baseline_ids = {row["id"] for row in baseline_rows}
    arabic_for_baseline = [
        row for row in main["rrf_1_1"]["rows"] if row["id"] in baseline_ids
    ]
    arabic_1000_rows = arms["arabic_1000"]["configs"]["rrf_1_1"]["rows"]
    arabic_1000_ids = {row["id"] for row in arabic_1000_rows}
    arabic_800_for_1000 = [
        row for row in main["rrf_1_1"]["rows"] if row["id"] in arabic_1000_ids
    ]

    chunking = {
        "arabic_800_minus_baseline_800": (
            arabic_for_baseline,
            baseline_rows,
            "arabic_800 minus baseline_800",
        ),
        "arabic_1000_minus_arabic_800": (
            arabic_1000_rows,
            arabic_800_for_1000,
            "arabic_1000 minus arabic_800",
        ),
    }
    for name, (rows_a, rows_b, label) in chunking.items():
        result[name] = {
            "n_pairs": len(rows_a),
            "comparison": label,
            "metrics": {},
        }
        for metric in ("recall_at_5", "mrr_at_5", "precision_at_5"):
            result[name]["metrics"][metric] = bootstrap_diff(
                pairs(rows_a, rows_b, metric), rng
            )

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    for name, item in result.items():
        if "metrics" in item:
            print(name, item["n_pairs"], item["metrics"]["recall_at_5"])
        else:
            print(name, item["recall_at_5"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
