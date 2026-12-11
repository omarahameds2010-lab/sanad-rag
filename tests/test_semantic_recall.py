"""Optional semantic recall on top of the learned-memory store.

The contract these tests pin down:
- the lexical matcher stays the always-available arm (no embeddings, no
  model: nothing changes);
- a memory with no lexical overlap is still recalled when it has a stored
  embedding and a high cosine similarity to the question;
- embeddings never cross tenant boundaries, for reads or writes;
- the backfill script is idempotent, resumable and dry-runnable.

Everything runs against a temp SQLite file and a deterministic fake model:
no network, no bge-m3, no real vectors.
"""

import os
import sys
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import backfill_memory_embeddings
import pytest

from src.embeddings.base import EmbeddingModel
from src.learning.memory import (
    get_memory_embeddings,
    teach_memory,
    upsert_memory_embedding,
)
from src.learning.recall import recall_memories


@pytest.fixture
def learning_db(tmp_path, monkeypatch):
    """Isolate the learned-memory SQLite file per test."""
    db = tmp_path / "sanad.db"
    monkeypatch.setattr("src.learning.memory.DEFAULT_DB_PATH", db)
    yield db


class TopicEmbedding(EmbeddingModel):
    """Deterministic fake: texts about the same topic get the same unit vector.

    Not a quality embedding (it only knows a handful of keywords) but exactly
    enough to prove the semantic arm is wired: two texts about Paris are
    cosine 1.0 even when they share no tokens, and they are orthogonal to
    texts about Cairo or to anything unknown.
    """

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


SEMANTIC_MEMORY = ("باريس مدينة النور.", "أين تقع باريس؟")
SEMANTIC_QUESTION = "ما هي عاصمة فرنسا؟"  # shares no content token with the memory


def test_semantic_recall_finds_memory_without_lexical_overlap(learning_db):
    model = TopicEmbedding()
    memory = teach_memory(content=SEMANTIC_MEMORY[0], question=SEMANTIC_MEMORY[1])
    vector = model.embed([SEMANTIC_MEMORY[0]])[0]
    assert upsert_memory_embedding(memory["memory_id"], model.name, vector) is True

    # The lexical matcher alone cannot bridge the vocabulary gap.
    assert recall_memories(SEMANTIC_QUESTION) == []

    recalled = recall_memories(SEMANTIC_QUESTION, embedding_model=model, min_score=0.5)
    assert [m["memory_id"] for m in recalled] == [memory["memory_id"]]
    # Measured default (docs/learning.md): semantic_weight=0.9, so a
    # pure-semantic match at cosine 1.0 scores 0.9 and clears 0.5.
    assert recalled[0]["score"] == pytest.approx(0.9)


class FixedEmbedding(EmbeddingModel):
    """Returns the same vector for every text, so a test controls the cosine."""

    name = "fixed-fake"

    def __init__(self, vector: list[float]):
        self.vector = vector

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [list(self.vector) for _ in texts]

    @property
    def dimensions(self) -> int:
        return len(self.vector)


def test_measured_defaults_admit_a_half_cosine_semantic_match(learning_db):
    import math

    memory = teach_memory(
        content="معلومة بلا كلمات مشتركة مع السؤال.",
        question="سؤال مخزن مختلف تماماً؟",
    )
    upsert_memory_embedding(memory["memory_id"], FixedEmbedding.name, [1.0, 0.0])
    model = FixedEmbedding([0.5, math.sqrt(3) / 2])  # cosine = 0.5 exactly

    # semantic_weight=0.9 * 0.5 = 0.45: clears the measured 0.4 threshold...
    assert recall_memories("استفسار تاني خالص", embedding_model=model)
    # ...but not the old 0.55 one.
    assert (
        recall_memories("استفسار تاني خالص", embedding_model=model, min_score=0.55)
        == []
    )


def test_recall_falls_back_to_lexical_when_no_embeddings_exist(learning_db):
    model = TopicEmbedding()
    memory = teach_memory(content="القاهرة هي عاصمة مصر.", question="ما هي عاصمة مصر؟")

    recalled = recall_memories("ما عاصمة مصر؟", embedding_model=model)
    assert [m["memory_id"] for m in recalled] == [memory["memory_id"]]


def test_semantic_model_failure_falls_back_to_lexical(learning_db):
    memory = teach_memory(content="القاهرة هي عاصمة مصر.", question="ما هي عاصمة مصر؟")

    class ExplodingEmbedding(TopicEmbedding):
        name = "exploding-fake"

        def embed(self, texts):
            raise RuntimeError("model unavailable")

    # A stored vector for this model means the code will try to embed the
    # question; the exception must be swallowed, not raised to the caller.
    upsert_memory_embedding(memory["memory_id"], ExplodingEmbedding.name, [1.0, 0.0, 0.0])
    recalled = recall_memories("ما عاصمة مصر؟", embedding_model=ExplodingEmbedding())
    assert [m["memory_id"] for m in recalled] == [memory["memory_id"]]


def test_dimension_mismatch_is_ignored(learning_db):
    model = TopicEmbedding()
    memory = teach_memory(content="القاهرة هي عاصمة مصر.", question="ما هي عاصمة مصر؟")
    # A stale vector from a different model size: skipped, not scored.
    upsert_memory_embedding(memory["memory_id"], model.name, [1.0, 0.0])

    recalled = recall_memories("ما عاصمة مصر؟", embedding_model=model)
    assert [m["memory_id"] for m in recalled] == [memory["memory_id"]]


def test_embeddings_stay_inside_their_tenant(learning_db):
    model = TopicEmbedding()
    memory = teach_memory(
        content=SEMANTIC_MEMORY[0], question=SEMANTIC_MEMORY[1], tenant_id="tenant-a"
    )
    vector = model.embed([SEMANTIC_MEMORY[0]])[0]
    assert (
        upsert_memory_embedding(
            memory["memory_id"], model.name, vector, tenant_id="tenant-a"
        )
        is True
    )

    # Neither writing nor reading a vector crosses the tenant boundary.
    assert (
        upsert_memory_embedding(
            memory["memory_id"], model.name, vector, tenant_id="tenant-b"
        )
        is False
    )
    assert (
        get_memory_embeddings(model.name, [memory["memory_id"]], tenant_id="tenant-b")
        == {}
    )
    assert get_memory_embeddings(model.name, [memory["memory_id"]], tenant_id="tenant-a")

    # Semantic recall stays tenant-scoped too.
    assert (
        recall_memories(
            SEMANTIC_QUESTION, embedding_model=model, tenant_id="tenant-b", min_score=0.5
        )
        == []
    )
    assert recall_memories(
        SEMANTIC_QUESTION, embedding_model=model, tenant_id="tenant-a", min_score=0.5
    )


def test_forget_memory_deletes_its_embeddings(learning_db):
    from src.learning.memory import forget_memory

    model = TopicEmbedding()
    memory = teach_memory(content=SEMANTIC_MEMORY[0], question=SEMANTIC_MEMORY[1])
    upsert_memory_embedding(memory["memory_id"], model.name, [1.0, 0.0, 0.0])
    assert get_memory_embeddings(model.name, [memory["memory_id"]])

    assert forget_memory(memory["memory_id"]) is True
    assert get_memory_embeddings(model.name, [memory["memory_id"]]) == {}


def test_backfill_is_idempotent(learning_db):
    model = TopicEmbedding()
    first = teach_memory(content=SEMANTIC_MEMORY[0], question=SEMANTIC_MEMORY[1])
    second = teach_memory(content="القاهرة عاصمة مصر.", question="ما عاصمة مصر؟")

    summary = backfill_memory_embeddings.backfill(batch_size=1, embedding_model=model)
    assert summary["embedded"] == 2
    assert summary["batches"] == 2
    assert set(get_memory_embeddings(model.name)) == {
        first["memory_id"],
        second["memory_id"],
    }

    again = backfill_memory_embeddings.backfill(batch_size=10, embedding_model=model)
    assert again["pending"] == 0
    assert again["embedded"] == 0
    assert len(get_memory_embeddings(model.name)) == 2


def test_backfill_limit_is_resumable(learning_db):
    model = TopicEmbedding()
    for index in range(3):
        teach_memory(content=f"معلومة رقم {index} عن القاهرة.")

    assert backfill_memory_embeddings.backfill(limit=1, embedding_model=model)["embedded"] == 1
    assert backfill_memory_embeddings.backfill(limit=1, embedding_model=model)["embedded"] == 1
    assert backfill_memory_embeddings.backfill(limit=1, embedding_model=model)["embedded"] == 1
    assert backfill_memory_embeddings.backfill(limit=1, embedding_model=model)["embedded"] == 0
    assert len(get_memory_embeddings(model.name)) == 3


def test_backfill_dry_run_writes_nothing(learning_db):
    model = TopicEmbedding()
    teach_memory(content="القاهرة عاصمة مصر.")

    summary = backfill_memory_embeddings.backfill(dry_run=True, embedding_model=model)
    assert summary["pending"] == 1
    assert summary["embedded"] == 0
    assert get_memory_embeddings(model.name) == {}
