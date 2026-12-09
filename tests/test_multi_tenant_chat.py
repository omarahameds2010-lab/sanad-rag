"""Multi-tenant memory isolation and the grounded /chat contract.

The hard security requirement is one line: a tenant must never match another
tenant's memory. These tests prove it at the store, recall and API layers.
"""

import os
import sqlite3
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
    teach_memory,
)
from src.learning.recall import (
    memory_visible_to,
    recall_memories,
    style_rank,
)


@pytest.fixture
def learning_db(tmp_path, monkeypatch):
    db = tmp_path / "sanad.db"
    monkeypatch.setattr("src.learning.memory.DEFAULT_DB_PATH", db)
    yield db


@pytest.fixture
def isolated_qdrant(monkeypatch, tmp_path):
    from src.retrieval.vector_store import reset_client_for_testing

    reset_client_for_testing()
    monkeypatch.setattr(
        "src.retrieval.vector_store.DEFAULT_LOCAL_PATH", str(tmp_path / "qdrant")
    )
    monkeypatch.delenv("QDRANT_URL", raising=False)
    yield
    reset_client_for_testing()


@pytest.fixture
def chat_client(learning_db, isolated_qdrant, monkeypatch):
    from src.api import deps
    from src.api.main import app
    from src.security import get_valid_api_keys, rate_limiter

    monkeypatch.setattr(deps, "warmup_embedding_model", lambda: None)
    monkeypatch.setattr(deps, "_get_embedding_model", lambda: HashEmbedding(dims=32))
    monkeypatch.setattr(deps, "_get_llm_clients", lambda: (FakeLLM(), None))
    rate_limiter.buckets.clear()
    with TestClient(app) as test_client:
        keys = get_valid_api_keys()
        if keys:
            test_client.headers.update({"X-API-Key": next(iter(keys))})
        yield test_client


QUESTION = "ما إعراب الفاعل في جملة كتب الطالب الدرس؟"
CONTENT = "الفاعل مرفوع، وعلامة رفعه الضمة."


# ---------------------------------------------------------------------------
# A. Migration: an old database is upgraded in place, rows read as 'default'
# ---------------------------------------------------------------------------

def test_old_database_is_upgraded_without_losing_rows(learning_db):
    conn = sqlite3.connect(learning_db)
    conn.executescript(
        """
        CREATE TABLE learned_memories (
            memory_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL DEFAULT 'fact',
            question TEXT,
            content TEXT NOT NULL,
            source TEXT,
            branch TEXT,
            tags TEXT,
            fingerprint TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'active',
            use_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_used_at TEXT
        );
        CREATE TABLE answer_feedback (
            feedback_id TEXT PRIMARY KEY,
            question TEXT NOT NULL,
            answer TEXT,
            rating INTEGER NOT NULL,
            correction TEXT,
            memory_id TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    conn.execute(
        """INSERT INTO learned_memories
           (memory_id, kind, question, content, fingerprint, created_at, updated_at)
           VALUES ('mem_legacy', 'fact', ?, ?, 'legacy-fp', '2026-01-01', '2026-01-01')""",
        (QUESTION, CONTENT),
    )
    conn.execute(
        """INSERT INTO answer_feedback
           (feedback_id, question, rating, created_at)
           VALUES ('fb_legacy', ?, 1, '2026-01-01')""",
        (QUESTION,),
    )
    conn.commit()
    conn.close()

    items = list_memories()["items"]
    assert len(items) == 1
    assert items[0]["memory_id"] == "mem_legacy"
    assert items[0]["tenant_id"] == "default"
    assert items[0]["user_id"] is None
    assert items[0]["scope"] == "private"

    # Old rows stay recallable and countable, and feedback survived.
    assert recall_memories(QUESTION)[0]["memory_id"] == "mem_legacy"
    assert memory_stats()["total_memories"] == 1
    assert memory_stats()["feedback_entries"] == 1


# ---------------------------------------------------------------------------
# B/C. Isolation: tenants, users, and deliberate sharing
# ---------------------------------------------------------------------------

def test_tenant_a_memory_is_invisible_to_tenant_b(learning_db):
    teach_memory(content=CONTENT, question=QUESTION, tenant_id="tenant-a")

    assert [m["content"] for m in recall_memories(QUESTION, tenant_id="tenant-a")] == [CONTENT]
    assert recall_memories(QUESTION, tenant_id="tenant-b") == []
    assert list_memories(tenant_id="tenant-b")["total"] == 0
    assert memory_stats(tenant_id="tenant-b")["total_memories"] == 0


def test_same_fact_can_exist_in_two_tenants_but_dedups_inside_one(learning_db):
    a = teach_memory(content=CONTENT, question=QUESTION, tenant_id="tenant-a")
    b = teach_memory(content=CONTENT, question=QUESTION, tenant_id="tenant-b")
    again = teach_memory(content=CONTENT, question=QUESTION, tenant_id="tenant-a")

    assert a["memory_id"] != b["memory_id"]
    assert b["duplicate"] is False
    assert again["duplicate"] is True
    assert again["memory_id"] == a["memory_id"]
    assert list_memories(tenant_id="tenant-a")["total"] == 1
    assert list_memories(tenant_id="tenant-b")["total"] == 1


def test_private_memory_is_per_user_inside_one_tenant(learning_db):
    memory = teach_memory(
        content=CONTENT, question=QUESTION, tenant_id="t1", user_id="student-a"
    )

    assert recall_memories(QUESTION, tenant_id="t1", user_id="student-a")
    assert recall_memories(QUESTION, tenant_id="t1", user_id="student-b") == []
    # An admin/dev caller without a user id still sees the tenant.
    assert recall_memories(QUESTION, tenant_id="t1")
    assert list_memories(tenant_id="t1", user_id="student-b")["total"] == 0
    assert get_memory(memory["memory_id"], tenant_id="t2") is None
    assert forget_memory(memory["memory_id"], tenant_id="t2") is False


def test_tenant_and_shared_memories_are_visible_to_other_users(learning_db):
    tenant_q, shared_q, private_q = (
        "سؤال القاعدة المشتركة",
        "سؤال المعلومة العامة",
        "سؤال السر الخاص",
    )
    teach_memory(
        content="قاعدة مشتركة داخل المساحة.",
        question=tenant_q,
        tenant_id="t1",
        user_id="student-a",
        scope="tenant",
    )
    teach_memory(
        content="معلومة مشتركة بين الجميع.",
        question=shared_q,
        tenant_id="t1",
        user_id="student-a",
        scope="shared",
    )
    teach_memory(
        content="سر خاص بصاحبه فقط.",
        question=private_q,
        tenant_id="t1",
        user_id="student-a",
        scope="private",
    )

    assert recall_memories(tenant_q, tenant_id="t1", user_id="student-b")
    assert recall_memories(shared_q, tenant_id="t1", user_id="student-b")
    assert recall_memories(private_q, tenant_id="t1", user_id="student-b") == []
    # The owner still recalls their own private memory.
    assert recall_memories(private_q, tenant_id="t1", user_id="student-a")


def test_feedback_teaches_only_inside_its_tenant(learning_db):
    record_feedback(QUESTION, rating=-1, correction="الفاعل مرفوع دائمًا.", tenant_id="tenant-a")
    assert recall_memories("الفاعل مرفوع", tenant_id="tenant-a")
    assert recall_memories("الفاعل مرفوع", tenant_id="tenant-b") == []


def test_visibility_and_style_helpers():
    assert memory_visible_to({"scope": "private", "user_id": "a"}, "a") is True
    assert memory_visible_to({"scope": "private", "user_id": "a"}, "b") is False
    assert memory_visible_to({"scope": "tenant", "user_id": "a"}, "b") is True
    assert memory_visible_to({"scope": "shared", "user_id": "a"}, "b") is True
    # Pre-scoping rows have no owner and stay readable in their tenant.
    assert memory_visible_to({"scope": "private", "user_id": None}, "b") is True

    global_rule = {"memory_id": "g", "tags": [], "created_at": "2026-01-02"}
    student_rule = {"memory_id": "s", "tags": ["role:student"], "created_at": "2026-01-01"}
    ordered = style_rank([global_rule, student_rule], "student")
    assert [m["memory_id"] for m in ordered] == ["s", "g"]
    # A rule tagged for another role is not applicable at all.
    assert [m["memory_id"] for m in style_rank([global_rule, student_rule], "teacher")] == [
        "g"
    ]
    assert [m["memory_id"] for m in style_rank([global_rule, student_rule], None)] == ["g"]


# ---------------------------------------------------------------------------
# D. /chat
# ---------------------------------------------------------------------------

def test_chat_is_grounded_and_keeps_learned_ids_out_of_citations(chat_client):
    ingest_document(
        source_id="doc-chat-" + uuid.uuid4().hex,
        raw_text="الفاعل اسم مرفوع يدل على من قام بالفعل.",
        embedding_model=HashEmbedding(dims=32),
    )
    memory = teach_memory(
        content=CONTENT,
        question=QUESTION,
        tenant_id="tenant-a",
        user_id="student-a",
    )

    response = chat_client.post(
        "/chat",
        json={"question": QUESTION, "tenant_id": "tenant-a", "user_id": "student-a"},
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "answer",
        "cited_chunk_ids",
        "learned_memory_ids",
        "model_used",
        "retrieval_ms",
        "generation_ms",
    }
    assert body["answer"]
    assert body["learned_memory_ids"] == [memory["memory_id"]]
    assert all(not cid.startswith("learned::") for cid in body["cited_chunk_ids"])

    other = chat_client.post(
        "/chat", json={"question": QUESTION, "tenant_id": "tenant-b"}
    )
    assert other.status_code == 200
    assert other.json()["learned_memory_ids"] == []


def test_chat_reads_tenant_headers_when_body_is_silent(chat_client):
    ingest_document(
        source_id="doc-chat-h-" + uuid.uuid4().hex,
        raw_text="الفاعل اسم مرفوع يدل على من قام بالفعل.",
        embedding_model=HashEmbedding(dims=32),
    )
    teach_memory(content=CONTENT, question=QUESTION, tenant_id="tenant-h", user_id="u1")
    response = chat_client.post(
        "/chat",
        json={"question": QUESTION},
        headers={"X-Tenant-Id": "tenant-h", "X-User-Id": "u1"},
    )
    assert response.status_code == 200
    assert response.json()["learned_memory_ids"]


def test_chat_requires_auth_when_keys_configured(chat_client):
    from src.security import get_valid_api_keys

    if not get_valid_api_keys():
        pytest.skip("auth disabled in dev mode")
    response = chat_client.post(
        "/chat", json={"question": QUESTION}, headers={"X-API-Key": ""}
    )
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# F. Backward compatibility of the learning API
# ---------------------------------------------------------------------------

def test_legacy_learning_calls_without_tenant_headers_stay_on_default(chat_client):
    response = chat_client.post(
        "/learn", json={"content": CONTENT, "question": QUESTION}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["tenant_id"] == "default"
    assert body["user_id"] is None
    assert body["scope"] == "private"

    listing = chat_client.get("/learned")
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    assert chat_client.get("/learning/stats").json()["total_memories"] >= 1
    assert chat_client.post("/recall", json={"question": QUESTION}).json()["count"] >= 1


def test_headers_scope_the_learning_api_and_cross_tenant_delete_is_404(chat_client):
    created = chat_client.post(
        "/learn",
        json={"content": CONTENT, "question": QUESTION},
        headers={"X-Tenant-Id": "tenant-a", "X-User-Id": "student-a"},
    )
    assert created.status_code == 201
    memory = created.json()
    assert memory["tenant_id"] == "tenant-a"
    assert memory["user_id"] == "student-a"

    assert (
        chat_client.get("/learned", headers={"X-Tenant-Id": "tenant-b"}).json()["total"]
        == 0
    )
    assert (
        chat_client.delete(
            f"/learned/{memory['memory_id']}", headers={"X-Tenant-Id": "tenant-b"}
        ).status_code
        == 404
    )
    assert (
        chat_client.delete(
            f"/learned/{memory['memory_id']}", headers={"X-Tenant-Id": "tenant-a"}
        ).status_code
        == 200
    )


def test_overlong_tenant_id_is_rejected(chat_client):
    response = chat_client.get(
        "/learned", headers={"X-Tenant-Id": "x" * 101}
    )
    assert response.status_code == 422
