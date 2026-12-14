"""Explain the BM25-vs-semantic result with a question-term coverage analysis.

For every Benchmark v1 question we compute the fraction of content tokens in
the normalized question that occur in its labeled chunk. Questions are split
into four equal-sized groups by that coverage (ties broken by question ID),
and each retrieval arm is reported per group.

The old token-Jaccard diagnostic is kept under ``jaccard_reference`` for
transparency. Jaccard is mechanically deflated by a long labeled chunk, so it
is not the primary metric here.

Reads  : paper/results/benchmark_v1_analysis.json
Writes : paper/results/lexical_overlap.json
         paper/results/lexical_overlap.md
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from remap_golden_ids import chunk_golden_sources, load_golden  # noqa: E402

from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402
from src.learning.recall import ARABIC_STOPWORDS  # noqa: E402

RAW = ROOT / "paper" / "results" / "benchmark_v1_analysis.json"
OUT_JSON = ROOT / "paper" / "results" / "lexical_overlap.json"
OUT_MD = ROOT / "paper" / "results" / "lexical_overlap.md"
GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
GROUP_LABELS = (
    "Q1 low coverage",
    "Q2",
    "Q3",
    "Q4 high coverage",
)
JACCARD_LABELS = (
    "Q1 low overlap",
    "Q2",
    "Q3",
    "Q4 high overlap",
)
TOKEN_PATTERN = re.compile(r"[^\W_]+", flags=re.UNICODE)


def tokens(text: str) -> set[str]:
    """Tokenize like the BM25 index (letters/digits, no punctuation)."""
    return set(TOKEN_PATTERN.findall(normalize_for_retrieval(text)))


def content_tokens(text: str) -> set[str]:
    question_tokens = tokens(text)
    content = {
        token for token in question_tokens if token not in ARABIC_STOPWORDS
    }
    return content or question_tokens


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def question_coverage(question: str, chunk: str) -> float:
    question_tokens = content_tokens(question)
    if not question_tokens:
        return 0.0
    return len(question_tokens & tokens(chunk)) / len(question_tokens)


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


def quartile_groups(
    values: dict[str, float], labels: tuple[str, ...] = GROUP_LABELS
) -> dict[str, list[str]]:
    """Equal-sized groups sorted by value; ties are broken by question ID."""
    ordered = sorted(values, key=lambda question_id: (values[question_id], question_id))
    n = len(ordered)
    return {
        label: ordered[index * n // 4 : (index + 1) * n // 4]
        for index, label in enumerate(labels)
    }


def group_metadata(
    values: dict[str, float], groups: dict[str, list[str]]
) -> dict[str, dict]:
    return {
        label: {
            "n": len(group),
            "min": round(min(values[qid] for qid in group), 4),
            "max": round(max(values[qid] for qid in group), 4),
        }
        for label, group in groups.items()
    }


def arms_by_group(
    arms: dict, groups: dict[str, list[str]], arm_names: tuple[str, ...]
) -> dict:
    result: dict = {}
    for arm_name in arm_names:
        rows_by_id = {row["id"]: row for row in arms[arm_name]["rows"]}
        result[arm_name] = {
            label: aggregate([rows_by_id[qid] for qid in group])
            for label, group in groups.items()
        }
    return result


def main() -> int:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    golden = load_golden(GOLDEN)
    chunks = chunk_golden_sources(
        golden, chunker="arabic", max_chunk_chars=800, overlap_sentences=1
    )
    coverage: dict[str, float] = {}
    jaccard_values: dict[str, float] = {}
    for question in golden["questions"]:
        gold_chunk_id = question["relevant_chunk_ids"][0]
        source_id, _, index = gold_chunk_id.partition("::")
        gold_text = chunks[source_id][int(index)]
        coverage[question["id"]] = round(
            question_coverage(question["question"], gold_text), 4
        )
        jaccard_values[question["id"]] = round(
            jaccard(tokens(question["question"]), tokens(gold_text)), 4
        )

    arms = raw["arms"]["arabic_800"]["configs"]
    arm_names = ("bm25_only", "semantic_only", "rrf_1_1", "rrf_1_2")
    groups = quartile_groups(coverage)
    result: dict = {
        "metric": {
            "name": "question_term_coverage",
            "definition": (
                "fraction of content tokens in the normalized question that "
                "occur in the labeled chunk; tokens use the BM25 regex and "
                "Arabic function words are removed"
            ),
            "quartile_method": (
                "four equal-sized groups sorted by coverage; ties broken by "
                "question ID"
            ),
        },
        "quartile_groups": group_metadata(coverage, groups),
        "arms": arms_by_group(arms, groups, arm_names),
        "coverage_distribution": {
            "n": len(coverage),
            "mean": round(sum(coverage.values()) / len(coverage), 4),
            "median": round(statistics.median(coverage.values()), 4),
            "full_coverage_count": sum(1 for value in coverage.values() if value == 1.0),
            "full_coverage_fraction": round(
                sum(1 for value in coverage.values() if value == 1.0) / len(coverage), 4
            ),
        },
        "coverage_by_question": coverage,
        "jaccard_reference": {
            "quartile_groups": {},
            "arms": {},
            "by_question": jaccard_values,
        },
    }

    tail_ids = {qid for qid, value in coverage.items() if value <= 0.25}
    if tail_ids:
        result["low_coverage_tail"] = {
            "threshold": 0.25,
            "n": len(tail_ids),
            "arms": {
                arm_name: aggregate(
                    [row for row in arms[arm_name]["rows"] if row["id"] in tail_ids]
                )
                for arm_name in arm_names
            },
        }

    jaccard_groups = quartile_groups(jaccard_values, JACCARD_LABELS)
    result["jaccard_reference"]["quartile_groups"] = group_metadata(
        jaccard_values, jaccard_groups
    )
    result["jaccard_reference"]["arms"] = arms_by_group(
        arms, jaccard_groups, arm_names
    )

    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Question-term coverage analysis",
        "",
        "Coverage is the fraction of content tokens in the normalized question",
        "that occur in the labeled chunk. Groups are equal-sized and sorted by",
        "coverage (ties by question ID).",
        "",
        "| Arm | Group | N | P@5 | R@5 | MRR@5 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for arm_name, arm_groups in result["arms"].items():
        for label, item in arm_groups.items():
            lines.append(
                f"| {arm_name} | {label} | {item['n']} | "
                f"{item['precision_at_5']:.4f} | {item['recall_at_5']:.4f} | "
                f"{item['mrr_at_5']:.4f} |"
            )
    tail = result.get("low_coverage_tail", {})
    if tail:
        lines += [
            "",
            f"Low-coverage tail (<= {tail['threshold']:.2f}, n={tail['n']}):",
            "",
            "| Arm | R@5 | MRR@5 |",
            "|---|---:|---:|",
        ]
        for arm_name, item in tail["arms"].items():
            lines.append(
                f"| {arm_name} | {item['recall_at_5']:.4f} | {item['mrr_at_5']:.4f} |"
            )
    lines += [
        "",
        "## Jaccard reference (legacy diagnostic)",
        "",
        "| Arm | Group | N | R@5 | MRR@5 |",
        "|---|---|---:|---:|---:|",
    ]
    for arm_name, arm_groups in result["jaccard_reference"]["arms"].items():
        for label, item in arm_groups.items():
            lines.append(
                f"| {arm_name} | {label} | {item['n']} | "
                f"{item['recall_at_5']:.4f} | {item['mrr_at_5']:.4f} |"
            )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    for arm_name, arm_groups in result["arms"].items():
        print(
            arm_name,
            {
                label: (item["n"], item["recall_at_5"])
                for label, item in arm_groups.items()
            },
        )
    if tail:
        print(
            "low-coverage tail",
            tail["n"],
            {
                arm_name: item["recall_at_5"]
                for arm_name, item in tail["arms"].items()
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
