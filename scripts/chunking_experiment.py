"""Controlled chunking experiment on the golden set.

For every ``max_chunk_chars`` arm this script:

1. points the vector store at a fresh temporary Qdrant directory (the shared
   Docker collection at QDRANT_URL is never touched),
2. ingests every golden source document with the Arabic chunker at that size,
3. remaps the golden ``relevant_chunk_ids`` from the stored verbatim evidence
   (``scripts/remap_golden_ids.py``) and skips the arm if any question fails,
4. runs the retrieval-only evaluation harness (top_k=5) and records
   Precision@5, Recall@5, p50/p95 latency and the stored ``run_id``.

The halt rule is applied afterwards: a variant is adopted only if its
Precision@5 improves on the 800-char baseline and Recall@5 drops by at most
0.02. Every arm is written to ``docs/benchmark_results.md`` (and to a JSON
file) exactly as measured - no number is ever hand-typed.

Usage (from the repo root, embedding model already cached):

    HF_HUB_OFFLINE=1 EMBEDDING_MODEL=bge-m3 \
        .venv/Scripts/python.exe scripts/chunking_experiment.py --append-doc
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# Safety: this experiment must never reach the shared Docker Qdrant index.
os.environ.pop("QDRANT_URL", None)
# No model downloads: fail loudly instead of fetching if a model is missing.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from _models import get_embedding_model  # noqa: E402
from remap_golden_ids import apply_report, load_golden, remap_dataset  # noqa: E402

from src.evaluation.harness import run_evaluation  # noqa: E402
from src.ingestion.pipeline import ingest_document  # noqa: E402
from src.retrieval import vector_store  # noqa: E402
from src.retrieval.bm25_index import clear_bm25_cache  # noqa: E402

DEFAULT_GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
DEFAULT_SIZES = (500, 650, 800, 1000)
BASELINE_SIZE = 800
RECALL_TOLERANCE = 0.02
DEFAULT_JSON_OUT = ROOT / "data" / "experiments" / "chunking_experiment.json"
BENCHMARK_DOC = ROOT / "docs" / "benchmark_results.md"

# The live-collection baseline quoted in the task/benchmark doc, kept only for
# context: the apples-to-apples baseline is the 800-char arm re-measured here,
# because every arm runs on the same isolated collection.
LIVE_BASELINE = {
    "precision_at_k": 0.1902,
    "recall_at_k": 0.8689,
    "p50_latency_seconds": 0.234,
    "p95_latency_seconds": 0.382,
}


def _collection(embedding_model) -> str:
    return vector_store.collection_for_chunker("arabic", embedding_model.dimensions)


def run_arm(
    size: int,
    golden_data: dict,
    embedding_model,
    top_k: int,
    work_dir: Path,
) -> dict:
    """Ingest + remap + evaluate one chunk-size arm against a fresh Qdrant dir."""
    qdrant_dir = work_dir / f"qdrant-{size}"
    golden_copy = work_dir / f"golden_remapped_{size}.json"

    vector_store.reset_client_for_testing()
    vector_store.DEFAULT_LOCAL_PATH = str(qdrant_dir)
    clear_bm25_cache()

    arm: dict = {"max_chunk_chars": size}
    try:
        remapped = copy.deepcopy(golden_data)
        report = remap_dataset(remapped, chunker="arabic", max_chunk_chars=size)
        arm["remap"] = {
            "changed": len(report.changed),
            "ambiguous": len(report.ambiguous),
            "failed": len(report.failures),
        }
        for failure in report.failures:
            print(
                f"[FAIL] {size}: {failure.question_id}: {failure.errors}",
                file=sys.stderr,
            )
        if report.failures:
            arm["skipped"] = "remap failed for at least one question"
            return arm

        apply_report(remapped, report)
        golden_copy.write_text(
            json.dumps(remapped, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        started = time.perf_counter()
        for document in remapped["source_documents"]:
            result = ingest_document(
                source_id=document["source_id"],
                raw_text=document["text"],
                embedding_model=embedding_model,
                chunker_type="arabic",
                max_chunk_chars=size,
            )
            print(f"[INGEST {size}] {document['source_id']}: {result['n_chunks']} chunks")
        arm["ingest_seconds"] = round(time.perf_counter() - started, 1)

        client = vector_store.get_client()
        collection = _collection(embedding_model)
        arm["n_chunks"] = client.get_collection(collection).points_count

        metrics = run_evaluation(
            golden_dataset_path=str(golden_copy),
            embedding_model=embedding_model,
            llm=None,  # retrieval-only: pure retrieval latency, no generation
            config_name=f"chunk-{size}",
            top_k=top_k,
            chunker_type="arabic",
            enable_reranking=False,
            enable_query_expansion=False,
            ingest_sources=False,  # already ingested above at this exact size
            warmup=True,
        )
        arm["metrics"] = {
            key: metrics[key]
            for key in (
                "n_examples",
                "precision_at_k",
                "recall_at_k",
                "p50_latency_seconds",
                "p95_latency_seconds",
                "embedding_model",
                "run_id",
            )
        }
        return arm
    finally:
        clear_bm25_cache()
        vector_store.reset_client_for_testing()


def decide(arms: list[dict], baseline_size: int, tolerance: float) -> dict | None:
    """Apply the halt rule; return the winning arm (or None)."""
    baseline = next(
        arm
        for arm in arms
        if arm["max_chunk_chars"] == baseline_size and "metrics" in arm
    )
    base_precision = baseline["metrics"]["precision_at_k"]
    base_recall = baseline["metrics"]["recall_at_k"]

    qualified = []
    for arm in arms:
        if "metrics" not in arm or arm is baseline:
            continue
        metrics = arm["metrics"]
        if metrics["precision_at_k"] > base_precision and metrics["recall_at_k"] >= (
            base_recall - tolerance
        ):
            qualified.append(arm)
    qualified.sort(
        key=lambda arm: (
            -arm["metrics"]["precision_at_k"],
            -arm["metrics"]["recall_at_k"],
            arm["max_chunk_chars"],
        )
    )
    return qualified[0] if qualified else None


def _decision_text(arm: dict, baseline: dict, winner: dict | None) -> str:
    if "metrics" not in arm:
        return "skipped (remap failed)"
    if arm is baseline:
        return "baseline"
    if winner is not None and arm is winner:
        return "**adopted**"
    metrics = arm["metrics"]
    base = baseline["metrics"]
    if metrics["precision_at_k"] <= base["precision_at_k"]:
        return "rejected: precision not improved"
    if metrics["recall_at_k"] < base["recall_at_k"] - RECALL_TOLERANCE:
        return "rejected: recall drop > 0.02"
    return "rejected: lower precision than adopted arm"


def render_section(arms: list[dict], winner: dict | None, top_k: int) -> str:
    baseline = next(
        arm for arm in arms if arm["max_chunk_chars"] == BASELINE_SIZE and "metrics" in arm
    )
    lines = [
        f"## Run 5 - controlled chunking experiment ({datetime.now(UTC).date().isoformat()})",
        "",
        "Method: same 61-question golden set, `BAAI/bge-m3`, Arabic chunker "
        "(1-sentence overlap), retrieval-only, top-k="
        f"{top_k}, no reranker, no query expansion. Each arm re-ingests only the "
        "13 golden source documents into its own **isolated temporary Qdrant "
        "directory** - the shared Docker collection was never touched - and the "
        "golden `relevant_chunk_ids` are recomputed per arm from the stored "
        "verbatim evidence with `scripts/remap_golden_ids.py`. Halt rule: adopt "
        "only if Precision@5 improves and Recall@5 drops at most 0.02 versus "
        f"the {BASELINE_SIZE}-char arm re-measured in the same isolated setup.",
        "",
        f"Live 71k-point collection baseline for context (not used for the "
        f"halt rule): Precision@5 {LIVE_BASELINE['precision_at_k']}, Recall@5 "
        f"{LIVE_BASELINE['recall_at_k']}, p50 {LIVE_BASELINE['p50_latency_seconds']}s, "
        f"p95 {LIVE_BASELINE['p95_latency_seconds']}s.",
        "",
        "| Chunk size | Method | N | Precision@5 | Recall@5 | p50 latency (s) | "
        "p95 latency (s) | Remap changed | Remap failed | run_id | Decision |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for arm in sorted(arms, key=lambda item: item["max_chunk_chars"]):
        size = arm["max_chunk_chars"]
        method = (
            f"arabic chunker {size} chars / 1 overlap sentence, bge-m3, "
            "no reranker, no expansion, top_k=" + str(top_k)
        )
        if "metrics" not in arm:
            lines.append(
                f"| {size} | {method} | - | - | - | - | - | "
                f"{arm['remap']['changed']} | {arm['remap']['failed']} | - | "
                f"{_decision_text(arm, baseline, winner)} |"
            )
            continue
        metrics = arm["metrics"]
        lines.append(
            f"| {size} | {method} | {metrics['n_examples']} | "
            f"{metrics['precision_at_k']} | {metrics['recall_at_k']} | "
            f"{metrics['p50_latency_seconds']} | {metrics['p95_latency_seconds']} | "
            f"{arm['remap']['changed']} | {arm['remap']['failed']} | "
            f"{metrics['run_id']} | {_decision_text(arm, baseline, winner)} |"
        )
    lines.append("")
    if winner is None:
        lines.append(
            "**Decision: no variant adopted.** No arm beat the 800-char baseline "
            "under the halt rule, so the current default stays."
        )
    else:
        lines.append(
            f"**Decision: adopted {winner['max_chunk_chars']} chars** "
            f"(Precision@5 {baseline['metrics']['precision_at_k']} -> "
            f"{winner['metrics']['precision_at_k']}, Recall@5 "
            f"{baseline['metrics']['recall_at_k']} -> "
            f"{winner['metrics']['recall_at_k']})."
        )
    lines.append(
        "Note: a single 61-question set; treat small gains as measured effects, "
        "not as broad evidence."
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=list(DEFAULT_SIZES),
        help=f"Chunk sizes to compare (default: {list(DEFAULT_SIZES)})",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument(
        "--append-doc",
        action="store_true",
        help=f"Append the measured arm table to {BENCHMARK_DOC.name}",
    )
    args = parser.parse_args(argv)

    if BASELINE_SIZE not in args.sizes:
        parser.error(f"--sizes must include the {BASELINE_SIZE}-char baseline arm")

    embedding_model = get_embedding_model()
    if embedding_model.name.endswith("DEV-ONLY"):
        parser.error(
            "refusing to record chunking numbers from a dev-only embedding; "
            "set EMBEDDING_MODEL=bge-m3 (cached) for real measurements"
        )

    golden_data = load_golden(args.golden)
    work_dir = Path(tempfile.mkdtemp(prefix="sanad_chunking_experiment_"))
    print(f"[INFO] isolated Qdrant work dir: {work_dir}")
    print(f"[INFO] embedding model: {embedding_model.name}")

    arms: list[dict] = []
    try:
        for size in args.sizes:
            print(f"\n=== arm: max_chunk_chars={size} ===")
            arm = run_arm(size, golden_data, embedding_model, args.top_k, work_dir)
            arms.append(arm)
            if "metrics" in arm:
                metrics = arm["metrics"]
                print(
                    f"[RESULT {size}] chunks={arm['n_chunks']} "
                    f"P@5={metrics['precision_at_k']} R@5={metrics['recall_at_k']} "
                    f"p50={metrics['p50_latency_seconds']} "
                    f"p95={metrics['p95_latency_seconds']} run_id={metrics['run_id']}"
                )
    finally:
        vector_store.reset_client_for_testing()
        shutil.rmtree(work_dir, ignore_errors=True)

    winner = decide(arms, BASELINE_SIZE, RECALL_TOLERANCE)
    section = render_section(arms, winner, args.top_k)
    print("\n" + section)

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(
        json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "embedding_model": embedding_model.name,
                "top_k": args.top_k,
                "baseline_size": BASELINE_SIZE,
                "recall_tolerance": RECALL_TOLERANCE,
                "live_baseline_for_context": LIVE_BASELINE,
                "arms": arms,
                "adopted_size": winner["max_chunk_chars"] if winner else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[INFO] wrote {args.json_out}")

    if args.append_doc:
        existing = BENCHMARK_DOC.read_text(encoding="utf-8")
        BENCHMARK_DOC.write_text(
            existing.rstrip("\n") + "\n\n" + section,
            encoding="utf-8",
        )
        print(f"[INFO] appended arm table to {BENCHMARK_DOC}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
