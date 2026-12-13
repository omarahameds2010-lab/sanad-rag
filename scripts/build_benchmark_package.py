"""Build the public SANAD-Bench v1 package with traceable metadata.

The frozen questions, answers, evidence and chunk labels are never changed.
This script only adds provenance fields (original question id, source id,
branch, split, question type) and writes the package statistics/schema that
the Hugging Face dataset card and the paper reference.

Splits are methodological, not random:

- ``dev``  = the 61 pre-v1 questions used for the earlier chunking/RRF
  experiments (Run 4 and Run 5 in ``docs/benchmark_results.md``).
- ``test`` = the 258 Benchmark v1 additions, which were not used to choose
  those settings.

Usage:
    .venv/Scripts/python.exe scripts/build_benchmark_package.py
    .venv/Scripts/python.exe scripts/build_benchmark_package.py \
        --predictions-from paper/results/benchmark_v1_analysis.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
SPEC = ROOT / "data" / "golden_dataset" / "benchmark_v1_spec.json"
MANIFEST = ROOT / "data" / "knowledge" / "corpus_manifest.json"
OUT_DIR = ROOT / "benchmark"
OUT_JSONL = OUT_DIR / "sanad_benchmark_v1.jsonl"
OUT_PRED = OUT_DIR / "baseline_predictions.jsonl"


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--predictions-from",
        type=Path,
        default=None,
        help="Optional analysis JSON with a stored-label arabic_800 rrf_1_1 arm.",
    )
    args = parser.parse_args()

    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    manifest = {
        s["source_id"]: s
        for s in json.loads(MANIFEST.read_text(encoding="utf-8"))["sources"]
    }
    v1_ids = {q["id"] for q in spec["questions"]}

    rows = []
    for index, question in enumerate(golden["questions"], start=1):
        source_id = source_of(question["relevant_chunk_ids"][0])
        branch = manifest.get(source_id, {}).get("branch", "unknown")
        rows.append(
            {
                "id": f"q{index:03d}",
                "source_question_id": question["id"],
                "question": question["question"],
                "reference_answer": question["reference_answer"],
                "evidence": question["evidence"],
                "relevant_chunk_ids": question["relevant_chunk_ids"],
                "source_id": source_id,
                "branch": branch,
                "question_type": classify_question(question["question"]),
                "source_type": (
                    "generated"
                    if source_id.startswith(("gen_", "exam_bank_"))
                    else "curated"
                ),
                "split": "test" if question["id"] in v1_ids else "dev",
            }
        )

    assert len(rows) == 319
    assert len({r["id"] for r in rows}) == 319
    assert sum(1 for r in rows if r["split"] == "test") == 258

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUT_JSONL.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    labeled_source_ids = {r["source_id"] for r in rows}
    ingested_source_ids = {
        document["source_id"] for document in golden["source_documents"]
    }
    sys.path.insert(0, str(ROOT / "scripts"))
    from remap_golden_ids import chunk_golden_sources

    chunks = chunk_golden_sources(
        golden, chunker="arabic", max_chunk_chars=800, overlap_sentences=1
    )
    n_chunks = sum(len(items) for items in chunks.values())
    stats = {
        "n_questions": len(rows),
        "n_dev": sum(1 for r in rows if r["split"] == "dev"),
        "n_test": sum(1 for r in rows if r["split"] == "test"),
        "n_sources": len(ingested_source_ids),
        "n_labeled_sources": len(labeled_source_ids),
        "n_unreferenced_sources": len(ingested_source_ids - labeled_source_ids),
        "unreferenced_source_ids": sorted(ingested_source_ids - labeled_source_ids),
        "n_multi_chunk_questions": sum(
            1 for r in rows if len(r["relevant_chunk_ids"]) > 1
        ),
        "n_chunks": n_chunks,
        "chunk_config": {
            "chunker": "arabic",
            "max_chunk_chars": 800,
            "overlap_sentences": 1,
        },
        "splits": dict(Counter(r["split"] for r in rows)),
        "branches": dict(Counter(r["branch"] for r in rows)),
        "question_types": dict(Counter(r["question_type"] for r in rows)),
        "source_types": dict(Counter(r["source_type"] for r in rows)),
        "test_branches": dict(
            Counter(r["branch"] for r in rows if r["split"] == "test")
        ),
        "test_question_types": dict(
            Counter(r["question_type"] for r in rows if r["split"] == "test")
        ),
        "corpus_chars": sum(
            len(doc["text"]) for doc in golden["source_documents"]
        ),
        "license": {
            "annotations": "CC BY 4.0",
            "source_texts": "not redistributed; see repository NOTICE",
        },
    }
    (OUT_DIR / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    source_manifest = {}
    for source_id in sorted(ingested_source_ids):
        entry = manifest[source_id]
        source_manifest[source_id] = {
            "title": entry.get("title"),
            "file": entry.get("file"),
            "branch": entry.get("branch"),
            "chars": entry.get("chars"),
            "sha256": entry.get("sha256"),
            "has_labeled_questions": source_id in labeled_source_ids,
            "redistributed": False,
        }
    (OUT_DIR / "source_manifest.json").write_text(
        json.dumps(source_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    old_evaluated = OUT_DIR / "evaluated_sources.json"
    if old_evaluated.exists():
        old_evaluated.unlink()

    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "SANAD-Bench v1 row",
        "type": "object",
        "required": [
            "id",
            "source_question_id",
            "question",
            "reference_answer",
            "evidence",
            "relevant_chunk_ids",
            "source_id",
            "branch",
            "question_type",
            "source_type",
            "split",
        ],
        "properties": {
            "id": {"type": "string", "pattern": "^q[0-9]{3}$"},
            "source_question_id": {"type": "string", "minLength": 1},
            "question": {"type": "string", "minLength": 8},
            "reference_answer": {"type": "string", "minLength": 1},
            "evidence": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "minLength": 1},
            },
            "relevant_chunk_ids": {
                "type": "array",
                "minItems": 1,
                "items": {"type": "string", "pattern": "^[^:]+::[0-9]+$"},
            },
            "source_id": {"type": "string", "minLength": 1},
            "branch": {"type": "string", "minLength": 1},
            "question_type": {"type": "string", "minLength": 1},
            "source_type": {"enum": ["generated", "curated"]},
            "split": {"enum": ["dev", "test"]},
        },
        "additionalProperties": False,
    }
    (OUT_DIR / "schema.json").write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # PII guard: the benchmark must never contain personal data.
    text = OUT_JSONL.read_text(encoding="utf-8")
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), "email found"
    assert not re.search(r"\+?\d[\d -]{8,}\d", text), "phone-like sequence found"
    assert not re.search(r"https?://", text), "URL found"

    if args.predictions_from is not None:
        analysis = json.loads(args.predictions_from.read_text(encoding="utf-8"))
        main_arm = analysis["arms"]["arabic_800"]
        assert main_arm["label_mode"] == "stored"
        by_source_id = {
            row["id"]: row
            for row in main_arm["configs"]["rrf_1_1"]["rows"]
        }
        with OUT_PRED.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                match = by_source_id.get(row["source_question_id"])
                if match is None:
                    raise SystemExit(f"missing prediction for {row['source_question_id']}")
                handle.write(
                    json.dumps(
                        {
                            "id": row["id"],
                            "retrieved_chunk_ids": match["retrieved"],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    print(f"wrote {OUT_JSONL.relative_to(ROOT)} ({len(rows)} rows)")
    print(
        f"dev={stats['n_dev']} test={stats['n_test']} "
        f"sources={stats['n_sources']} labeled_sources={stats['n_labeled_sources']}"
    )
    print(f"branches={stats['branches']}")
    print(f"question_types={stats['question_types']}")
    if args.predictions_from is not None:
        print(f"wrote {OUT_PRED.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
