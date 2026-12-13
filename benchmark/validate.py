"""Validate the SANAD-Bench v1 public package.

Schema and provenance checks run with the Python standard library only, so a
Hugging Face user can validate the downloaded JSONL without installing the
SANAD repository. When run inside the repository, pass ``--check-corpus`` to
also re-chunk the 18 source documents and verify that every evidence passage
is a verbatim substring of its referenced chunk.

Usage:
    python benchmark/validate.py
    python benchmark/validate.py --check-corpus
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
ROOT = BENCH_DIR.parent
JSONL = BENCH_DIR / "sanad_benchmark_v1.jsonl"
STATS = BENCH_DIR / "stats.json"

REQUIRED = {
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
}
CHUNK_ID = re.compile(r"^[^:]+::[0-9]+$")


def fail(message: str) -> None:
    print(f"[FAIL] {message}")
    raise SystemExit(1)


def load_rows() -> list[dict]:
    if not JSONL.exists():
        fail(f"missing {JSONL}")
    rows = []
    with JSONL.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                fail(f"line {line_number}: invalid JSON: {exc}")
    return rows


def check_schema(rows: list[dict]) -> None:
    if not rows:
        fail("empty benchmark")
    seen = set()
    source_ids = set()
    for row in rows:
        missing = REQUIRED - set(row)
        if missing:
            fail(f"{row.get('id', '<no id>')}: missing fields {sorted(missing)}")
        extra = set(row) - REQUIRED
        if extra:
            fail(f"{row['id']}: unexpected fields {sorted(extra)}")
        if row["id"] in seen:
            fail(f"duplicate id {row['id']}")
        seen.add(row["id"])
        if row["source_question_id"] in source_ids:
            fail(f"duplicate source_question_id {row['source_question_id']}")
        source_ids.add(row["source_question_id"])
        if not row["question"].strip():
            fail(f"{row['id']}: empty question")
        if not row["reference_answer"].strip():
            fail(f"{row['id']}: empty reference_answer")
        if not isinstance(row["evidence"], list) or not row["evidence"]:
            fail(f"{row['id']}: evidence must be a non-empty list")
        if not isinstance(row["relevant_chunk_ids"], list) or not row[
            "relevant_chunk_ids"
        ]:
            fail(f"{row['id']}: relevant_chunk_ids must be a non-empty list")
        for chunk_id in row["relevant_chunk_ids"]:
            if not isinstance(chunk_id, str) or not CHUNK_ID.match(chunk_id):
                fail(f"{row['id']}: malformed chunk id {chunk_id!r}")
            if chunk_id.partition("::")[0] != row["source_id"]:
                fail(
                    f"{row['id']}: chunk source {chunk_id!r} != source_id "
                    f"{row['source_id']!r}"
                )
        if row["split"] not in {"dev", "test"}:
            fail(f"{row['id']}: invalid split {row['split']!r}")
        if row["source_type"] not in {"generated", "curated"}:
            fail(f"{row['id']}: invalid source_type {row['source_type']!r}")

    duplicates = [
        question for question, count in Counter(r["question"] for r in rows).items() if count > 1
    ]
    if duplicates:
        print(
            f"[WARN] {len(duplicates)} duplicate question text(s); "
            "the benchmark keeps them because they point to different sources:"
        )
        for question in duplicates:
            ids = [r["id"] for r in rows if r["question"] == question]
            print(f"       {ids}: {question}")


def check_stats(rows: list[dict]) -> None:
    if not STATS.exists():
        print("[WARN] stats.json missing; skipping statistics check")
        return
    stats = json.loads(STATS.read_text(encoding="utf-8"))
    labeled = {r["source_id"] for r in rows}
    expected = {
        "n_questions": len(rows),
        "n_dev": sum(1 for r in rows if r["split"] == "dev"),
        "n_test": sum(1 for r in rows if r["split"] == "test"),
        "n_labeled_sources": len(labeled),
        "n_multi_chunk_questions": sum(
            1 for r in rows if len(r["relevant_chunk_ids"]) > 1
        ),
    }
    for key, value in expected.items():
        if stats.get(key) != value:
            fail(f"stats.{key}={stats.get(key)!r}, rows say {value!r}")

    manifest_path = BENCH_DIR / "source_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if stats.get("n_sources") != len(manifest):
            fail(
                f"stats.n_sources={stats.get('n_sources')!r}, "
                f"manifest has {len(manifest)} sources"
            )
        unlabeled = sorted(
            source_id
            for source_id, item in manifest.items()
            if not item.get("has_labeled_questions")
        )
        if stats.get("unreferenced_source_ids") != unlabeled:
            fail(
                "stats.unreferenced_source_ids does not match the source manifest"
            )
        missing = sorted(labeled - set(manifest))
        if missing:
            fail(f"rows reference sources missing from manifest: {missing}")
    print(f"[OK] stats: {expected}")


def check_pii(rows: list[dict]) -> None:
    text = "\n".join(
        json.dumps(row, ensure_ascii=False) for row in rows
    )
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
        fail("email-like string found")
    if re.search(r"\+?\d[\d -]{8,}\d", text):
        fail("phone-like sequence found")
    if re.search(r"https?://", text):
        fail("URL found")
    print("[OK] no emails, phone-like sequences or URLs")


def check_corpus(rows: list[dict]) -> None:
    """Re-chunk the 18 golden sources and verify every evidence passage."""
    scripts = ROOT / "scripts"
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(scripts))
    try:
        from remap_golden_ids import chunk_golden_sources, load_golden
    except Exception as exc:  # pragma: no cover - depends on optional repo files
        fail(f"--check-corpus needs the repository scripts: {exc}")
    golden_path = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
    if not golden_path.exists():
        fail(f"missing corpus file {golden_path}")
    golden = load_golden(golden_path)
    chunks = chunk_golden_sources(
        golden, chunker="arabic", max_chunk_chars=800, overlap_sentences=1
    )
    for row in rows:
        referenced = []
        for chunk_id in row["relevant_chunk_ids"]:
            source_id, _, index = chunk_id.partition("::")
            referenced.append(chunks[source_id][int(index)])
        for evidence in row["evidence"]:
            if not any(evidence in chunk for chunk in referenced):
                fail(f"{row['id']}: evidence not found in referenced chunks")
    print(f"[OK] evidence is verbatim in the referenced chunks ({len(rows)} rows)")


def main() -> int:
    # Windows consoles may default to cp1252, which cannot print the Arabic
    # duplicate-question warning. Keep the CLI usable there without requiring
    # PYTHONIOENCODING.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check-corpus",
        action="store_true",
        help="also verify evidence against the repository corpus",
    )
    args = parser.parse_args()

    rows = load_rows()
    check_schema(rows)
    check_stats(rows)
    check_pii(rows)
    if args.check_corpus:
        check_corpus(rows)
    print(f"[OK] {len(rows)} benchmark rows are valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
