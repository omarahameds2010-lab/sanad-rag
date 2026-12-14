"""Verify the semantic arm without Qdrant.

The paper's semantic baseline is a ``bge-m3`` run over 544 chunks. A reviewer
can reasonably ask whether the low Recall@5 is a vector-store or normalization
bug rather than a model result. This script recomputes the same ranking with a
brute-force cosine product over the same normalized chunk texts, bypassing
Qdrant entirely, and compares the top-5 lists with the stored semantic arm.

It also checks that chunk and query vectors are unit length and that
``embed`` and ``embed_query`` produce the same vector for bge-m3 (the model
has no asymmetric prefix in this project).

Reads  : data/golden_dataset/sanad_library_golden.json
         paper/results/benchmark_v1_analysis.json
Writes : paper/results/semantic_verification.json
         paper/results/semantic_verification.md
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from remap_golden_ids import chunk_golden_sources, load_golden  # noqa: E402

from src.embeddings.base import SentenceTransformerEmbedding  # noqa: E402
from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402

GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
ANALYSIS = ROOT / "paper" / "results" / "benchmark_v1_analysis.json"
OUT_JSON = ROOT / "paper" / "results" / "semantic_verification.json"
OUT_MD = ROOT / "paper" / "results" / "semantic_verification.md"
MODEL_NAME = "BAAI/bge-m3"
TOP_K = 5
COSINE_TOLERANCE = 1e-5


def aggregate(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "n": n,
        "precision_at_5": round(sum(r["precision_at_5"] for r in rows) / n, 4),
        "recall_at_5": round(sum(r["recall_at_5"] for r in rows) / n, 4),
        "hit_rate_at_5": round(sum(r["hit_at_5"] for r in rows) / n, 4),
        "mrr_at_5": round(sum(r["mrr_at_5"] for r in rows) / n, 4),
        "zero_hit_questions": sum(1 for r in rows if not r["hit_at_5"]),
    }


def score_one(retrieved: list[str], relevant: set[str]) -> dict:
    top = retrieved[:TOP_K]
    hits = sum(1 for chunk_id in top if chunk_id in relevant)
    first_rank = next(
        (index + 1 for index, chunk_id in enumerate(top) if chunk_id in relevant),
        None,
    )
    return {
        "precision_at_5": round(hits / len(top), 4) if top else 0.0,
        "recall_at_5": round(hits / len(relevant), 4) if relevant else 0.0,
        "hit_at_5": 1 if hits else 0,
        "mrr_at_5": round(1.0 / first_rank, 4) if first_rank else 0.0,
        "first_relevant_rank": first_rank,
        "retrieved": top,
    }


def cosine(left: np.ndarray, right: np.ndarray) -> float:
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    return float(np.dot(left, right) / denominator) if denominator else 0.0


def main() -> int:
    analysis = json.loads(ANALYSIS.read_text(encoding="utf-8"))
    stored_rows = analysis["arms"]["arabic_800"]["configs"]["semantic_only"]["rows"]
    stored_by_id = {row["id"]: row for row in stored_rows}
    golden = load_golden(GOLDEN)
    questions = golden["questions"]
    chunks = chunk_golden_sources(
        golden,
        chunker="arabic",
        max_chunk_chars=800,
        overlap_sentences=1,
    )

    chunk_ids: list[str] = []
    chunk_texts: list[str] = []
    for source_id, source_chunks in chunks.items():
        for index, text in enumerate(source_chunks):
            chunk_ids.append(f"{source_id}::{index}")
            chunk_texts.append(normalize_for_retrieval(text))
    query_texts = [normalize_for_retrieval(question["question"]) for question in questions]

    model = SentenceTransformerEmbedding(MODEL_NAME)
    chunk_vectors = np.asarray(model.embed(chunk_texts), dtype=np.float32)
    query_vectors = np.asarray(model.embed(query_texts), dtype=np.float32)

    chunk_norms = np.linalg.norm(chunk_vectors, axis=1)
    query_norms = np.linalg.norm(query_vectors, axis=1)

    sample_indices = np.linspace(0, len(questions) - 1, num=8, dtype=int)
    same_encoding_cosines = []
    for index in sample_indices:
        text = query_texts[int(index)]
        batch_vector = np.asarray(model.embed([text])[0], dtype=np.float32)
        query_vector = np.asarray(model.embed_query(text), dtype=np.float32)
        same_encoding_cosines.append(cosine(batch_vector, query_vector))

    scores = query_vectors @ chunk_vectors.T
    top_indices = np.argsort(-scores, axis=1, kind="stable")[:, :TOP_K]
    retrieved_by_id = {
        question["id"]: [chunk_ids[int(index)] for index in row]
        for question, row in zip(questions, top_indices)
    }

    rows = []
    for question in questions:
        relevant = set(question["relevant_chunk_ids"])
        rows.append(
            {
                "id": question["id"],
                **score_one(retrieved_by_id[question["id"]], relevant),
            }
        )
    metrics = aggregate(rows)

    order_matches = 0
    set_matches = 0
    overlaps = []
    mismatches = []
    for row in rows:
        stored = stored_by_id[row["id"]]
        stored_retrieved = stored["retrieved"]
        if row["retrieved"] == stored_retrieved:
            order_matches += 1
        if set(row["retrieved"]) == set(stored_retrieved):
            set_matches += 1
        overlaps.append(len(set(row["retrieved"]) & set(stored_retrieved)) / TOP_K)
        if row["retrieved"] != stored_retrieved:
            mismatches.append(
                {
                    "id": row["id"],
                    "brute_force": row["retrieved"],
                    "stored": stored_retrieved,
                }
            )

    stored_metrics = aggregate(stored_rows)
    metric_deltas = {
        key: round(metrics[key] - stored_metrics[key], 4)
        for key in ("precision_at_5", "recall_at_5", "hit_rate_at_5", "mrr_at_5")
    }
    max_norm_error = float(
        max(
            np.max(np.abs(chunk_norms - 1.0)),
            np.max(np.abs(query_norms - 1.0)),
        )
    )
    result = {
        "model": MODEL_NAME,
        "dimensions": int(chunk_vectors.shape[1]),
        "n_chunks": len(chunk_ids),
        "n_questions": len(questions),
        "top_k": TOP_K,
        "cosine_definition": "normalized dot product, computed outside Qdrant",
        "normalization": (
            "normalize_for_retrieval applied to both chunk texts and question "
            "texts before encoding"
        ),
        "vector_norms": {
            "chunk_min": round(float(chunk_norms.min()), 6),
            "chunk_max": round(float(chunk_norms.max()), 6),
            "query_min": round(float(query_norms.min()), 6),
            "query_max": round(float(query_norms.max()), 6),
            "max_abs_error_from_one": round(max_norm_error, 8),
            "within_tolerance": max_norm_error <= COSINE_TOLERANCE,
        },
        "encoding_consistency": {
            "sample_size": len(same_encoding_cosines),
            "min_cosine_embed_vs_embed_query": round(min(same_encoding_cosines), 8),
            "max_abs_deviation_from_one": round(
                max(abs(value - 1.0) for value in same_encoding_cosines), 8
            ),
            "within_tolerance": all(
                abs(value - 1.0) <= COSINE_TOLERANCE for value in same_encoding_cosines
            ),
        },
        "comparison_with_stored_qdrant_arm": {
            "exact_order_matches": order_matches,
            "exact_set_matches": set_matches,
            "mean_top5_overlap": round(sum(overlaps) / len(overlaps), 4),
            "mismatches": mismatches,
        },
        "brute_force_metrics": metrics,
        "stored_metrics": stored_metrics,
        "metric_deltas_bruteforce_minus_stored": metric_deltas,
    }
    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# Semantic retrieval verification",
        "",
        f"Model: `{MODEL_NAME}` ({result['dimensions']}-d), "
        f"{result['n_chunks']} chunks, {result['n_questions']} questions.",
        "",
        "| Check | Result |",
        "|---|---:|",
        f"| Chunk vector norm range | {result['vector_norms']['chunk_min']:.6f}--{result['vector_norms']['chunk_max']:.6f} |",
        f"| Query vector norm range | {result['vector_norms']['query_min']:.6f}--{result['vector_norms']['query_max']:.6f} |",
        f"| Max norm error | {result['vector_norms']['max_abs_error_from_one']:.8f} |",
        f"| `embed` vs `embed_query` min cosine | {result['encoding_consistency']['min_cosine_embed_vs_embed_query']:.8f} |",
        f"| Exact top-5 order matches | {order_matches}/{len(questions)} |",
        f"| Exact top-5 set matches | {set_matches}/{len(questions)} |",
        f"| Mean top-5 overlap | {result['comparison_with_stored_qdrant_arm']['mean_top5_overlap']:.4f} |",
        "",
        "| Metric | Brute force | Stored Qdrant | Delta |",
        "|---|---:|---:|---:|",
    ]
    for key in ("precision_at_5", "recall_at_5", "mrr_at_5"):
        lines.append(
            f"| {key} | {metrics[key]:.4f} | {stored_metrics[key]:.4f} | "
            f"{metric_deltas[key]:+.4f} |"
        )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    print(
        "exact order",
        f"{order_matches}/{len(questions)}",
        "exact set",
        f"{set_matches}/{len(questions)}",
        "mean overlap",
        result["comparison_with_stored_qdrant_arm"]["mean_top5_overlap"],
    )
    print("brute force", metrics)
    print("stored", stored_metrics)
    print("max norm error", max_norm_error)
    print("min encoding cosine", min(same_encoding_cosines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
