"""Remap golden-dataset chunk IDs after re-chunking.

Golden questions reference chunks as ``{source_id}::{chunk_index}``, which ties
them to one exact chunking configuration. Every question also stores verbatim
``evidence`` passages quoted from its referenced chunks, so the IDs can be
recomputed for any chunker configuration by locating those passages in the
new chunks.

Usage:
    python scripts/remap_golden_ids.py data/golden_dataset/sanad_library_golden.json --dry-run
    python scripts/remap_golden_ids.py data/golden_dataset/sanad_library_golden.json \\
        --max-chunk-chars 500 --write

Per evidence string:
- exactly one containing chunk  -> that chunk ID
- several containing chunks     -> all of them, with a warning (overlap or
  duplicated text is legitimate; the union is the honest answer)
- no containing chunk           -> the question fails loudly; nothing is guessed

Exit code is 1 when any question fails, and ``--write`` refuses to touch the
file in that case.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.chunking.arabic_chunker import chunk_text as arabic_chunk_text  # noqa: E402
from src.chunking.baseline_chunker import chunk_text as baseline_chunk_text  # noqa: E402
from src.chunking.structured_chunker import chunk_text as structured_chunk_text  # noqa: E402
from src.ingestion.normalize import clean_for_display  # noqa: E402

# Golden chunk IDs were labeled with the 800-char chunker, so this default is
# tied to the dataset, not to the ingestion default (src.ingestion.pipeline).
DEFAULT_MAX_CHUNK_CHARS = 800
DEFAULT_OVERLAP_SENTENCES = 1
# src/ingestion/pipeline.py uses a fixed 100-character overlap for the baseline.
BASELINE_OVERLAP_CHARS = 100

CHUNKER_CHOICES = ("arabic", "baseline", "structured")


@dataclass
class QuestionRemap:
    """Outcome of remapping one golden question."""

    question_id: str
    old_ids: list[str]
    new_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.new_ids != self.old_ids


@dataclass
class RemapReport:
    """Outcome of remapping a whole golden file."""

    results: list[QuestionRemap] = field(default_factory=list)

    @property
    def failures(self) -> list[QuestionRemap]:
        return [result for result in self.results if result.errors]

    @property
    def changed(self) -> list[QuestionRemap]:
        return [result for result in self.results if result.changed and not result.errors]

    @property
    def ambiguous(self) -> list[QuestionRemap]:
        return [result for result in self.results if result.warnings]


def chunk_source(
    text: str,
    chunker: str = "arabic",
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    overlap_sentences: int = DEFAULT_OVERLAP_SENTENCES,
) -> list[str]:
    """Chunk one source exactly like ingestion does for the given chunker."""
    display_text = clean_for_display(text)
    if chunker == "baseline":
        chunks = baseline_chunk_text(
            display_text,
            max_chunk_chars=max_chunk_chars,
            overlap_chars=BASELINE_OVERLAP_CHARS,
        )
    elif chunker == "structured":
        chunks = structured_chunk_text(
            display_text,
            max_chunk_chars=max_chunk_chars,
            overlap_sentences=overlap_sentences,
        )
    elif chunker == "arabic":
        chunks = arabic_chunk_text(
            display_text,
            max_chunk_chars=max_chunk_chars,
            overlap_sentences=overlap_sentences,
        )
    else:
        raise ValueError(f"unsupported chunker {chunker!r}; choose from {CHUNKER_CHOICES}")
    return [chunk.text for chunk in chunks]


def chunk_golden_sources(
    golden_data: dict,
    chunker: str = "arabic",
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    overlap_sentences: int = DEFAULT_OVERLAP_SENTENCES,
) -> dict[str, list[str]]:
    """Re-chunk every source document, preserving the file's source order."""
    return {
        doc["source_id"]: chunk_source(
            doc["text"],
            chunker=chunker,
            max_chunk_chars=max_chunk_chars,
            overlap_sentences=overlap_sentences,
        )
        for doc in golden_data["source_documents"]
    }


def locate_evidence(evidence: str, sources: dict[str, list[str]]) -> list[str]:
    """Return every chunk ID whose text contains ``evidence`` verbatim."""
    hits: list[str] = []
    for source_id, chunks in sources.items():
        for index, chunk in enumerate(chunks):
            if evidence in chunk:
                hits.append(f"{source_id}::{index}")
    return hits


def remap_question(
    question: dict,
    sources: dict[str, list[str]],
) -> QuestionRemap:
    """Recompute one question's chunk IDs from its verbatim evidence."""
    result = QuestionRemap(
        question_id=question.get("id", "<missing id>"),
        old_ids=list(question.get("relevant_chunk_ids", [])),
    )
    evidence_list = question.get("evidence") or []
    if not evidence_list:
        result.errors.append("no evidence passages stored; cannot remap safely")
        return result

    located: list[str] = []
    for evidence in evidence_list:
        hits = locate_evidence(evidence, sources)
        if not hits:
            result.errors.append(f"evidence not found in any chunk: {evidence!r}")
            continue
        if len(hits) > 1:
            result.warnings.append(
                f"evidence occurs in {len(hits)} chunks (overlap/duplicated text): "
                f"{hits} :: {evidence!r}"
            )
        for chunk_id in hits:
            if chunk_id not in located:
                located.append(chunk_id)

    result.new_ids = located
    return result


def remap_dataset(
    golden_data: dict,
    chunker: str = "arabic",
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    overlap_sentences: int = DEFAULT_OVERLAP_SENTENCES,
) -> RemapReport:
    """Remap every question in a loaded golden dataset."""
    sources = chunk_golden_sources(
        golden_data,
        chunker=chunker,
        max_chunk_chars=max_chunk_chars,
        overlap_sentences=overlap_sentences,
    )
    return RemapReport(
        results=[remap_question(question, sources) for question in golden_data["questions"]]
    )


def apply_report(golden_data: dict, report: RemapReport) -> None:
    """Write remapped IDs back into the loaded dataset (in place)."""
    by_id = {result.question_id: result for result in report.results}
    for question in golden_data["questions"]:
        result = by_id.get(question["id"])
        if result is not None and not result.errors:
            question["relevant_chunk_ids"] = list(result.new_ids)


def load_golden(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_golden(path: Path, golden_data: dict) -> None:
    """Write JSON back, preserving the file's newline style and final newline."""
    raw = path.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    trailing = newline if raw.endswith(b"\n") else ""
    text = json.dumps(golden_data, ensure_ascii=False, indent=2).replace("\n", newline)
    path.write_bytes((text + trailing).encode("utf-8"))


def print_report(report: RemapReport) -> None:
    for result in report.results:
        for warning in result.warnings:
            print(f"[WARN] {result.question_id}: {warning}")
        for error in result.errors:
            print(f"[FAIL] {result.question_id}: {error}", file=sys.stderr)
        if result.errors:
            continue
        if result.changed:
            print(f"[CHANGED] {result.question_id}: {result.old_ids} -> {result.new_ids}")
        else:
            print(f"[OK] {result.question_id}: {result.new_ids}")
    print(
        f"\nSummary: {len(report.results)} questions, {len(report.changed)} changed, "
        f"{len(report.ambiguous)} ambiguous, {len(report.failures)} failed"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("golden", type=Path, help="Golden dataset JSON file")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would change without writing (default)",
    )
    mode.add_argument(
        "--write",
        action="store_true",
        help="Rewrite relevant_chunk_ids in the golden file",
    )
    parser.add_argument(
        "--chunker",
        choices=CHUNKER_CHOICES,
        default="arabic",
        help="Chunking strategy to remap against (default: arabic)",
    )
    parser.add_argument(
        "--max-chunk-chars",
        type=int,
        default=DEFAULT_MAX_CHUNK_CHARS,
        help=f"Maximum chunk size (default: {DEFAULT_MAX_CHUNK_CHARS})",
    )
    parser.add_argument(
        "--overlap-sentences",
        type=int,
        default=DEFAULT_OVERLAP_SENTENCES,
        help=(
            "Sentence overlap for the arabic/structured chunkers "
            f"(default: {DEFAULT_OVERLAP_SENTENCES}); the baseline chunker uses "
            f"a fixed {BASELINE_OVERLAP_CHARS}-character overlap like ingestion"
        ),
    )
    args = parser.parse_args(argv)

    golden_data = load_golden(args.golden)
    report = remap_dataset(
        golden_data,
        chunker=args.chunker,
        max_chunk_chars=args.max_chunk_chars,
        overlap_sentences=args.overlap_sentences,
    )
    print_report(report)

    if report.failures:
        print(
            f"\n{len(report.failures)} question(s) failed; refusing to write.",
            file=sys.stderr,
        )
        return 1

    if args.write:
        apply_report(golden_data, report)
        write_golden(args.golden, golden_data)
        print(f"\nWrote {args.golden}")
    else:
        print("\nDry run: no files were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
