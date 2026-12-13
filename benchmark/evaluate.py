"""Score retrieval predictions against SANAD-Bench v1.

No third-party dependencies. Reads the public benchmark JSONL and a
predictions JSONL of the form ``{"id": "q001", "retrieved_chunk_ids": [...]}``,
then reports Precision@k, Recall@k, MRR@k and Hit@k, overall and by split,
branch, source type and question type.

Usage:
    python benchmark/evaluate.py
    python benchmark/evaluate.py --predictions my_predictions.jsonl --out results/my_run
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH = BENCH_DIR / "sanad_benchmark_v1.jsonl"
DEFAULT_PRED = BENCH_DIR / "baseline_predictions.jsonl"
DEFAULT_OUT = BENCH_DIR / "results" / "baseline"


def display_path(path: Path) -> str:
    """Keep public reports free of machine-specific absolute paths."""
    try:
        rel = path.resolve().relative_to(BENCH_DIR)
    except ValueError:
        return path.name
    # In the SANAD repository the package lives in benchmark/; in a standalone
    # Hugging Face download BENCH_DIR *is* the package root, so no prefix.
    if BENCH_DIR.name == "benchmark":
        return f"benchmark/{rel.as_posix()}"
    return rel.as_posix()


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_number}: invalid JSON: {exc}") from exc
    return rows


def score_one(retrieved: list[str], relevant: set[str], k: int) -> dict:
    top = retrieved[:k]
    hits = sum(1 for chunk_id in top if chunk_id in relevant)
    first_rank = next(
        (rank + 1 for rank, chunk_id in enumerate(top) if chunk_id in relevant), None
    )
    return {
        "precision": hits / len(top) if top else 0.0,
        "recall": hits / len(relevant) if relevant else 0.0,
        "hit": 1.0 if hits else 0.0,
        "mrr": 1.0 / first_rank if first_rank else 0.0,
    }


def aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    return {
        "n": len(rows),
        "precision_at_k": round(sum(r["precision"] for r in rows) / len(rows), 4),
        "recall_at_k": round(sum(r["recall"] for r in rows) / len(rows), 4),
        "hit_rate_at_k": round(sum(r["hit"] for r in rows) / len(rows), 4),
        "mrr_at_k": round(sum(r["mrr"] for r in rows) / len(rows), 4),
    }


def grouped(rows: list[dict], key: str) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[str(row[key])].append(row)
    return {name: aggregate(items) for name, items in sorted(groups.items())}


def markdown(report: dict, k: int) -> str:
    lines = [
        f"# SANAD-Bench v1 evaluation ({report['predictions']})",
        "",
        f"Predictions: `{report['predictions']}`  ",
        f"Benchmark: `{report['benchmark']}`  ",
        f"k = {k}",
        "",
        "## Overall",
        "",
        "| Split | N | Precision@k | Recall@k | Hit@k | MRR@k |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in ("all", "dev", "test"):
        item = report["overall"].get(split)
        if item is None:
            continue
        lines.append(
            f"| {split} | {item['n']} | {item['precision_at_k']:.4f} | "
            f"{item['recall_at_k']:.4f} | {item['hit_rate_at_k']:.4f} | "
            f"{item['mrr_at_k']:.4f} |"
        )
    for title, key in (
        ("Branch", "branches"),
        ("Question type", "question_types"),
        ("Source type", "source_types"),
    ):
        lines += [
            "",
            f"## {title}",
            "",
            "| Group | N | Precision@k | Recall@k | Hit@k | MRR@k |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for name, item in report[key].items():
            lines.append(
                f"| {name} | {item['n']} | {item['precision_at_k']:.4f} | "
                f"{item['recall_at_k']:.4f} | {item['hit_rate_at_k']:.4f} | "
                f"{item['mrr_at_k']:.4f} |"
            )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCH)
    parser.add_argument("--predictions", type=Path, default=DEFAULT_PRED)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    if not args.predictions.exists():
        raise SystemExit(
            f"missing predictions: {args.predictions}\n"
            "Expected JSONL rows: {\"id\": \"q001\", \"retrieved_chunk_ids\": [...]}"
        )

    benchmark = load_jsonl(args.benchmark)
    predictions = load_jsonl(args.predictions)
    by_id = {row["id"]: row for row in predictions}
    if len(by_id) != len(predictions):
        raise SystemExit("duplicate prediction ids")

    missing = [row["id"] for row in benchmark if row["id"] not in by_id]
    extra = sorted(set(by_id) - {row["id"] for row in benchmark})
    if missing:
        raise SystemExit(f"missing predictions for {len(missing)} questions: {missing[:5]}")
    if extra:
        print(f"[WARN] {len(extra)} prediction ids are not in the benchmark: {extra[:5]}")

    scored = []
    for row in benchmark:
        retrieved = by_id[row["id"]].get("retrieved_chunk_ids", [])
        if not isinstance(retrieved, list) or not all(
            isinstance(chunk_id, str) for chunk_id in retrieved
        ):
            raise SystemExit(f"{row['id']}: retrieved_chunk_ids must be a list of strings")
        result = score_one(retrieved, set(row["relevant_chunk_ids"]), args.k)
        scored.append({**row, **result})

    report = {
        "benchmark": display_path(args.benchmark),
        "predictions": display_path(args.predictions),
        "k": args.k,
        "overall": {
            "all": aggregate(scored),
            "dev": aggregate([r for r in scored if r["split"] == "dev"]),
            "test": aggregate([r for r in scored if r["split"] == "test"]),
        },
        "branches": grouped(scored, "branch"),
        "question_types": grouped(scored, "question_type"),
        "source_types": grouped(scored, "source_type"),
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    (args.out.with_suffix(".json")).write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.out.with_suffix(".md")).write_text(markdown(report, args.k), encoding="utf-8")

    print(markdown(report, args.k))
    print(f"[INFO] wrote {args.out.with_suffix('.json')}")
    print(f"[INFO] wrote {args.out.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
