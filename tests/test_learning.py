import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from src.embeddings.base import HashEmbedding
from src.generation.llm_client import FakeLLM
from src.ingestion.pipeline import ingest_document
from src.learning.memory import (
    forget_memory,
    get_memory,
    list_memories,
    memory_stats,
    record_feedback,
    teach_many,
    teach_memory,
)
from src.learning.recall import recall_memories, score_memory, tokenize
from src.retrieval.query_pipeline import (
    answer_question,
    recall_learned_passages,
    retrieve_passages,
)


@pytest.fixture
def learning_db(tmp_path, monkeypatch):
    """Isolate the learned-memory SQLite file per test.

    The default path is resolved at call time, so patching the module
    attribute is enough (see src/learning/memory.py::_resolve_db_path).
    """
    db = tmp_path / "sanad.db"
    monkeypatch.setattr("src.learning.memory.DEFAULT_DB_PATH", db)
    yield db


@pytest.fixture
def isolated_qdrant(monkeypatch, tmp_path):
    from src.retrieval.vector_store import reset_client_for_testing

    reset_client_for_testing()
    path = str(tmp_path / "qdrant_local")
    monkeypatch.setattr("src.retrieval.vector_store.DEFAULT_LOCAL_PATH", path)
    monkeypatch.delenv("QDRANT_URL", raising=False)
    yield
    reset_client_for_testing()


# ---------------------------------------------------------------------------
# Store + recall unit tests
# ---------------------------------------------------------------------------

def test_teach_then_recall_with_arabic_normalization(learning_db):
    teach_memory(
        content="القاهرة هي عاصمة مصر.",
        question="ما هي عاصمة مصر؟",
        branch="misc",
    )
    recalled = recall_memories("ما عاصمة مصر؟")
    assert len(recalled) == 1
    assert recalled[0]["content"].startswith("القاهرة")
    assert recalled[0]["score"] >= 0.34


def test_recall_ignores_unrelated_question(learning_db):
    teach_memory(content="القاهرة هي عاصمة مصر.", question="ما هي عاصمة مصر؟")
    assert recall_memories("ما هو الإعراب في النحو؟") == []


def test_teach_is_idempotent(learning_db):
    first = teach_memory(content="الفاعل مرفوع.", question="ما إعراب الفاعل؟")
    second = teach_memory(content="الفاعل مرفوع.", question="ما إعراب الفاعل؟")
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert first["memory_id"] == second["memory_id"]
    assert list_memories()["total"] == 1


def test_recall_respects_branch(learning_db):
    teach_memory(content="المبتدأ مرفوع.", question="ما إعراب المبتدأ؟", branch="nahw")
    teach_memory(content="التشبيه من علم البيان.", question="من أي علم التشبيه؟", branch="balagha")
    assert recall_memories("إعراب المبتدأ", branch="nahw")[0]["branch"] == "nahw"
    assert recall_memories("التشبيه", branch="nahw") == []


def test_forget_memory(learning_db):
    memory = teach_memory(content="قاعدة مؤقتة للاختبار.")
    assert get_memory(memory["memory_id"]) is not None
    assert forget_memory(memory["memory_id"]) is True
    assert get_memory(memory["memory_id"]) is None
    assert forget_memory(memory["memory_id"]) is False


def test_feedback_correction_is_learned(learning_db):
    result = record_feedback(
        question="كم عدد سور القرآن؟",
        answer="110",
        rating=-1,
        correction="عدد سور القرآن 114 سورة.",
    )
    assert result["learned"] is True
    recalled = recall_memories("كم عدد سور القرآن؟")
    assert recalled[0]["kind"] == "correction"
    assert "114" in recalled[0]["content"]


def test_positive_feedback_promotes_answer(learning_db):
    answer = "عدد سور القرآن الكريم 114 سورة، وأولها الفاتحة."
    result = record_feedback(question="كم سورة في القرآن؟", answer=answer, rating=1)
    assert result["learned"] is True
    assert recall_memories("كم سورة في القرآن؟")[0]["kind"] == "qa"


def test_negative_feedback_without_correction_teaches_nothing(learning_db):
    result = record_feedback(question="سؤال خاطئ", answer="إجابة", rating=-1)
    assert result["learned"] is False
    assert list_memories()["total"] == 0


def test_teach_many_counts_invalid_entries(learning_db):
    summary = teach_many(
        [
            {"content": "الاسم ثلاثة أنواع.", "branch": "nahw"},
            {"content": "", "branch": "nahw"},
            {"content": "الفعل مرفوع دائما.", "kind": "not-a-kind"},
        ]
    )
    assert summary["taught"] == 1
    assert summary["invalid"] == 2


def test_tokenize_maps_egyptian_colloquial():
    # "إيه" -> "ما" (stopword) so the meaningful tokens are the stems of
    # "عاصمة" (medial alef dropped) and "مصر".
    assert tokenize("إيه هي عاصمة مصر؟") == ["عصم", "مصر"]


def test_tokenize_handles_common_colloquial_forms():
    assert tokenize("ازاي أحسب مساحة الدايرة") == ["مسح", "داير"]
    assert tokenize("عايز فلوس") == ["مال"]
    assert tokenize("مين راح المدرسه؟") == ["ذهب", "مدرس"]
    assert "كيف" not in tokenize("ازاي")


def test_score_memory_exact_question(learning_db):
    memory = teach_memory(content="النحو علم يدرس أحكام الكلمة.", question="ما هو النحو؟")
    assert score_memory("ما هو النحو؟", memory) == 1.0


def test_stats(learning_db):
    teach_memory(content="الأولى.", branch="nahw")
    teach_memory(content="الثانية.", branch="sarf")
    record_feedback(question="سؤال", rating=0)
    stats = memory_stats()
    assert stats["total_memories"] == 2
    assert stats["by_branch"] == {"nahw": 1, "sarf": 1}
    assert stats["feedback_entries"] == 1


# ---------------------------------------------------------------------------
# Query pipeline integration
# ---------------------------------------------------------------------------

def test_answer_question_uses_learned_memory(isolated_qdrant, learning_db):
    embedding_model = HashEmbedding(dims=32)
    ingest_document(
        source_id="doc-" + str(uuid.uuid4()),
        raw_text="الماء سائل شفاف في درجة الحرارة العادية.",
        embedding_model=embedding_model,
    )
    memory = teach_memory(
        content="التركيب الكيميائي للماء هو H2O: ذرتا هيدروجين وذرة أكسجين.",
        question="ما التركيب الكيميائي للماء؟",
    )

    result = answer_question(
        question="ما التركيب الكيميائي للماء؟",
        embedding_model=embedding_model,
        primary_llm=FakeLLM(),
        chunker_type="arabic",
        use_learned_memory=True,
    )

    assert result["learned_memory_ids"] == [memory["memory_id"]]
    assert result["answer"].startswith("التركيب الكيميائي للماء")
    # Learned chunks are context, never document retrieval results.
    assert all(not cid.startswith("learned::") for cid in result["retrieved_chunk_ids"])


def test_style_rules_are_always_injected_after_evidence(isolated_qdrant, learning_db):
    """branch='style' memories are behaviour, not evidence: they must be in
    the LLM context of every answer, appended after the documents (so an
    extractive dev backend never echoes a rule as the answer), without
    appearing in learned_memory_ids or retrieved_chunk_ids."""
    embedding_model = HashEmbedding(dims=32)
    ingest_document(
        source_id="doc-" + str(uuid.uuid4()),
        raw_text="القاهرة عاصمة مصر.",
        embedding_model=embedding_model,
    )
    style = teach_memory(
        content="كن حازمًا مع المعلومة الخاطئة وصححها بوضوح.",
        question="ما أسلوب سند؟",
        kind="rule",
        branch="style",
    )

    seen: dict = {}

    class RecordingLLM(FakeLLM):
        name = "recording-llm"

        def generate(self, question, context_chunks):
            seen["context"] = context_chunks
            return super().generate(question, context_chunks)

    result = answer_question(
        question="ما عاصمة مصر؟",
        embedding_model=embedding_model,
        primary_llm=RecordingLLM(),
        chunker_type="arabic",
        use_learned_memory=True,
    )

    context = seen["context"]
    assert context[-1]["memory_id"] == style["memory_id"]
    assert context[-1]["is_style"] is True
    assert context[0]["source_id"] != "learned-style"
    assert style["memory_id"] not in result["learned_memory_ids"]
    assert result["answer"] == "القاهرة عاصمة مصر."
    # Not shown as extractive evidence either.
    assert all(p["source_id"] != "learned-style" for p in recall_learned_passages("ما عاصمة مصر؟"))


def test_answer_question_learning_is_opt_in(isolated_qdrant, learning_db):
    embedding_model = HashEmbedding(dims=32)
    ingest_document(
        source_id="doc-" + str(uuid.uuid4()),
        raw_text="النحو علم من علوم اللغة العربية.",
        embedding_model=embedding_model,
    )
    teach_memory(content="النحو يدرس أحكام الكلمة.", question="ما هو النحو؟")

    result = answer_question(
        question="ما هو النحو؟",
        embedding_model=embedding_model,
        primary_llm=FakeLLM(),
        chunker_type="arabic",
    )
    assert result["learned_memory_ids"] == []


def test_retrieve_passages_never_injects_learned_memory(isolated_qdrant, learning_db):
    """The evaluation harness calls this function: learned memories must not
    pollute precision/recall against the golden document chunk IDs."""
    embedding_model = HashEmbedding(dims=32)
    ingest_document(
        source_id="doc-" + str(uuid.uuid4()),
        raw_text="القاهرة عاصمة مصر.",
        embedding_model=embedding_model,
    )
    teach_memory(content="القاهرة عاصمة مصر.", question="ما عاصمة مصر؟")

    chunks, _ = retrieve_passages(
        question="ما عاصمة مصر؟",
        embedding_model=embedding_model,
        chunker_type="arabic",
    )
    assert all(not chunk["chunk_id"].startswith("learned::") for chunk in chunks)


def test_recall_learned_passages_skips_source_scoped_queries(learning_db):
    teach_memory(content="الفاعل مرفوع.", question="ما إعراب الفاعل؟", branch="nahw")
    assert recall_learned_passages("إعراب الفاعل", branch="nahw")
    assert recall_learned_passages("إعراب الفاعل", source_ids=["some-doc"]) == []


# ---------------------------------------------------------------------------
# API tests (no Qdrant needed: the learning endpoints are pure SQLite)
# ---------------------------------------------------------------------------

@pytest.fixture
def client(learning_db, monkeypatch):
    from src.api.main import app
    from src.security import get_valid_api_keys, rate_limiter

    # The app lifespan warms the real embedding model; learning endpoints
    # never need it, so skip the multi-second load in tests.
    monkeypatch.setattr("src.api.deps.warmup_embedding_model", lambda: None)
    rate_limiter.buckets.clear()
    with TestClient(app) as test_client:
        keys = get_valid_api_keys()
        if keys:
            test_client.headers.update({"X-API-Key": next(iter(keys))})
        yield test_client


def test_api_learn_recall_list_forget(client):
    response = client.post(
        "/learn",
        json={
            "content": "جمع المذكر السالم يرفع بالواو وينصب ويجر بالياء.",
            "question": "كيف يعرب جمع المذكر السالم؟",
            "branch": "nahw",
            "tags": ["إعراب"],
        },
    )
    assert response.status_code == 201
    memory = response.json()
    assert memory["duplicate"] is False

    recalled = client.post("/recall", json={"question": "إعراب جمع المذكر السالم"})
    assert recalled.status_code == 200
    assert recalled.json()["memories"][0]["memory_id"] == memory["memory_id"]

    listing = client.get("/learned", params={"branch": "nahw"})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    deleted = client.delete(f"/learned/{memory['memory_id']}")
    assert deleted.status_code == 200
    assert client.get(f"/learned/{memory['memory_id']}").status_code == 404


def test_api_learn_bulk_and_stats(client):
    response = client.post(
        "/learn/bulk",
        json={
            "memories": [
                {"content": "الخبر مرفوع.", "branch": "nahw"},
                {"content": "المفعول به منصوب.", "branch": "nahw"},
                {"content": "", "branch": "nahw"},
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["taught"] == 2
    assert body["invalid"] == 1

    stats = client.get("/learning/stats")
    assert stats.status_code == 200
    assert stats.json()["total_memories"] == 2


def test_api_feedback_learns_correction(client):
    response = client.post(
        "/feedback",
        json={
            "question": "ما وزن كلمة استخرج؟",
            "answer": "مفعل",
            "rating": -1,
            "correction": "وزن استخرج: استفعل.",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["learned"] is True
    assert body["memory_id"].startswith("mem_")


def test_api_learn_rejects_invalid_kind(client):
    response = client.post("/learn", json={"content": "نص", "kind": "ليس-نوعا"})
    assert response.status_code == 422


def test_api_learn_requires_auth_when_keys_configured(client):
    from src.security import get_valid_api_keys

    if not get_valid_api_keys():
        pytest.skip("auth disabled in dev mode")
    response = client.post("/learn", json={"content": "نص"}, headers={"X-API-Key": ""})
    assert response.status_code == 401
