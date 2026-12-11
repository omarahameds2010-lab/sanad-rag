"""Build SANAD Benchmark v1: deterministic golden-set expansion.

The curated spec (``data/golden_dataset/benchmark_v1_spec.json``) stores each
new question with a *locator* instead of hand-typed chunk IDs:

    {"id": ..., "branch": ..., "source_id": ..., "chunk": <index>,
     "sentences": [first, last], "question": ..., "reference_answer": ...}

This script re-chunks every golden source exactly like ingestion (Arabic
chunker, ``max_chunk_chars=800``, ``overlap_sentences=1`` -- the configuration
the golden IDs are frozen at), slices the evidence sentences verbatim out of
the referenced chunk, and locates that evidence across all sources with
``scripts/remap_golden_ids.locate_evidence``. ``relevant_chunk_ids`` are the
located chunk IDs -- never guessed, never hand-typed.

Rules enforced:
- the spec's own chunk must contain the evidence;
- if the evidence occurs in several chunks (sentence overlap), all of them are
  recorded and reported as ambiguous;
- an id that already exists in the golden file is never modified (append-only);
- added sources are only accepted if their SHA-256 matches the corpus manifest.

Usage:
    python scripts/build_benchmark_v1.py --dry-run
    python scripts/build_benchmark_v1.py --write
    python scripts/build_benchmark_v1.py --check   # exit 1 if golden != spec
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from remap_golden_ids import (  # noqa: E402
    chunk_golden_sources,
    load_golden,
    locate_evidence,
    write_golden,
)

from src.chunking.arabic_chunker import split_sentences  # noqa: E402

GOLDEN_PATH = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
SPEC_PATH = ROOT / "data" / "golden_dataset" / "benchmark_v1_spec.json"
MANIFEST_PATH = ROOT / "data" / "knowledge" / "corpus_manifest.json"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def manifest_sources() -> dict[str, dict]:
    return {s["source_id"]: s for s in load_json(MANIFEST_PATH)["sources"]}


def verify_and_load_source(source_id: str, manifest: dict[str, dict]) -> str:
    """Return the file text only if its SHA-256 matches the corpus manifest."""
    entry = manifest[source_id]
    path = ROOT / entry["file"]
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != entry["sha256"]:
        raise SystemExit(
            f"{source_id}: SHA-256 mismatch for {entry['file']} "
            f"(manifest {entry['sha256']}, file {digest})"
        )
    text = raw.decode("utf-8")
    if len(text) != entry["chars"]:
        raise SystemExit(
            f"{source_id}: char count mismatch (manifest {entry['chars']}, file {len(text)})"
        )
    return text


def slice_evidence(chunk_text: str, first: int, last: int) -> str:
    """Verbatim slice of the chunk covering sentences ``first..last``."""
    sentences = split_sentences(chunk_text)
    if not (0 <= first <= last < len(sentences)):
        raise SystemExit(f"sentence range {first}..{last} outside 0..{len(sentences) - 1}")
    start = chunk_text.find(sentences[first])
    end = chunk_text.find(sentences[last], start)
    if start < 0 or end < 0:
        raise SystemExit(f"sentence {first}..{last} not found verbatim in chunk text")
    return chunk_text[start : end + len(sentences[last])]


def resolve(golden_data: dict, spec: dict) -> tuple[list[dict], list[str]]:
    """Resolve every spec question into a golden question (no file writes)."""
    sources = chunk_golden_sources(
        golden_data,
        chunker=spec["chunking"]["chunker"],
        max_chunk_chars=spec["chunking"]["max_chunk_chars"],
        overlap_sentences=spec["chunking"]["overlap_sentences"],
    )
    existing_ids = {q["id"] for q in golden_data["questions"]}
    resolved: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for entry in spec["questions"]:
        qid = entry["id"]
        if qid in seen:
            raise SystemExit(f"duplicate spec id {qid}")
        seen.add(qid)
        if qid in existing_ids:
            warnings.append(f"{qid}: already in golden file; left untouched")
            continue
        source_id = entry["source_id"]
        if source_id not in sources:
            raise SystemExit(f"{qid}: unknown source {source_id}")
        chunk_index = entry["chunk"]
        if not 0 <= chunk_index < len(sources[source_id]):
            raise SystemExit(f"{qid}: chunk {chunk_index} outside {source_id}")
        chunk_text = sources[source_id][chunk_index]
        evidence = slice_evidence(chunk_text, *entry["sentences"])
        hits = locate_evidence(evidence, sources)
        intended = f"{source_id}::{chunk_index}"
        if intended not in hits:
            raise SystemExit(f"{qid}: evidence not in its own chunk {intended} (hits {hits})")
        if len(hits) > 1:
            warnings.append(f"{qid}: ambiguous evidence in {len(hits)} chunks: {hits}")
        resolved.append(
            {
                "id": qid,
                "question": entry["question"],
                "relevant_chunk_ids": hits,
                "reference_answer": entry["reference_answer"],
                "evidence": [evidence],
            }
        )
    return resolved, warnings


def apply(golden_data: dict, resolved: list[dict]) -> None:
    golden_data["questions"].extend(resolved)


def add_sources(golden_data: dict, spec: dict) -> list[str]:
    manifest = manifest_sources()
    present = {d["source_id"] for d in golden_data["source_documents"]}
    added = []
    for source_id in spec.get("added_sources", []):
        if source_id in present:
            continue
        text = verify_and_load_source(source_id, manifest)
        golden_data["source_documents"].append({"source_id": source_id, "text": text})
        added.append(source_id)
    return added


def check(golden_data: dict, spec: dict) -> list[str]:
    """Return human-readable mismatches between the stored golden file and the spec."""
    resolved, _ = resolve(golden_data, spec)
    by_id = {q["id"]: q for q in golden_data["questions"]}
    problems = []
    for expected in resolved:
        stored = by_id.get(expected["id"])
        if stored is None:
            problems.append(f"{expected['id']}: missing from golden file")
            continue
        for key in ("question", "reference_answer", "evidence", "relevant_chunk_ids"):
            if stored.get(key) != expected[key]:
                problems.append(f"{expected['id']}: {key} differs")
    return problems


def branch_distribution(golden_data: dict, spec: dict) -> dict[str, int]:
    branches = {entry["id"]: entry["branch"] for entry in spec["questions"]}
    counts: dict[str, int] = {}
    for question in golden_data["questions"]:
        branch = branches.get(question["id"], "pre-v1")
        counts[branch] = counts.get(branch, 0) + 1
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="resolve and report, write nothing")
    mode.add_argument("--write", action="store_true", help="append resolved questions to the golden file")
    mode.add_argument("--check", action="store_true", help="verify golden file matches the spec")
    args = parser.parse_args(argv)

    golden_data = load_golden(GOLDEN_PATH)
    spec = load_json(SPEC_PATH)

    if args.check:
        problems = check(golden_data, spec)
        for problem in problems:
            print(f"[FAIL] {problem}", file=sys.stderr)
        print(f"{len(problems)} mismatch(es)" if problems else "golden file matches the spec")
        return 1 if problems else 0

    added = add_sources(golden_data, spec)
    resolved, warnings = resolve(golden_data, spec)

    for warning in warnings:
        print(f"[WARN] {warning}")
    for question in resolved:
        print(f"[OK] {question['id']}: {question['relevant_chunk_ids']}")
    apply(golden_data, resolved)
    print(f"\nSources added: {added or 'none'}")
    print(f"Questions resolved: {len(resolved)}")
    print(f"Branch distribution: {branch_distribution(golden_data, spec)}")

    if args.write:
        write_golden(GOLDEN_PATH, golden_data)
        print(f"\nWrote {GOLDEN_PATH}")
    else:
        print("\nDry run: no files were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
