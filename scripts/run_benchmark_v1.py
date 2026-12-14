"""Run SANAD Benchmark v1 in an isolated Qdrant directory.

Benchmark v1 is the frozen golden set (``data/golden_dataset/
sanad_library_golden.json``) at the 800-char Arabic chunking configuration its
chunk IDs were labeled with. This script:

1. points the vector store at a fresh temporary Qdrant directory (the shared
   Docker collection at QDRANT_URL is never touched),
2. ingests every golden source document with the Arabic chunker at 800 chars
   / 1-sentence overlap -- the exact configuration the IDs are frozen at,
3. runs the retrieval-only evaluation harness (top_k=5, no reranker, no query
   expansion, one warm-up query) with the cached ``BAAI/bge-m3`` embedding,
4. records Precision@5, Recall@5, p50/p95 latency and the stored ``run_id``.

No number is hand-typed: the printed table is generated from the metrics dict.

Usage (from the repository root in PowerShell, model already cached):

    $env:HF_HUB_OFFLINE = "1"
    $env:EMBEDDING_MODEL = "bge-m3"
    .\\.venv\\Scripts\\python.exe scripts\\run_benchmark_v1.py --append-doc
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

# Safety: this run must never reach the shared Docker Qdrant index.
os.environ.pop("QDRANT_URL", None)
# No model downloads: fail loudly instead of fetching if a model is missing.
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from _models import get_embedding_model  # noqa: E402
from remap_golden_ids import load_golden  # noqa: E402

from src.evaluation.harness import run_evaluation  # noqa: E402
from src.ingestion.pipeline import ingest_document  # noqa: E402
from src.retrieval import vector_store  # noqa: E402
from src.retrieval.bm25_index import clear_bm25_cache  # noqa: E402

DEFAULT_GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
DEFAULT_JSON_OUT = ROOT / "data" / "experiments" / "benchmark_v1.json"
BENCHMARK_DOC = ROOT / "docs" / "benchmark_results.md"
CHUNK_SIZE = 800  # frozen: the golden relevant_chunk_ids are labeled at this size
OVERLAP_SENTENCES = 1
CHUNKER = "arabic"


def _multi_chunk_questions(golden_data: dict) -> int:
    return sum(1 for q in golden_data["questions"] if len(q["relevant_chunk_ids"]) > 1)


def run_benchmark(
    golden_path: Path,
    embedding_model,
    top_k: int,
    work_dir: Path,
) -> dict:
    qdrant_dir = work_dir / "qdrant"
    vector_store.reset_client_for_testing()
    vector_store.DEFAULT_LOCAL_PATH = str(qdrant_dir)
    clear_bm25_cache()

    golden_data = load_golden(golden_path)
    try:
        for document in golden_data["source_documents"]:
            result = ingest_document(
                source_id=document["source_id"],
                raw_text=document["text"],
                embedding_model=embedding_model,
                chunker_type=CHUNKER,
                max_chunk_chars=CHUNK_SIZE,
            )
            print(f"[INGEST] {document['source_id']}: {result['n_chunks']} chunks")

        client = vector_store.get_client()
        collection = vector_store.collection_for_chunker(CHUNKER, embedding_model.dimensions)
        n_chunks = client.get_collection(collection).points_count

        metrics = run_evaluation(
            golden_dataset_path=str(golden_path),
            embedding_model=embedding_model,
            llm=None,  # retrieval-only: pure retrieval latency, no generation
            config_name="benchmark-v1",
            top_k=top_k,
            chunker_type=CHUNKER,
            enable_reranking=False,
            enable_query_expansion=False,
            ingest_sources=False,  # already ingested above at the frozen size
            warmup=True,
        )
        return {
            "golden": str(golden_path.relative_to(ROOT)),
            "n_questions": metrics["n_examples"],
            "n_sources": len(golden_data["source_documents"]),
            "n_chunks": n_chunks,
            "multi_chunk_questions": _multi_chunk_questions(golden_data),
            "chunking": {
                "chunker": CHUNKER,
                "max_chunk_chars": CHUNK_SIZE,
                "overlap_sentences": OVERLAP_SENTENCES,
            },
            "top_k": top_k,
            "metrics": {
                key: metrics[key]
                for key in (
                    "n_examples",
                    "precision_at_k",
                    "recall_at_k",
                    "p50_latency_seconds",
                    "p95_latency_seconds",
                    "embedding_model",
                    "llm_model",
                    "chunker_type",
                    "reranker_used",
                    "query_expansion_enabled",
                    "run_id",
                )
            },
        }
    finally:
        clear_bm25_cache()
        vector_store.reset_client_for_testing()


def render_section(run: dict) -> str:
    metrics = run["metrics"]
    chunking = run["chunking"]
    timestamp = run.get("timestamp") or datetime.now(UTC).isoformat()
    return "\n".join(
        [
            f"## Run 6 - Benchmark v1 ({timestamp[:10]})",
            "",
            "Method: SANAD Benchmark v1 (`docs/BENCHMARK_V1.md`), "
            f"{run['n_questions']} questions over {run['n_sources']} golden sources "
            f"({run['n_chunks']} chunks), `{metrics['embedding_model']}`, Arabic "
            f"chunker ({chunking['max_chunk_chars']} chars / "
            f"{chunking['overlap_sentences']}-sentence overlap), retrieval-only, "
            f"top-k={run['top_k']}, no reranker, no query expansion, one warm-up "
            "query. Ingested into an **isolated temporary Qdrant directory** -- the "
            "shared Docker collection was never touched -- and scored with "
            "`scripts/run_benchmark_v1.py`; the `run_id` links to the stored row in "
            "`data/sanad.db`.",
            "",
            "| Timestamp | Config | Chunker | Reranker | Embedding | LLM | N | "
            "Precision@k | Recall@k | p50 latency (s) | p95 latency (s) | Dev-only? | run_id |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
            f"| {timestamp} | benchmark-v1 | {metrics['chunker_type']} | "
            f"{metrics['reranker_used']} | {metrics['embedding_model']} | {metrics['llm_model']} | "
            f"{metrics['n_examples']} | {metrics['precision_at_k']} | {metrics['recall_at_k']} | "
            f"{metrics['p50_latency_seconds']} | {metrics['p95_latency_seconds']} | "
            f"False | {metrics['run_id']} |",
            "",
            f"**Reading:** {run['n_questions']} questions, "
            f"{run['multi_chunk_questions']} of them with more than one labeled chunk "
            "(overlap or duplicated source text), so Precision@5 is bounded by the "
            "label design and Recall@5 is the more informative metric. This is the "
            "first Benchmark v1 run: the set is larger and more branch-diverse than "
            "the 61-question set, so its numbers supersede the old rows as the "
            "benchmark reference rather than contradicting them.",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument(
        "--append-doc",
        action="store_true",
        help=f"Append the measured run section to {BENCHMARK_DOC.name}",
    )
    args = parser.parse_args(argv)

    embedding_model = get_embedding_model()
    if embedding_model.name.endswith("DEV-ONLY"):
        parser.error(
            "refusing to record Benchmark v1 numbers from a dev-only embedding; "
            "set EMBEDDING_MODEL=bge-m3 (cached) for real measurements"
        )

    work_dir = Path(tempfile.mkdtemp(prefix="sanad_benchmark_v1_"))
    print(f"[INFO] isolated Qdrant work dir: {work_dir}")
    print(f"[INFO] embedding model: {embedding_model.name}")
    try:
        run = run_benchmark(args.golden, embedding_model, args.top_k, work_dir)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    section = render_section(run)
    print("\n" + section)

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(
        json.dumps(
            {"timestamp": datetime.now(UTC).isoformat(), **run},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[INFO] wrote {args.json_out}")

    if args.append_doc:
        existing = BENCHMARK_DOC.read_text(encoding="utf-8")
        BENCHMARK_DOC.write_text(existing.rstrip("\n") + "\n\n" + section, encoding="utf-8")
        print(f"[INFO] appended Benchmark v1 section to {BENCHMARK_DOC}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
