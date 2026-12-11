"""Citation Guard: deterministic validation of LLM citations.

No network and no real LLM: the guard is pure string/set logic, and the
pipeline tests reuse the isolated Qdrant fixture pattern from
tests/test_query_pipeline.py.
"""

import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from src.embeddings.base import HashEmbedding
from src.generation.citation_guard import guard_citations
from src.generation.llm_client import FakeLLM, GenerationResult
from src.ingestion.pipeline import ingest_document
from src.retrieval.query_pipeline import answer_question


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


CONTEXT = [
    {"chunk_id": "doc-a::parent::0", "raw_text": "first"},
    {"chunk_id": "doc-b::parent::1", "raw_text": "second"},
]


# ---------------------------------------------------------------------------
# Unit: the guard itself
# ---------------------------------------------------------------------------

def test_valid_citations_are_unchanged():
    result = guard_citations(
        "Answer [doc-a::parent::0] and [doc-b::parent::1].",
        ["doc-a::parent::0", "doc-b::parent::1"],
        CONTEXT,
    )
    assert result.ok is True
    assert result.cited_ids == ["doc-a::parent::0", "doc-b::parent::1"]
    assert result.unknown_ids == []
    assert result.repaired is False
    assert result.notes == []


def test_bogus_id_dropped_and_duplicates_deduped():
    result = guard_citations(
        "Answer [doc-a::parent::0].",
        ["doc-a::parent::0", "ghost::chunk::9", "doc-a::parent::0"],
        CONTEXT,
    )
    assert result.ok is False
    assert result.cited_ids == ["doc-a::parent::0"]
    assert result.unknown_ids == ["ghost::chunk::9"]
    assert result.repaired is True
    assert any("ghost::chunk::9" in note for note in result.notes)
    assert any("duplicate" in note for note in result.notes)


def test_answer_mentioning_unknown_id_is_flagged():
    result = guard_citations(
        "See [ghost::chunk::9] for details.",
        ["doc-a::parent::0"],
        CONTEXT,
    )
    assert result.ok is False
    assert result.cited_ids == ["doc-a::parent::0"]
    assert result.unknown_ids == []
    assert result.repaired is False
    assert any("ghost::chunk::9" in note for note in result.notes)


def test_known_id_mentioned_in_answer_is_not_flagged():
    result = guard_citations("As [doc-a::parent::0] says.", [], CONTEXT)
    assert result.ok is True
    assert result.notes == []


def test_empty_context_drops_every_citation():
    result = guard_citations("Answer.", ["doc-a::parent::0"], [])
    assert result.ok is False
    assert result.cited_ids == []
    assert result.unknown_ids == ["doc-a::parent::0"]
    assert result.repaired is True


def test_empty_context_without_citations_is_ok():
    result = guard_citations("لا توجد معلومات كافية.", [], [])
    assert result.ok is True
    assert result.cited_ids == []
    assert result.unknown_ids == []
    assert result.repaired is False


# ---------------------------------------------------------------------------
# Integration: answer_question repairs citations
# ---------------------------------------------------------------------------

class _PartlyBogusLLM(FakeLLM):
    name = "partly-bogus-llm"

    def generate(self, question, context_chunks):
        real = context_chunks[0]["chunk_id"]
        return GenerationResult("See [ghost-chunk-42].", [real, "ghost-chunk-42", real])


class _UngroundedLLM(FakeLLM):
    name = "ungrounded-llm"

    def generate(self, question, context_chunks):
        return GenerationResult("I am not sure.", ["ghost::chunk::1"])


class _GroundedFallback(FakeLLM):
    name = "grounded-fallback"

    def generate(self, question, context_chunks):
        return GenerationResult("Grounded answer.", [context_chunks[0]["chunk_id"]])


def _ingest(embedding_model):
    ingest_document(
        source_id="doc-" + uuid.uuid4().hex,
        raw_text="القاهرة هي عاصمة مصر. النيل هو أطول نهر في أفريقيا.",
        embedding_model=embedding_model,
    )


def test_answer_question_repairs_bogus_citations(isolated_qdrant):
    embedding_model = HashEmbedding(dims=32)
    _ingest(embedding_model)

    result = answer_question(
        question="ما هي عاصمة مصر؟",
        embedding_model=embedding_model,
        primary_llm=_PartlyBogusLLM(),
        chunker_type="arabic",
    )

    retrieved = set(result["retrieved_chunk_ids"])
    assert result["cited_chunk_ids"]
    assert all(chunk_id in retrieved for chunk_id in result["cited_chunk_ids"])
    assert result["unknown_cited_ids"] == ["ghost-chunk-42"]
    assert result["citations_repaired"] is True


def test_all_unknown_citations_retry_once_with_fallback(isolated_qdrant):
    embedding_model = HashEmbedding(dims=32)
    _ingest(embedding_model)

    result = answer_question(
        question="ما هي عاصمة مصر؟",
        embedding_model=embedding_model,
        primary_llm=_UngroundedLLM(),
        fallback_llm=_GroundedFallback(),
        chunker_type="arabic",
    )

    assert result["cited_chunk_ids"] == result["retrieved_chunk_ids"][:1]
    assert result["unknown_cited_ids"] == []
    assert result["citations_repaired"] is True
    assert "citation retry" in result["model_used"]


def test_all_unknown_citations_without_fallback_return_guarded_answer(isolated_qdrant):
    embedding_model = HashEmbedding(dims=32)
    _ingest(embedding_model)

    result = answer_question(
        question="ما هي عاصمة مصر؟",
        embedding_model=embedding_model,
        primary_llm=_UngroundedLLM(),
        chunker_type="arabic",
    )

    assert result["cited_chunk_ids"] == []
    assert result["unknown_cited_ids"] == ["ghost::chunk::1"]
    assert result["citations_repaired"] is True
