"""The golden retrieval sets are promises: these tests make them executable.

A golden question is only useful if its ``relevant_chunk_id`` really exists
and really contains the evidence for its ``reference_answer``. Chunk IDs are
produced by the ingestion pipeline as ``{source_id}::{chunk_index}`` using the
Arabic chunker with ``max_chunk_chars=800, overlap_sentences=1``; this test
re-runs that exact chunking and checks every question against it.

Each question also stores verbatim ``evidence`` passages quoted from its
referenced chunks. Those passages are what makes the set re-chunkable: the
remap tool (``scripts/remap_golden_ids.py``) relocates them after changing
chunker parameters, so the final test here checks that remapping under the
unchanged configuration reproduces the stored chunk IDs exactly.
"""

import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import build_benchmark_v1
import pytest
from remap_golden_ids import remap_dataset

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

_GOLDEN_CACHE: dict[Path, dict] = {}
_SOURCES_CACHE: dict[Path, dict[str, list[str]]] = {}


def _load_golden(golden_path: Path) -> dict:
    if golden_path not in _GOLDEN_CACHE:
        _GOLDEN_CACHE[golden_path] = json.loads(golden_path.read_text(encoding="utf-8"))
    return _GOLDEN_CACHE[golden_path]


def _cached_sources(golden_path: Path) -> dict[str, list[str]]:
    if golden_path not in _SOURCES_CACHE:
        _SOURCES_CACHE[golden_path] = _chunked_sources(_load_golden(golden_path))
    return _SOURCES_CACHE[golden_path]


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


@pytest.mark.parametrize("golden_path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_every_question_stores_verbatim_evidence(golden_path):
    golden_data = _load_golden(golden_path)
    for question in golden_data["questions"]:
        qid = question["id"]
        evidence = question.get("evidence")
        assert isinstance(evidence, list) and evidence, f"{qid}: missing non-empty evidence list"
        for passage in evidence:
            assert isinstance(passage, str) and passage.strip(), f"{qid}: empty evidence passage"


@pytest.mark.parametrize("golden_path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_every_evidence_is_verbatim_in_a_referenced_chunk(golden_path):
    golden_data = _load_golden(golden_path)
    sources = _cached_sources(golden_path)
    for question in golden_data["questions"]:
        qid = question["id"]
        referenced = []
        for chunk_id in question["relevant_chunk_ids"]:
            source_id, _, index = chunk_id.partition("::")
            referenced.append(sources[source_id][int(index)])
        for passage in question["evidence"]:
            assert any(passage in chunk for chunk in referenced), (
                f"{qid}: evidence is not a verbatim substring of any referenced chunk: {passage!r}"
            )


@pytest.mark.parametrize("golden_path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_remap_reproduces_stored_ids_on_unchanged_chunking(golden_path):
    golden_data = _load_golden(golden_path)
    report = remap_dataset(golden_data)
    failures = {result.question_id: result.errors for result in report.failures}
    assert not failures, f"{golden_path.name}: remap failed: {failures}"
    by_id = {result.question_id: result for result in report.results}
    for question in golden_data["questions"]:
        result = by_id[question["id"]]
        assert result.new_ids == question["relevant_chunk_ids"], (
            f"{question['id']}: remapped {result.new_ids} != "
            f"stored {question['relevant_chunk_ids']}"
        )


def test_benchmark_v1_has_at_least_300_questions():
    golden_data = _load_golden(ROOT / "data" / "golden_dataset" / "sanad_library_golden.json")
    assert len(golden_data["questions"]) >= 300


def test_benchmark_v1_spec_reproduces_the_golden_file():
    """The spec is the frozen source of truth: re-resolving it must give
    exactly the questions/evidence/chunk IDs stored in the golden file."""
    golden_data = _load_golden(build_benchmark_v1.GOLDEN_PATH)
    spec = build_benchmark_v1.load_json(build_benchmark_v1.SPEC_PATH)
    problems = build_benchmark_v1.check(golden_data, spec)
    assert not problems, problems


@pytest.mark.parametrize("golden_path", GOLDEN_FILES, ids=lambda p: p.stem)
def test_every_manifest_source_matches_its_sha256(golden_path):
    """No unaudited files: any golden source that is in the corpus manifest
    must be byte-identical (SHA-256 and char count) to the pinned file."""
    manifest = {
        source["source_id"]: source
        for source in json.loads(
            (ROOT / "data" / "knowledge" / "corpus_manifest.json").read_text(encoding="utf-8")
        )["sources"]
    }
    golden_data = _load_golden(golden_path)
    for document in golden_data["source_documents"]:
        source_id = document["source_id"]
        if source_id not in manifest:
            continue
        entry = manifest[source_id]
        text = document["text"]
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert digest == entry["sha256"], f"{source_id}: SHA-256 differs from the manifest"
        assert len(text) == entry["chars"], f"{source_id}: char count differs from the manifest"
