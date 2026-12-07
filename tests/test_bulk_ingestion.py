import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from src.embeddings.base import HashEmbedding
from src.ingestion.bulk import (
    content_sha256,
    inspect_quality,
    load_state,
    mark_batch_rolled_back,
    minhash_signature,
    rollback_batch,
    run_bulk,
    signature_similarity,
)
from src.ingestion.pipeline import ingest_document

ARABIC_TEXT = (
    "العلم نور يضيء طريق الإنسان، وبه ترتقي الأمم وتتقدم المجتمعات. "
    "طلب العلم فريضة على كل مسلم ومسلمة، والمتعلم الصادق لا يستعجل الثمرة. "
    "من أتقن الأساس بنى عليه، ومن أهمل الأصل ضاع فرعه. "
    "قراءة كتاب واحدة بتمعن خير من قراءة عشرين بلا فهم. "
    "والسؤال مفتاح الفهم، والمراجعة حبل لا ينقطع. "
) * 2


def write_doc(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


class FakeEmbedding:
    name = "fake-embedding"
    dimensions = 8


def recording_ingest(calls: list, fail_on: str | None = None):
    def ingest(**kwargs):
        calls.append(kwargs["source_id"])
        if fail_on and kwargs["source_id"] == fail_on:
            raise RuntimeError("simulated crash")
        return {"n_chunks": 3, "source_id": kwargs["source_id"]}

    return ingest


# ---------------------------------------------------------------------------
# Quality gate
# ---------------------------------------------------------------------------

def test_quality_accepts_real_arabic_text():
    assert inspect_quality(ARABIC_TEXT) == []


def test_quality_rejects_empty_and_short():
    assert inspect_quality("") == ["empty"]
    assert "too-short" in inspect_quality("نص قصير")


def test_quality_rejects_mojibake_and_latin_padding():
    assert "mojibake" in inspect_quality(ARABIC_TEXT + "\ufffd" * 40)
    assert "not-mostly-arabic" in inspect_quality("This is English text. " * 30)


def test_quality_rejects_template_repetition():
    repeated = "\n".join(["السؤال الأول: ما الإعراب؟"] * 40)
    reasons = inspect_quality(repeated)
    assert "template-repetition" in reasons
    assert "single-line-inflation" in reasons


# ---------------------------------------------------------------------------
# Runner: dedup, resume, reject log, batch tagging
# ---------------------------------------------------------------------------

def test_document_dedup_on_rerun(tmp_path):
    doc = write_doc(tmp_path, "doc.txt", ARABIC_TEXT)
    calls: list = []
    kwargs = dict(
        sources=[{"source_id": "doc_v1", "path": str(doc)}],
        embedding_model=FakeEmbedding(),
        batch_id="batch_1",
        state_path=tmp_path / "state.json",
        reject_log_path=tmp_path / "rejects.jsonl",
        ingest_fn=recording_ingest(calls),
    )

    first = run_bulk(**kwargs)
    second = run_bulk(**kwargs)

    assert first["ingested"] == 1
    assert second["ingested"] == 0
    assert second["skipped"] == 1
    assert calls == ["doc_v1"]  # embedded once, never twice


def test_minhash_detects_near_duplicates():
    variant = ARABIC_TEXT.replace(" ", "  ") + "\nسطر إضافي صغير."
    unrelated = "الجبر فرع من الرياضيات يدرس المعادلات والمجهولات والمتباينات. " * 6

    same = signature_similarity(minhash_signature(ARABIC_TEXT), minhash_signature(variant))
    different = signature_similarity(
        minhash_signature(ARABIC_TEXT), minhash_signature(unrelated)
    )

    assert same > 0.9
    assert different < 0.3


def test_run_bulk_rejects_near_duplicate_document(tmp_path):
    original = write_doc(tmp_path, "original.txt", ARABIC_TEXT)
    variant = write_doc(tmp_path, "variant.txt", ARABIC_TEXT.replace(" ", "  ") + "\nزيادة صغيرة.")
    reject_log = tmp_path / "rejects.jsonl"

    summary = run_bulk(
        sources=[
            {"source_id": "original_v1", "path": str(original)},
            {"source_id": "variant_v1", "path": str(variant)},
        ],
        embedding_model=FakeEmbedding(),
        batch_id="batch_1",
        state_path=tmp_path / "state.json",
        reject_log_path=reject_log,
        ingest_fn=recording_ingest([]),
    )

    assert summary["ingested"] == 1
    assert summary["rejected"] == 1
    records = [json.loads(line) for line in reject_log.read_text(encoding="utf-8").splitlines()]
    assert records[0]["reasons"] == ["near-duplicate-of:original_v1"]



    doc1 = write_doc(tmp_path, "one.txt", ARABIC_TEXT)
    doc2 = write_doc(tmp_path, "two.txt", ARABIC_TEXT + "\nنص إضافي مختلف تمامًا للمقارنة.")
    sources = [
        {"source_id": "one_v1", "path": str(doc1)},
        {"source_id": "two_v1", "path": str(doc2)},
    ]
    state = tmp_path / "state.json"
    calls: list = []

    crashed = run_bulk(
        sources=sources,
        embedding_model=FakeEmbedding(),
        batch_id="batch_1",
        state_path=state,
        reject_log_path=tmp_path / "rejects.jsonl",
        ingest_fn=recording_ingest(calls, fail_on="two_v1"),
        near_duplicate_threshold=None,  # doc2 is intentionally similar to doc1
    )
    assert crashed["ingested"] == 1
    assert crashed["failed"] == 1
    assert load_state(state)["documents"]["two_v1"]["status"] == "failed"

    resumed = run_bulk(
        sources=sources,
        embedding_model=FakeEmbedding(),
        batch_id="batch_2",
        state_path=state,
        reject_log_path=tmp_path / "rejects.jsonl",
        ingest_fn=recording_ingest(calls),
        near_duplicate_threshold=None,
    )
    assert resumed["skipped"] == 1  # one_v1 was not redone
    assert resumed["ingested"] == 1  # two_v1 retried
    assert calls.count("one_v1") == 1
    assert calls.count("two_v1") == 2


def test_reject_log_records_reasons(tmp_path):
    bad = write_doc(tmp_path, "short.txt", "نص قصير")
    good = write_doc(tmp_path, "good.txt", ARABIC_TEXT)
    reject_log = tmp_path / "rejects.jsonl"

    summary = run_bulk(
        sources=[
            {"source_id": "short_v1", "path": str(bad)},
            {"source_id": "good_v1", "path": str(good)},
        ],
        embedding_model=FakeEmbedding(),
        batch_id="batch_1",
        state_path=tmp_path / "state.json",
        reject_log_path=reject_log,
        ingest_fn=recording_ingest([]),
    )

    assert summary["rejected"] == 1
    assert summary["ingested"] == 1
    records = [json.loads(line) for line in reject_log.read_text(encoding="utf-8").splitlines()]
    assert records[0]["source_id"] == "short_v1"
    assert "too-short" in records[0]["reasons"]
    assert records[0]["sha256"] == content_sha256("نص قصير")


def test_batch_id_and_provenance_reach_metadata(tmp_path):
    doc = write_doc(tmp_path, "doc.txt", ARABIC_TEXT)
    captured: dict = {}

    def capture(**kwargs):
        captured.update(kwargs)
        return {"n_chunks": 1}

    run_bulk(
        sources=[{"source_id": "doc_v1", "path": str(doc), "branch": "adab", "title": "كتاب"}],
        embedding_model=FakeEmbedding(),
        batch_id="batch_42",
        state_path=tmp_path / "state.json",
        reject_log_path=tmp_path / "rejects.jsonl",
        ingest_fn=capture,
    )

    metadata = captured["metadata"]
    assert metadata["ingest_batch_id"] == "batch_42"
    assert metadata["content_sha256"] == content_sha256(ARABIC_TEXT)
    assert metadata["branch"] == "adab"
    assert metadata["title"] == "كتاب"
    assert captured["chunk_dedup_hashes"] == set()


def test_sha256_mismatch_fails_instead_of_ingesting(tmp_path):
    doc = write_doc(tmp_path, "doc.txt", ARABIC_TEXT)
    summary = run_bulk(
        sources=[{"source_id": "doc_v1", "path": str(doc), "expected_sha256": "deadbeef"}],
        embedding_model=FakeEmbedding(),
        batch_id="batch_1",
        state_path=tmp_path / "state.json",
        reject_log_path=tmp_path / "rejects.jsonl",
        ingest_fn=recording_ingest([]),
    )
    assert summary["failed"] == 1
    assert summary["ingested"] == 0


def test_dry_run_writes_nothing(tmp_path):
    doc = write_doc(tmp_path, "doc.txt", ARABIC_TEXT)
    state = tmp_path / "state.json"
    reject_log = tmp_path / "rejects.jsonl"
    summary = run_bulk(
        sources=[{"source_id": "doc_v1", "path": str(doc)}],
        embedding_model=None,
        batch_id="batch_1",
        state_path=state,
        reject_log_path=reject_log,
        dry_run=True,
    )
    assert summary["dry_run"] is True
    assert summary["ingested"] == 1
    assert not state.exists()
    assert not reject_log.exists()


# ---------------------------------------------------------------------------
# Pipeline integration (real Qdrant in a temp dir)
# ---------------------------------------------------------------------------

@pytest.fixture
def isolated_qdrant(monkeypatch, tmp_path):
    from src.retrieval.vector_store import reset_client_for_testing

    reset_client_for_testing()
    monkeypatch.setattr(
        "src.retrieval.vector_store.DEFAULT_LOCAL_PATH", str(tmp_path / "qdrant_local")
    )
    monkeypatch.delenv("QDRANT_URL", raising=False)
    yield
    reset_client_for_testing()


def test_chunk_dedup_keeps_ids_stable_and_skips_repeats(isolated_qdrant):
    embedding_model = HashEmbedding(dims=32)
    seen: set[str] = set()

    first = ingest_document(
        source_id="first_v1",
        raw_text=ARABIC_TEXT,
        embedding_model=embedding_model,
        chunk_dedup_hashes=seen,
    )
    second = ingest_document(
        source_id="second_v1",
        raw_text=ARABIC_TEXT,  # identical content, different source
        embedding_model=embedding_model,
        chunk_dedup_hashes=seen,
    )

    assert first["n_chunks"] > 0
    assert second["n_chunks"] == 0  # everything was already seen
    assert len(seen) == first["n_chunks"]  # one hash per stored chunk


def test_without_dedup_same_text_is_ingested_twice(isolated_qdrant):
    embedding_model = HashEmbedding(dims=32)
    first = ingest_document("a_v1", ARABIC_TEXT, embedding_model)
    second = ingest_document("b_v1", ARABIC_TEXT, embedding_model)
    assert first["n_chunks"] > 0
    assert second["n_chunks"] == first["n_chunks"]


def test_normalization_parity_ingest_vs_query(isolated_qdrant):
    """The same normalize_for_retrieval must serve both paths: text ingested
    with diacritics must be retrievable by the diacritic-free question."""
    embedding_model = HashEmbedding(dims=32)
    ingest_document(
        source_id="diacritics_v1",
        raw_text="العِلْمُ نُورٌ يُضِيءُ طَرِيقَ الإِنْسَانِ.",
        embedding_model=embedding_model,
    )
    from src.retrieval.query_pipeline import retrieve_passages

    chunks, _ = retrieve_passages(
        question="العلم نور يضيء طريق الانسان",
        embedding_model=embedding_model,
    )
    assert chunks
    assert chunks[0]["source_id"] == "diacritics_v1"


def test_rollback_batch_deletes_only_that_batch(isolated_qdrant):
    embedding_model = HashEmbedding(dims=32)
    ingest_document(
        "batch_a_v1",
        ARABIC_TEXT,
        embedding_model,
        metadata={"ingest_batch_id": "batch_a"},
    )
    ingest_document(
        "batch_b_v1",
        ARABIC_TEXT + "\nنص مختلف للدفعة الثانية.",
        embedding_model,
        metadata={"ingest_batch_id": "batch_b"},
    )

    deleted = rollback_batch("batch_a")
    assert sum(deleted.values()) >= 1

    from src.retrieval.vector_store import collection_for_chunker, get_client

    client = get_client()
    collection = collection_for_chunker("arabic", embedding_model.dimensions)
    remaining, _ = client.scroll(collection_name=collection, limit=100, with_payload=True)
    source_ids = {point.payload["source_id"] for point in remaining}
    assert "batch_a_v1" not in source_ids
    assert "batch_b_v1" in source_ids


def test_mark_batch_rolled_back_resets_state(tmp_path):
    doc = write_doc(tmp_path, "doc.txt", ARABIC_TEXT)
    state = tmp_path / "state.json"
    run_bulk(
        sources=[{"source_id": "doc_v1", "path": str(doc)}],
        embedding_model=FakeEmbedding(),
        batch_id="batch_x",
        state_path=state,
        reject_log_path=tmp_path / "rejects.jsonl",
        ingest_fn=recording_ingest([]),
    )
    assert load_state(state)["documents"]["doc_v1"]["status"] == "ingested"
    assert mark_batch_rolled_back("batch_x", state) == 1
    assert load_state(state)["documents"]["doc_v1"]["status"] == "rolled_back"
