"""Durable learned-memory store (SQLite).

Same philosophy as ``src/evaluation/storage.py``: the schema is small and
stable, so raw SQL is more transparent than an ORM, and the connection is
self-initializing so scripts/tests never depend on the API having started
first.

Three tables:
- ``learned_memories``: what SANAD has been taught (facts, Q&A, corrections,
  rules, definitions), with provenance, branch, tags and usage counters.
- ``answer_feedback``: the raw feedback log. A correction is also promoted
  into ``learned_memories`` so the next answer can use it; the log keeps the
  original question/answer pair for audit even if the memory is later
  deleted.
- ``memory_embeddings``: optional float32 vectors per (memory, model), used
  by semantic recall. Keyed by memory_id and always joined back to
  ``learned_memories`` so a tenant can never read another tenant's vectors.

Deduplication is by fingerprint (normalized question + content), so teaching
the same thing twice (e.g. re-running the teaching script) is idempotent.

Tenancy: every memory and feedback row carries ``tenant_id`` (``'default'``
for data written before scoping), an optional ``user_id`` and a ``scope``
(``private`` | ``tenant`` | ``shared``). Reads always filter by tenant; old
databases are upgraded in place without dropping rows.
"""

import hashlib
import json
import sqlite3
import uuid
from array import array
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from src.ingestion.normalize import normalize_for_retrieval

DEFAULT_DB_PATH = Path("data/sanad.db")

# Every memory belongs to a tenant. 'default' keeps pre-scoping databases (and
# header-less dev calls) readable exactly as before.
DEFAULT_TENANT_ID = "default"
MAX_SCOPE_ID_LENGTH = 100

# A deliberately small, closed vocabulary: free-form kinds would make the
# stats meaningless ("fact", "Fact", "معلومة" ... all different).
MEMORY_KINDS = ("fact", "qa", "correction", "rule", "definition")

# Who may read a memory inside its tenant: its owner, the whole tenant, or
# every tenant (shared teaching material).
MEMORY_SCOPES = ("private", "tenant", "shared")

SCHEMA = """
CREATE TABLE IF NOT EXISTS learned_memories (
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
    last_used_at TEXT,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    user_id TEXT,
    scope TEXT NOT NULL DEFAULT 'private'
);

CREATE INDEX IF NOT EXISTS idx_learned_memories_status
    ON learned_memories(status);
CREATE INDEX IF NOT EXISTS idx_learned_memories_branch
    ON learned_memories(branch);

CREATE TABLE IF NOT EXISTS answer_feedback (
    feedback_id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    answer TEXT,
    rating INTEGER NOT NULL,
    correction TEXT,
    memory_id TEXT,
    created_at TEXT NOT NULL,
    tenant_id TEXT NOT NULL DEFAULT 'default',
    user_id TEXT
);

CREATE TABLE IF NOT EXISTS memory_embeddings (
    memory_id TEXT NOT NULL,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    vector BLOB NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (memory_id, model)
);
CREATE INDEX IF NOT EXISTS idx_memory_embeddings_model
    ON memory_embeddings(model);
"""

# Columns added after the first release. Old databases are upgraded in place
# (PRAGMA table_info + ALTER TABLE), never rebuilt: the rows are user data.
LEARNING_COLUMNS = {
    "learned_memories": (
        ("tenant_id", "TEXT NOT NULL DEFAULT 'default'"),
        ("user_id", "TEXT"),
        ("scope", "TEXT NOT NULL DEFAULT 'private'"),
    ),
    "answer_feedback": (
        ("tenant_id", "TEXT NOT NULL DEFAULT 'default'"),
        ("user_id", "TEXT"),
    ),
}

# Created after the column upgrade: an old table has no tenant columns yet.
TENANT_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_learned_memories_tenant_status
    ON learned_memories(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_learned_memories_tenant_user
    ON learned_memories(tenant_id, user_id);
"""


def _resolve_db_path(db_path: Path | None) -> Path:
    """Resolve at call time, not at import time.

    Tests (and the teaching CLI ``--db`` flag) monkeypatch/replace the
    module-level default; a default argument evaluated once at import would
    silently keep writing to the real ``data/sanad.db``.
    """
    return Path(db_path) if db_path is not None else DEFAULT_DB_PATH


@contextmanager
def get_connection(db_path: Path | None = None):
    path = _resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _ensure_learning_columns(conn)
    conn.executescript(TENANT_INDEXES)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_learning_columns(conn: sqlite3.Connection) -> None:
    """Upgrade an old database in place, the way evaluation storage does."""
    for table, columns in LEARNING_COLUMNS.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, coltype in columns:
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {coltype}")


def init_learning_db(db_path: Path | None = None) -> None:
    with get_connection(db_path):
        pass


def memory_bank_version(
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> tuple[int, str, str, str]:
    """Cheap change token for in-process caches over one tenant's bank.

    Any write that changes what recall would see moves at least one aggregate:
    teaching inserts/updates ``updated_at``, forgetting deletes a row (count
    and max id move), and ``mark_memories_used`` moves ``last_used_at`` (which
    recall returns in the memory payload and uses as a tie-breaker). The token
    is computed from SQLite, not from in-process signals, so a second process
    writing to the same file invalidates the cache too.
    """
    tenant_id = _clean_tenant_id(tenant_id)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(updated_at), ''), "
            "COALESCE(MAX(memory_id), ''), COALESCE(MAX(last_used_at), '') "
            "FROM learned_memories WHERE tenant_id = ?",
            (tenant_id,),
        ).fetchone()
    return (int(row[0]), str(row[1]), str(row[2]), str(row[3]))


def memory_embeddings_version(
    model: str,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> tuple[int, str, str]:
    """Change token for one model's vectors inside one tenant.

    Backfilling or replacing a vector only touches ``memory_embeddings``, so
    the bank token alone would not notice it. The JOIN keeps the aggregate
    tenant-scoped: another tenant's backfill never invalidates this cache.
    """
    tenant_id = _clean_tenant_id(tenant_id)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(e.updated_at), ''), "
            "COALESCE(MAX(e.memory_id), '') "
            "FROM memory_embeddings e "
            "JOIN learned_memories m ON m.memory_id = e.memory_id "
            "WHERE e.model = ? AND m.tenant_id = ?",
            (model, tenant_id),
        ).fetchone()
    return (int(row[0]), str(row[1]), str(row[2]))


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _fingerprint(
    question: str | None,
    content: str,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> str:
    """Stable dedup key.

    The table's UNIQUE index predates tenancy and cannot be dropped without
    rebuilding the table, so the tenant is folded into the hash instead: the
    same fact taught in two tenants gets two different fingerprints, while
    the 'default' tenant keeps the exact historical value (old rows stay
    idempotent).
    """
    payload = f"{normalize_for_retrieval(question or '')}\n{normalize_for_retrieval(content)}"
    if tenant_id and tenant_id != DEFAULT_TENANT_ID:
        payload = f"tenant:{tenant_id}\n{payload}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _clean_tenant_id(tenant_id: str | None) -> str:
    value = (tenant_id or "").strip() or DEFAULT_TENANT_ID
    if len(value) > MAX_SCOPE_ID_LENGTH:
        raise ValueError(
            f"tenant_id must be at most {MAX_SCOPE_ID_LENGTH} characters"
        )
    return value


def _clean_user_id(user_id: str | None) -> str | None:
    value = (user_id or "").strip()
    if len(value) > MAX_SCOPE_ID_LENGTH:
        raise ValueError(f"user_id must be at most {MAX_SCOPE_ID_LENGTH} characters")
    return value or None


def _clean_scope(scope: str | None) -> str:
    value = (scope or "private").strip() or "private"
    if value not in MEMORY_SCOPES:
        raise ValueError(f"scope must be one of {MEMORY_SCOPES}, got {value!r}")
    return value


def _row_to_memory(row: sqlite3.Row) -> dict:
    memory = dict(row)
    try:
        memory["tags"] = json.loads(memory["tags"]) if memory.get("tags") else []
    except (json.JSONDecodeError, TypeError):
        memory["tags"] = []
    return memory


def _validate_teach_inputs(content: str, kind: str) -> str:
    content = (content or "").strip()
    if not content:
        raise ValueError("memory content must not be empty")
    if kind not in MEMORY_KINDS:
        raise ValueError(f"kind must be one of {MEMORY_KINDS}, got {kind!r}")
    return content


def teach_memory(
    content: str,
    question: str | None = None,
    kind: str = "fact",
    source: str = "user",
    branch: str | None = None,
    tags: list[str] | None = None,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    user_id: str | None = None,
    scope: str = "private",
) -> dict:
    """Teach SANAD one memory. Idempotent by normalized question+content.

    Returns the stored memory (with ``duplicate=True`` when it already
    existed). On a duplicate we only fill in missing metadata (branch/tags)
    instead of overwriting the original content.

    ``tenant_id``/``user_id``/``scope`` are keyword-only so every existing
    call keeps working; the tenant is part of the dedup fingerprint.
    """
    content = _validate_teach_inputs(content, kind)
    question = (question or "").strip() or None
    branch = (branch or "").strip() or None
    tags = [t.strip() for t in (tags or []) if t and t.strip()]
    tenant_id = _clean_tenant_id(tenant_id)
    user_id = _clean_user_id(user_id)
    scope = _clean_scope(scope)
    fingerprint = _fingerprint(question, content, tenant_id)
    now = _now()

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM learned_memories WHERE fingerprint = ? AND tenant_id = ?",
            (fingerprint, tenant_id),
        ).fetchone()
        if existing is not None:
            memory = _row_to_memory(existing)
            merged_tags = sorted({*memory["tags"], *tags})
            conn.execute(
                "UPDATE learned_memories SET branch = COALESCE(branch, ?), "
                "tags = ?, updated_at = ? WHERE memory_id = ?",
                (
                    branch,
                    json.dumps(merged_tags, ensure_ascii=False),
                    now,
                    memory["memory_id"],
                ),
            )
            memory.update(
                {"branch": memory["branch"] or branch, "tags": merged_tags, "duplicate": True}
            )
            return memory

        memory_id = f"mem_{uuid.uuid4().hex}"
        conn.execute(
            """INSERT INTO learned_memories
               (memory_id, kind, question, content, source, branch, tags,
                fingerprint, status, use_count, created_at, updated_at,
                tenant_id, user_id, scope)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', 0, ?, ?, ?, ?, ?)""",
            (
                memory_id,
                kind,
                question,
                content,
                source,
                branch,
                json.dumps(tags, ensure_ascii=False),
                fingerprint,
                now,
                now,
                tenant_id,
                user_id,
                scope,
            ),
        )
        row = conn.execute(
            "SELECT * FROM learned_memories WHERE memory_id = ?", (memory_id,)
        ).fetchone()
        memory = _row_to_memory(row)
        memory["duplicate"] = False
        return memory


class TeachSummary(TypedDict):
    """Typed result of ``teach_many``.

    A bare dict literal infers every value as ``object`` (the union of int
    and list[str]), which makes ``summary["invalid"] += 1`` unverifiable.
    Typing each key keeps the counters and the ID/error lists honest.
    """

    taught: int
    duplicates: int
    invalid: int
    memory_ids: list[str]
    errors: list[str]


def teach_many(
    entries: list[dict],
    source: str = "teaching-bank",
    branch: str | None = None,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    user_id: str | None = None,
    scope: str = "private",
) -> TeachSummary:
    """Teach a list of entries (dicts with content/question/kind/tags/branch).

    Invalid entries are counted, not fatal: one bad row must not stop a
    500-entry bank from loading. Returns a summary plus the stored IDs.
    """
    summary: TeachSummary = {
        "taught": 0,
        "duplicates": 0,
        "invalid": 0,
        "memory_ids": [],
        "errors": [],
    }
    for index, entry in enumerate(entries):
        try:
            memory = teach_memory(
                content=entry.get("content", ""),
                question=entry.get("question"),
                kind=entry.get("kind", "fact"),
                source=entry.get("source", source),
                branch=entry.get("branch", branch),
                tags=entry.get("tags"),
                db_path=db_path,
                tenant_id=tenant_id,
                user_id=user_id,
                scope=scope,
            )
        except (ValueError, TypeError, AttributeError) as exc:
            summary["invalid"] += 1
            if len(summary["errors"]) < 10:
                summary["errors"].append(f"entry {index}: {exc}")
            continue
        if memory.get("duplicate"):
            summary["duplicates"] += 1
        else:
            summary["taught"] += 1
            summary["memory_ids"].append(memory["memory_id"])
    return summary


def get_memory(
    memory_id: str,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> dict | None:
    tenant_id = _clean_tenant_id(tenant_id)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM learned_memories WHERE memory_id = ? AND tenant_id = ?",
            (memory_id, tenant_id),
        ).fetchone()
        return _row_to_memory(row) if row else None


def list_memories(
    kind: str | None = None,
    branch: str | None = None,
    status: str = "active",
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    user_id: str | None = None,
) -> dict:
    """Paged listing with the same filters the API exposes.

    Always tenant-scoped; ``user_id`` narrows it to one owner when given.
    """
    tenant_id = _clean_tenant_id(tenant_id)
    clauses = ["status = ?", "tenant_id = ?"]
    params: list = [status, tenant_id]
    if user_id:
        clauses.append("user_id = ?")
        params.append(_clean_user_id(user_id))
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    if branch:
        clauses.append("branch = ?")
        params.append(branch)
    if query:
        like = f"%{normalize_for_retrieval(query)}%"
        # Content/question are stored in display form, so a normalized LIKE
        # would miss diacritics. Compare both raw and normalized-ish forms.
        clauses.append("(content LIKE ? OR question LIKE ? OR content LIKE ? OR question LIKE ?)")
        params.extend([f"%{query}%", f"%{query}%", like, like])
    where = " AND ".join(clauses)
    limit = max(1, min(int(limit), 100000))
    offset = max(0, int(offset))
    with get_connection(db_path) as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM learned_memories WHERE {where}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM learned_memories WHERE {where} "
            "ORDER BY created_at DESC, memory_id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    return {
        "items": [_row_to_memory(row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def forget_memory(
    memory_id: str,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> bool:
    """Hard-delete one memory and its embeddings. Returns False when it never existed."""
    tenant_id = _clean_tenant_id(tenant_id)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM learned_memories WHERE memory_id = ? AND tenant_id = ?",
            (memory_id, tenant_id),
        )
        if cursor.rowcount > 0:
            # memory_id is globally unique, so this cannot touch another
            # tenant's vectors; it only runs after a successful scoped delete.
            conn.execute(
                "DELETE FROM memory_embeddings WHERE memory_id = ?", (memory_id,)
            )
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Optional memory embeddings (semantic recall)
# ---------------------------------------------------------------------------
# Vectors live in their own table so the learned-memory schema (and every old
# database) stays untouched: the table is created on demand by SCHEMA.
# They are float32 bytes in the machine's native order, written and read by
# the same process type, which is enough for a local SQLite file.


def _vector_to_blob(vector: list[float]) -> bytes:
    return array("f", (float(value) for value in vector)).tobytes()


def _blob_to_vector(blob: bytes) -> list[float]:
    values = array("f")
    values.frombytes(blob)
    return [float(value) for value in values]


def upsert_memory_embedding(
    memory_id: str,
    model: str,
    vector: list[float],
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> bool:
    """Store (or replace) one embedding for a memory visible to the tenant.

    Returns False when the memory does not exist in that tenant: a caller can
    never attach a vector to somebody else's memory id. ``model`` is the
    embedding model name, part of the key so two models can coexist.
    """
    tenant_id = _clean_tenant_id(tenant_id)
    model = (model or "").strip()
    if not model:
        raise ValueError("embedding model name must not be empty")
    values = [float(value) for value in vector]
    if not values:
        raise ValueError("embedding vector must not be empty")

    with get_connection(db_path) as conn:
        visible = conn.execute(
            "SELECT 1 FROM learned_memories WHERE memory_id = ? AND tenant_id = ?",
            (memory_id, tenant_id),
        ).fetchone()
        if visible is None:
            return False
        conn.execute(
            """INSERT INTO memory_embeddings
               (memory_id, model, dims, vector, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(memory_id, model) DO UPDATE SET
                   dims = excluded.dims,
                   vector = excluded.vector,
                   updated_at = excluded.updated_at""",
            (memory_id, model, len(values), _vector_to_blob(values), _now()),
        )
        return True


def get_memory_embeddings(
    model: str,
    memory_ids: list[str] | None = None,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> dict[str, list[float]]:
    """Read embeddings for one model, restricted to a tenant's memories.

    The JOIN on ``learned_memories.tenant_id`` is the isolation boundary: a
    memory id from another tenant returns nothing even if its vector exists.
    ``memory_ids=None`` reads every embedding of that model in the tenant;
    an explicit empty list reads nothing.
    """
    tenant_id = _clean_tenant_id(tenant_id)
    clauses = ["e.model = ?", "m.tenant_id = ?"]
    params: list = [model, tenant_id]
    if memory_ids is not None:
        ids = [str(memory_id) for memory_id in memory_ids]
        if not ids:
            return {}
        placeholders = ", ".join("?" for _ in ids)
        clauses.append(f"m.memory_id IN ({placeholders})")
        params.extend(ids)
    where = " AND ".join(clauses)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT e.memory_id, e.vector FROM memory_embeddings e "
            "JOIN learned_memories m ON m.memory_id = e.memory_id "
            f"WHERE {where}",
            params,
        ).fetchall()
    return {row["memory_id"]: _blob_to_vector(row["vector"]) for row in rows}


def delete_memory_embeddings(
    memory_id: str,
    model: str | None = None,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> int:
    """Delete a memory's embeddings (all models, or one) inside a tenant.

    Only rows whose memory is visible to the tenant are deleted; returns the
    number of deleted vectors.
    """
    tenant_id = _clean_tenant_id(tenant_id)
    sql = (
        "DELETE FROM memory_embeddings WHERE memory_id = ? "
        "AND memory_id IN ("
        "SELECT memory_id FROM learned_memories WHERE memory_id = ? AND tenant_id = ?"
        ")"
    )
    params: list = [memory_id, memory_id, tenant_id]
    if model is not None:
        sql += " AND model = ?"
        params.append(model)
    with get_connection(db_path) as conn:
        cursor = conn.execute(sql, params)
        return cursor.rowcount


def mark_memories_used(
    memory_ids: list[str],
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> None:
    if not memory_ids:
        return
    tenant_id = _clean_tenant_id(tenant_id)
    now = _now()
    with get_connection(db_path) as conn:
        conn.executemany(
            "UPDATE learned_memories SET use_count = use_count + 1, last_used_at = ? "
            "WHERE memory_id = ? AND tenant_id = ?",
            [(now, memory_id, tenant_id) for memory_id in memory_ids],
        )


def record_feedback(
    question: str,
    rating: int,
    answer: str | None = None,
    correction: str | None = None,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    user_id: str | None = None,
) -> dict:
    """Log feedback and learn from it.

    Learning rule (deliberately conservative):
    - a correction always becomes a ``correction`` memory tied to the
      question;
    - a positive rating with no correction promotes the answer to a ``qa``
      memory (only if the answer is long enough to be useful);
    - a negative rating without a correction is logged but teaches nothing
      (we know it was wrong, not what is right).
    """
    if rating not in (-1, 0, 1):
        raise ValueError("rating must be -1, 0 or 1")
    question = (question or "").strip()
    if not question:
        raise ValueError("question must not be empty")
    answer = (answer or "").strip() or None
    correction = (correction or "").strip() or None
    tenant_id = _clean_tenant_id(tenant_id)
    user_id = _clean_user_id(user_id)

    memory_id = None
    if correction:
        memory = teach_memory(
            content=correction,
            question=question,
            kind="correction",
            source="feedback",
            db_path=db_path,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        memory_id = memory["memory_id"]
    elif rating > 0 and answer and len(answer) >= 20:
        memory = teach_memory(
            content=answer,
            question=question,
            kind="qa",
            source="feedback",
            db_path=db_path,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        memory_id = memory["memory_id"]

    feedback_id = f"fb_{uuid.uuid4().hex}"
    with get_connection(db_path) as conn:
        conn.execute(
            """INSERT INTO answer_feedback
               (feedback_id, question, answer, rating, correction, memory_id,
                created_at, tenant_id, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                feedback_id,
                question,
                answer,
                rating,
                correction,
                memory_id,
                _now(),
                tenant_id,
                user_id,
            ),
        )
    return {"feedback_id": feedback_id, "memory_id": memory_id, "learned": memory_id is not None}


def list_feedback(
    limit: int = 50,
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> list[dict]:
    """Recent feedback rows inside one tenant (never another tenant's)."""
    tenant_id = _clean_tenant_id(tenant_id)
    limit = max(1, min(int(limit), 500))
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM answer_feedback WHERE tenant_id = ? "
            "ORDER BY created_at DESC LIMIT ?",
            (tenant_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def memory_stats(
    db_path: Path | None = None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
) -> dict:
    """Counts inside one tenant (never another tenant's rows)."""
    tenant_id = _clean_tenant_id(tenant_id)
    with get_connection(db_path) as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM learned_memories "
            "WHERE status = 'active' AND tenant_id = ?",
            (tenant_id,),
        ).fetchone()[0]
        by_kind = {
            row["kind"]: row["n"]
            for row in conn.execute(
                "SELECT kind, COUNT(*) AS n FROM learned_memories "
                "WHERE status = 'active' AND tenant_id = ? "
                "GROUP BY kind ORDER BY n DESC",
                (tenant_id,),
            )
        }
        by_branch = {
            (row["branch"] or "unassigned"): row["n"]
            for row in conn.execute(
                "SELECT branch, COUNT(*) AS n FROM learned_memories "
                "WHERE status = 'active' AND tenant_id = ? "
                "GROUP BY branch ORDER BY n DESC",
                (tenant_id,),
            )
        }
        feedback = conn.execute(
            "SELECT COUNT(*) FROM answer_feedback WHERE tenant_id = ?",
            (tenant_id,),
        ).fetchone()[0]
        used = conn.execute(
            "SELECT COALESCE(SUM(use_count), 0) FROM learned_memories "
            "WHERE tenant_id = ?",
            (tenant_id,),
        ).fetchone()[0]
    return {
        "total_memories": total,
        "by_kind": by_kind,
        "by_branch": by_branch,
        "feedback_entries": feedback,
        "total_recalls": used,
    }
