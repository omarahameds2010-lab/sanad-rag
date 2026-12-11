"""In-process recall caches: invalidation, parity and tenant isolation.

The cache is an optimization with three hard contracts:
- a write (teach/forget/backfill) is visible on the very next recall;
- the cached path ranks exactly like the uncached algorithm;
- a snapshot is never served across tenants.

Everything here runs on temp SQLite files with deterministic fake models:
no bge-m3, no network.
"""

import os
import sys
from typing import ClassVar

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from src.embeddings.base import EmbeddingModel
from src.ingestion.normalize import normalize_for_retrieval
from src.learning import recall
from src.learning.memory import (
    forget_memory,
    get_memory_embeddings,
    list_memories,
    teach_memory,
    upsert_memory_embedding,
)
from src.learning.recall import (
    _cosine_scores,
    _idf_weights,
    _lexical_score,
    recall_memories,
    tokenize,
)


@pytest.fixture
def learning_db(tmp_path, monkeypatch):
    """Isolate the learned-memory SQLite file and the caches per test."""
    db = tmp_path / "sanad.db"
    monkeypatch.setattr("src.learning.memory.DEFAULT_DB_PATH", db)
    recall.clear_recall_caches()
    yield db
    recall.clear_recall_caches()


class TopicEmbedding(EmbeddingModel):
    """Deterministic fake: one unit axis per topic keyword, else a third axis."""

    name = "topic-fake"

    TOPICS: ClassVar[dict[str, int]] = {"فرنسا": 0, "باريس": 0, "مصر": 1, "القاهرة": 1}

    def _vector(self, text: str) -> list[float]:
        for keyword, index in self.TOPICS.items():
            if keyword in text:
                vector = [0.0, 0.0, 0.0]
                vector[index] = 1.0
                return vector
        return [0.0, 0.0, 1.0]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    @property
    def dimensions(self) -> int:
        return 3


def _reference_ranking(
    question: str,
    memories: list[dict],
    stored: dict[str, list[float]],
    model,
    semantic_weight: float = 0.9,
    min_score: float = 0.4,
    top_k: int = 5,
) -> list[str]:
    """The original uncached algorithm, kept as the parity oracle."""
    idf = _idf_weights(memories)
    default_weight = max(idf.values(), default=1.0)
    tokens = [
        set(tokenize(f"{memory.get('question') or ''} {memory.get('content') or ''}"))
        for memory in memories
    ]
    question_tokens = set(tokenize(question))
    normalized_question = normalize_for_retrieval(question)
    semantic = (
        _cosine_scores(model.embed_query(question), stored) if stored else {}
    )
    scored = []
    for index, memory in enumerate(memories):
        score = _lexical_score(
            normalized_question, question_tokens, memory, idf, default_weight, tokens[index]
        )
        if semantic:
            similarity = min(max(semantic.get(memory["memory_id"], 0.0), 0.0), 1.0)
            score = max(
                score, (1.0 - semantic_weight) * score + semantic_weight * similarity
            )
        if score >= min_score:
            scored.append({**memory, "score": round(score, 4)})
    scored.sort(
        key=lambda memory: (
            -memory["score"],
            -int(memory.get("use_count") or 0),
            memory.get("created_at") or "",
        )
    )
    return [memory["memory_id"] for memory in scored[:top_k]]


def test_teach_invalidates_the_cached_bank(learning_db, monkeypatch):
    first = teach_memory(content="القاهرة هي عاصمة مصر.", question="ما هي عاصمة مصر؟")
    assert [m["memory_id"] for m in recall_memories("ما عاصمة مصر؟")] == [
        first["memory_id"]
    ]

    calls = []
    original = recall.list_memories

    def counting_list_memories(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(recall, "list_memories", counting_list_memories)

    # Same bank version: served from the cache, no SQLite listing.
    recall_memories("ما عاصمة مصر؟")
    assert calls == []

    second = teach_memory(content="باريس هي عاصمة فرنسا.", question="ما هي عاصمة فرنسا؟")
    recalled = recall_memories("ما عاصمة فرنسا؟")
    assert calls == [1]
    assert [m["memory_id"] for m in recalled] == [second["memory_id"]]


def test_forget_invalidates_the_cached_bank(learning_db):
    memory = teach_memory(content="القاهرة هي عاصمة مصر.", question="ما هي عاصمة مصر؟")
    assert recall_memories("ما عاصمة مصر؟")

    assert forget_memory(memory["memory_id"]) is True
    assert recall_memories("ما عاصمة مصر؟") == []


def test_backfilled_embedding_invalidates_the_vector_cache(learning_db):
    model = TopicEmbedding()
    memory = teach_memory(content="باريس مدينة النور.", question="أين تقع باريس؟")

    # No vector yet: semantic recall cannot bridge the vocabulary gap.
    assert recall_memories("ما هي عاصمة فرنسا؟", embedding_model=model, min_score=0.5) == []

    upsert_memory_embedding(
        memory["memory_id"], model.name, model.embed(["باريس"])[0]
    )
    recalled = recall_memories(
        "ما هي عاصمة فرنسا؟", embedding_model=model, min_score=0.5
    )
    assert [m["memory_id"] for m in recalled] == [memory["memory_id"]]


def test_ranking_parity_with_the_uncached_path(learning_db):
    model = TopicEmbedding()
    corpus = [
        ("القاهرة هي عاصمة مصر.", "ما هي عاصمة مصر؟", "nahw"),
        ("باريس هي عاصمة فرنسا.", "ما هي عاصمة فرنسا؟", "nahw"),
        ("الفاعل مرفوع في الجملة الفعلية.", "ما إعراب الفاعل؟", "nahw"),
        ("المبتدأ مرفوع وعلامة رفعه الضمة.", "ما إعراب المبتدأ؟", "nahw"),
        ("التشبيه هو عقد المشابهة بين شيئين.", "ما هو التشبيه؟", "balagha"),
        ("الاستعارة تشبيه حُذف فيه أحد الطرفين.", "ما هي الاستعارة؟", "balagha"),
    ]
    for content, question, branch in corpus:
        teach_memory(content=content, question=question, branch=branch)
    # Store vectors for a subset so both the semantic and fallback paths run.
    for memory in list_memories(limit=100)["items"][:4]:
        upsert_memory_embedding(
            memory["memory_id"], model.name, model.embed([memory["content"]])[0]
        )

    memories = list_memories(status="active", limit=100000)["items"]
    stored = get_memory_embeddings(model.name)
    assert stored

    for question in (
        "ما عاصمة مصر؟",
        "إعراب المبتدأ",
        "ما هي الاستعارة؟",
        "سؤال لا يطابق أي شيء",
    ):
        for kwargs in (
            {},
            {"embedding_model": model},
            {"embedding_model": model, "semantic_weight": 0.5, "min_score": 0.3},
        ):
            # The oracle only gets vectors when the arm asks for semantics.
            oracle_stored = stored if "embedding_model" in kwargs else {}
            expected = _reference_ranking(question, memories, oracle_stored, model, **{
                key: value for key, value in kwargs.items() if key != "embedding_model"
            })
            actual = [
                m["memory_id"]
                for m in recall_memories(question, top_k=5, **kwargs)
            ]
            assert actual == expected, (question, kwargs)


def test_cache_never_crosses_tenants(learning_db):
    model = TopicEmbedding()
    tenant_a = teach_memory(
        content="باريس مدينة النور.",
        question="أين تقع باريس؟",
        tenant_id="tenant-a",
        scope="tenant",
    )
    tenant_b = teach_memory(
        content="القاهرة مدينة كبيرة.",
        question="أين تقع القاهرة؟",
        tenant_id="tenant-b",
        scope="tenant",
    )
    upsert_memory_embedding(
        tenant_a["memory_id"],
        model.name,
        model.embed(["باريس"])[0],
        tenant_id="tenant-a",
    )

    recalled_a = recall_memories(
        "ما هي عاصمة فرنسا؟", embedding_model=model, tenant_id="tenant-a", min_score=0.5
    )
    recalled_b = recall_memories(
        "ما هي عاصمة فرنسا؟", embedding_model=model, tenant_id="tenant-b", min_score=0.5
    )
    assert [m["memory_id"] for m in recalled_a] == [tenant_a["memory_id"]]
    assert recalled_b == []
    # The tenant-b view is not polluted by tenant-a's memory or vector.
    assert all(m["memory_id"] != tenant_a["memory_id"] for m in recalled_b)
    assert [m["memory_id"] for m in recall_memories("عاصمة القاهرة", tenant_id="tenant-b")] == [
        tenant_b["memory_id"]
    ]


def test_pure_python_cosine_fallback_matches_reference(monkeypatch):
    # Simulate a machine without NumPy: the cached matrix must still score
    # exactly like the uncached pure-Python cosine, zero vectors included.
    monkeypatch.setitem(sys.modules, "numpy", None)
    vectors = {"mem_a": [1.0, 0.0], "mem_b": [0.0, 2.0], "mem_c": [0.0, 0.0]}
    group = recall._build_vector_group(list(vectors), list(vectors.values()))
    assert group is not None and group.numpy is False
    snapshot = recall._EmbeddingSnapshot({2: group})
    cached = recall._cosine_scores_from_snapshot([3.0, 4.0], snapshot)
    reference = _cosine_scores([3.0, 4.0], vectors)
    assert cached == pytest.approx(reference)
    assert "mem_c" not in cached


def test_version_tracks_usage_updates(learning_db):
    from src.learning.memory import mark_memories_used, memory_bank_version

    memory = teach_memory(content="القاهرة هي عاصمة مصر.")
    before = memory_bank_version()
    mark_memories_used([memory["memory_id"]])
    assert memory_bank_version() != before
    recalled = recall_memories("ما عاصمة مصر؟")
    assert recalled[0]["use_count"] == 1
