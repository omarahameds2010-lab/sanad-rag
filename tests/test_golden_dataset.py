"""The golden retrieval sets are promises: these tests make them executable.

A golden question is only useful if its ``relevant_chunk_id`` really exists
and really contains the evidence for its ``reference_answer``. Chunk IDs are
produced by the ingestion pipeline as ``{source_id}::{chunk_index}`` using the
Arabic chunker with ``max_chunk_chars=800, overlap_sentences=1``; this test
re-runs that exact chunking and checks every question against it.
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from src.chunking.arabic_chunker import chunk_text
from src.ingestion.normalize import ARABIC_DIACRITICS, clean_for_display

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_FILES = [
    ROOT / "data" / "golden_dataset" / "sample_golden.json",
    ROOT / "data" / "golden_dataset" / "sanad_library_golden.json",
]

# Grammatical glue that carries no evidence on its own.
STOPWORDS = {
    "من", "في", "على", "إلى", "عن", "أن", "إن", "ما", "لا", "لم", "لن", "هل", "قد",
    "هو", "هي", "هم", "نحن", "أنت", "كان", "كانت", "مع", "أو", "ثم", "لكن", "بل",
    "حتى", "هذا", "هذه", "ذلك", "التي", "الذي", "كما", "بين", "كل", "بعض", "غير",
    "عند", "بعد", "قبل", "حيث", "إذا", "مثل", "يا", "أي", "كذلك", "فقط",
    "به", "بها", "له", "لها", "لهم", "فيه", "فيها", "عليه", "عليها", "منها",
    "منه", "إليه", "وهو", "وهي", "ومن", "وفي", "وعلى", "وما", "ولا", "وقد",
}

# At least this share of the reference answer's content words must be found
# verbatim in the referenced chunks. Paraphrase is allowed; drift is not.
MIN_EVIDENCE_COVERAGE = 0.8


def _normalize(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _content_tokens(text: str) -> list[str]:
    return [t for t in _normalize(text).split() if len(t) >= 3 and t not in STOPWORDS]


def _chunked_sources(golden_data: dict) -> dict[str, list[str]]:
    return {
        doc["source_id"]: [
            chunk.text
            for chunk in chunk_text(
                clean_for_display(doc["text"]),
                max_chunk_chars=800,
                overlap_sentences=1,
            )
        ]
        for doc in golden_data["source_documents"]
    }


@pytest.mark.parametrize("golden_path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_every_relevant_chunk_id_exists_and_supports_its_answer(golden_path):
    golden_data = json.loads(golden_path.read_text(encoding="utf-8"))
    sources = _chunked_sources(golden_data)
    questions = golden_data["questions"]
    assert questions, f"{golden_path.name} has no questions"

    seen_ids = set()
    for question in questions:
        qid = question["id"]
        assert qid not in seen_ids, f"duplicate question id: {qid}"
        seen_ids.add(qid)

        relevant_ids = question["relevant_chunk_ids"]
        assert relevant_ids, f"{qid}: no relevant_chunk_ids"

        referenced_texts = []
        for chunk_id in relevant_ids:
            source_id, separator, index = chunk_id.partition("::")
            assert separator == "::", f"{qid}: malformed chunk id {chunk_id!r}"
            assert source_id in sources, f"{qid}: unknown source {source_id!r}"
            assert index.isdigit(), f"{qid}: non-numeric chunk index in {chunk_id!r}"
            chunks = sources[source_id]
            assert int(index) < len(chunks), (
                f"{qid}: {chunk_id} does not exist ({source_id} has {len(chunks)} chunks)"
            )
            referenced_texts.append(chunks[int(index)])

        evidence_text = _normalize(" ".join(referenced_texts))
        tokens = _content_tokens(question["reference_answer"])
        assert tokens, f"{qid}: reference_answer has no content words"

        missing = [token for token in tokens if token not in evidence_text]
        coverage = (len(tokens) - len(missing)) / len(tokens)
        assert coverage >= MIN_EVIDENCE_COVERAGE, (
            f"{qid}: reference_answer evidence coverage {coverage:.0%} < "
            f"{MIN_EVIDENCE_COVERAGE:.0%}; missing from {relevant_ids}: {missing}"
        )
