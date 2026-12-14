"""Run the SANAD Benchmark v1 analyses behind the research paper.

This script is deliberately isolated from the live Docker collection: every
arm gets a fresh temporary embedded-Qdrant directory. It produces:

1. a reproduction of the official Benchmark v1 run (Arabic 800, RRF 1:1),
2. retrieval ablations on the same frozen collection (BM25-only,
   semantic-only, four RRF weightings, optional bge-reranker-base),
3. chunker/size sensitivity arms with labels re-derived from the stored
   verbatim evidence (Arabic 1000, baseline 800),
4. per-question metrics, question-type / branch / source-type breakdowns,
   and an evidence-containment check that exposes label gaps.

Output: ``paper/results/benchmark_v1_analysis.json``.

Usage (model cached, from the repository root in PowerShell):
    $env:HF_HUB_OFFLINE = "1"
    $env:EMBEDDING_MODEL = "bge-m3"
    .\\.venv\\Scripts\\python.exe scripts\\run_benchmark_v1_analysis.py
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

os.environ.pop("QDRANT_URL", None)
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from _models import get_embedding_model  # noqa: E402
from remap_golden_ids import chunk_golden_sources, load_golden, remap_question  # noqa: E402

from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402
from src.ingestion.pipeline import ingest_document  # noqa: E402
from src.retrieval import vector_store  # noqa: E402
from src.retrieval.bm25_index import bm25_search, build_bm25_index, clear_bm25_cache  # noqa: E402
from src.retrieval.hybrid import RRF_K  # noqa: E402
from src.retrieval.query_pipeline import retrieve_passages  # noqa: E402
from src.retrieval.reranker import CrossEncoderReranker  # noqa: E402
from src.retrieval.vector_store import (  # noqa: E402
    collection_for_chunker,
    reset_client_for_testing,
)
from src.retrieval.vector_store import (  # noqa: E402
    search as semantic_search,
)

GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
OUT = ROOT / "paper" / "results" / "benchmark_v1_analysis.json"
TOP_K = 5

CONFIGS = [
    ("rrf_1_1", {"semantic_weight": 1.0, "keyword_weight": 1.0}),
    ("rrf_1_2", {"semantic_weight": 1.0, "keyword_weight": 2.0}),
    ("rrf_2_1", {"semantic_weight": 2.0, "keyword_weight": 1.0}),
    ("rrf_1_3", {"semantic_weight": 1.0, "keyword_weight": 3.0}),
    ("semantic_only", {"semantic_weight": 1.0, "keyword_weight": 0.0}),
    ("bm25_only", {"semantic_weight": 0.0, "keyword_weight": 1.0}),
]


def classify_question(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith(("أعرب", "اعرب")):
        return "i'rab"
    if stripped.startswith("استخرج"):
        return "extraction"
    if stripped.startswith(("لماذا", "علل")):
        return "reasoning"
    if stripped.startswith("قارن"):
        return "comparison"
    if stripped.startswith("صنف"):
        return "classification"
    if stripped.startswith("صحح"):
        return "correction"
    if stripped.startswith(("حلل", "حول")):
        return "transformation"
    if stripped.startswith(
        ("ما", "ماذا", "من", "كم", "متى", "أين", "كيف", "هل", "بم", "اذكر", "حدد", "بين")
    ):
        return "factual"
    return "other"


def source_of(chunk_id: str) -> str:
    return chunk_id.partition("::")[0]


def load_manifest() -> dict[str, dict]:
    path = ROOT / "data" / "knowledge" / "corpus_manifest.json"
    return {s["source_id"]: s for s in json.loads(path.read_text(encoding="utf-8"))["sources"]}


def is_generated(source_id: str) -> bool:
    return source_id.startswith("gen_") or source_id.startswith("exam_bank_")


def score_one(
    retrieved: list[str], relevant: set[str], evidence: list[str], text_by_id: dict[str, str]
) -> dict:
    top = retrieved[:TOP_K]
    hits = sum(1 for cid in top if cid in relevant)
    first_rank = next((i + 1 for i, cid in enumerate(top) if cid in relevant), None)
    evidence_hit = any(
        any(passage in text_by_id.get(cid, "") for passage in evidence) for cid in top
    )
    return {
        "precision_at_5": round(hits / len(top), 4) if top else 0.0,
        "recall_at_5": round(hits / len(relevant), 4) if relevant else 0.0,
        "hit_at_5": 1 if hits else 0,
        "mrr_at_5": round(1.0 / first_rank, 4) if first_rank else 0.0,
        "first_relevant_rank": first_rank,
        "evidence_hit_at_5": 1 if evidence_hit else 0,
        "retrieved": top,
    }


def aggregate(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "n": n,
        "precision_at_5": round(sum(r["precision_at_5"] for r in rows) / n, 4),
        "recall_at_5": round(sum(r["recall_at_5"] for r in rows) / n, 4),
        "hit_rate_at_5": round(sum(r["hit_at_5"] for r in rows) / n, 4),
        "mrr_at_5": round(sum(r["mrr_at_5"] for r in rows) / n, 4),
        "evidence_hit_rate_at_5": round(sum(r["evidence_hit_at_5"] for r in rows) / n, 4),
        "zero_hit_questions": sum(1 for r in rows if not r["hit_at_5"]),
    }


def group_breakdown(rows: list[dict], key: str) -> dict:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[str(row[key])].append(row)
    return {name: aggregate(items) for name, items in sorted(groups.items())}


def retrieve_manual(
    qvec: list[float],
    normalized: str,
    client,
    collection: str,
    config: dict,
    text_by_id: dict[str, str],
    reranker=None,
) -> list[str]:
    sem_w = config["semantic_weight"]
    kw_w = config["keyword_weight"]
    # The production hybrid path fuses the top-10 candidates from each
    # retriever before cutting to top-5 (see src/retrieval/hybrid.py).
    candidate_k = TOP_K * 2

    sem = semantic_search(client, qvec, top_k=candidate_k, collection=collection) if sem_w else []
    kw = bm25_search(normalized, top_k=candidate_k, collection=collection) if kw_w else []

    if sem_w and not kw_w:
        return [item["chunk_id"] for item in sem[:TOP_K]]
    if kw_w and not sem_w:
        return [item["chunk_id"] for item in kw[:TOP_K]]

    fused: dict[str, float] = {}
    payload: dict[str, dict] = {}
    for rank, item in enumerate(sem):
        cid = item["chunk_id"]
        fused[cid] = fused.get(cid, 0.0) + sem_w / (RRF_K + rank + 1)
        payload[cid] = item
    for rank, item in enumerate(kw):
        cid = item["chunk_id"]
        fused[cid] = fused.get(cid, 0.0) + kw_w / (RRF_K + rank + 1)
        payload.setdefault(cid, item)
    ranked = sorted(fused, key=lambda cid: fused[cid], reverse=True)
    chunks = [{**payload[cid], "fused_score": fused[cid]} for cid in ranked]
    if reranker:
        chunks = reranker.rerank(normalized, chunks, top_k=TOP_K)
    return [c["chunk_id"] for c in chunks[:TOP_K]]


def run_arm(
    arm_name: str,
    golden: dict,
    embedding_model,
    chunker: str,
    chunk_chars: int,
    configs: list[tuple[str, dict]],
    use_reranker: bool = False,
    label_mode: str = "stored",
) -> dict:
    work_dir = Path(tempfile.mkdtemp(prefix=f"sanad_analysis_{arm_name}_"))
    reset_client_for_testing()
    vector_store.DEFAULT_LOCAL_PATH = str(work_dir / "qdrant")
    clear_bm25_cache()
    try:
        print(f"\n[ARM] {arm_name}: chunker={chunker} chars={chunk_chars}")
        for document in golden["source_documents"]:
            result = ingest_document(
                source_id=document["source_id"],
                raw_text=document["text"],
                embedding_model=embedding_model,
                chunker_type=chunker,
                max_chunk_chars=chunk_chars,
            )
            print(f"  [INGEST] {document['source_id']}: {result['n_chunks']} chunks")

        collection = collection_for_chunker(chunker, embedding_model.dimensions)
        client = vector_store.get_client()
        n_chunks = client.get_collection(collection).points_count

        # The frozen 800-char arm keeps the stored labels (the official
        # benchmark). Sensitivity arms re-derive labels from verbatim evidence
        # because chunk IDs are tied to a chunking configuration.
        failures = {}
        if label_mode == "stored":
            eval_questions = list(golden["questions"])
        else:
            sources = chunk_golden_sources(golden, chunker=chunker, max_chunk_chars=chunk_chars)
            eval_questions = []
            for question in golden["questions"]:
                report = remap_question(question, sources)
                if report.errors:
                    failures[question["id"]] = report.errors
                else:
                    eval_questions.append({**question, "relevant_chunk_ids": report.new_ids})

        # Chunk text lookup for evidence containment.
        index = build_bm25_index(collection)
        text_by_id = {p["chunk_id"]: p.get("raw_text", "") for p in index[1]}

        # Official-style path (re-embeds; records real latency) on the first config.
        if eval_questions:
            retrieve_passages(
                question=eval_questions[0]["question"],
                embedding_model=embedding_model,
                top_k=TOP_K,
                chunker_type=chunker,
                semantic_weight=configs[0][1]["semantic_weight"],
                keyword_weight=configs[0][1]["keyword_weight"],
            )
        official_rows = []
        for question in eval_questions:
            chunks, ms = retrieve_passages(
                question=question["question"],
                embedding_model=embedding_model,
                top_k=TOP_K,
                chunker_type=chunker,
                semantic_weight=configs[0][1]["semantic_weight"],
                keyword_weight=configs[0][1]["keyword_weight"],
            )
            retrieved = [c["chunk_id"] for c in chunks]
            row = score_one(
                retrieved,
                set(question["relevant_chunk_ids"]),
                question.get("evidence", []),
                text_by_id,
            )
            row["latency_ms"] = round(ms, 3)
            row["id"] = question["id"]
            official_rows.append(row)

        # Cached-vector ablations: quality only (no re-embedding).
        qcache = []
        for question in eval_questions:
            normalized = normalize_for_retrieval(question["question"])
            qcache.append((question, normalized, embedding_model.embed_query(normalized)))

        reranker = CrossEncoderReranker() if use_reranker else None
        config_results = {}
        for name, config in configs:
            rows = []
            for question, normalized, qvec in qcache:
                retrieved = retrieve_manual(
                    qvec, normalized, client, collection, config, text_by_id
                )
                row = score_one(
                    retrieved,
                    set(question["relevant_chunk_ids"]),
                    question.get("evidence", []),
                    text_by_id,
                )
                row["id"] = question["id"]
                row["question"] = question["question"]
                row["question_type"] = classify_question(question["question"])
                row["branch"] = DEFAULT_MANIFEST.get(
                    source_of(question["relevant_chunk_ids"][0]), {}
                ).get("branch", "unknown")
                row["source_id"] = source_of(question["relevant_chunk_ids"][0])
                row["generated_source"] = is_generated(row["source_id"])
                rows.append(row)
            config_results[name] = {"aggregate": aggregate(rows), "rows": rows}

        # Reranker arm (same RRF 1:1 candidate pool).
        rerank_rows = None
        if use_reranker and reranker is not None:
            rerank_rows = []
            for question, normalized, qvec in qcache:
                retrieved = retrieve_manual(
                    qvec,
                    normalized,
                    client,
                    collection,
                    {"semantic_weight": 1.0, "keyword_weight": 1.0},
                    text_by_id,
                    reranker=reranker,
                )
                row = score_one(
                    retrieved,
                    set(question["relevant_chunk_ids"]),
                    question.get("evidence", []),
                    text_by_id,
                )
                row["id"] = question["id"]
                row["question"] = question["question"]
                row["question_type"] = classify_question(question["question"])
                row["branch"] = DEFAULT_MANIFEST.get(
                    source_of(question["relevant_chunk_ids"][0]), {}
                ).get("branch", "unknown")
                row["source_id"] = source_of(question["relevant_chunk_ids"][0])
                row["generated_source"] = is_generated(row["source_id"])
                rerank_rows.append(row)
            config_results["rrf_1_1_rerank"] = {
                "aggregate": aggregate(rerank_rows),
                "rows": rerank_rows,
            }

        result = {
            "arm": arm_name,
            "chunker": chunker,
            "chunk_chars": chunk_chars,
            "n_chunks": n_chunks,
            "label_mode": label_mode,
            "n_questions_evaluated": len(eval_questions),
            "n_remap_failures": len(failures),
            "remap_failures": failures,
            "official_rerun": {
                "aggregate": aggregate(official_rows),
                "latency_p50_ms": round(
                    statistics.median([r["latency_ms"] for r in official_rows]), 3
                ),
                "latency_p95_ms": round(
                    sorted(r["latency_ms"] for r in official_rows)[
                        min(int(len(official_rows) * 0.95), len(official_rows) - 1)
                    ],
                    3,
                ),
                "rows": official_rows,
            },
            "configs": config_results,
        }
        if rerank_rows is not None:
            result["breakdowns"] = {
                "question_type": group_breakdown(rerank_rows, "question_type"),
                "branch": group_breakdown(rerank_rows, "branch"),
                "source_type": group_breakdown(rerank_rows, "generated_source"),
            }
        return result
    finally:
        clear_bm25_cache()
        reset_client_for_testing()
        shutil.rmtree(work_dir, ignore_errors=True)


DEFAULT_MANIFEST = load_manifest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--skip-baseline", action="store_true")
    parser.add_argument("--skip-1000", action="store_true")
    parser.add_argument("--skip-rerank", action="store_true")
    args = parser.parse_args()

    embedding_model = get_embedding_model()
    if embedding_model.name.endswith("DEV-ONLY"):
        parser.error("refusing to run with a dev-only embedding; set EMBEDDING_MODEL=bge-m3")

    golden = load_golden(GOLDEN)
    results = {
        "golden": str(GOLDEN.relative_to(ROOT)),
        "n_questions": len(golden["questions"]),
        "n_sources": len(golden["source_documents"]),
        "embedding": embedding_model.name,
        "top_k": TOP_K,
        "arms": {},
    }

    results["arms"]["arabic_800"] = run_arm(
        "arabic_800",
        golden,
        embedding_model,
        chunker="arabic",
        chunk_chars=800,
        configs=CONFIGS,
        use_reranker=not args.skip_rerank,
    )

    if not args.skip_baseline:
        results["arms"]["baseline_800"] = run_arm(
            "baseline_800",
            golden,
            embedding_model,
            chunker="baseline",
            chunk_chars=800,
            configs=[CONFIGS[0]],
            label_mode="remapped",
        )

    if not args.skip_1000:
        results["arms"]["arabic_1000"] = run_arm(
            "arabic_1000",
            golden,
            embedding_model,
            chunker="arabic",
            chunk_chars=1000,
            configs=[CONFIGS[0], CONFIGS[1]],
            label_mode="remapped",
        )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[INFO] wrote {args.out}")

    for arm_name, arm in results["arms"].items():
        print(
            f"\n{arm_name}: chunks={arm['n_chunks']} "
            f"labels={arm['label_mode']} n={arm['n_questions_evaluated']} "
            f"remap_failures={arm['n_remap_failures']}"
        )
        for name, config in arm["configs"].items():
            a = config["aggregate"]
            print(
                f"  {name:16s} P@5={a['precision_at_5']:.4f} "
                f"R@5={a['recall_at_5']:.4f} MRR={a['mrr_at_5']:.4f} "
                f"hit={a['hit_rate_at_5']:.4f} evidence={a['evidence_hit_rate_at_5']:.4f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
