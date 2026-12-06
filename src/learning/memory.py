"""Durable learned-memory store (SQLite).

Same philosophy as ``src/evaluation/storage.py``: the schema is small and
stable, so raw SQL is more transparent than an ORM, and the connection is
self-initializing so scripts/tests never depend on the API having started
first.

Two tables:
- ``learned_memories``: what SANAD has been taught (facts, Q&A, corrections,
  rules, definitions), with provenance, branch, tags and usage counters.
- ``answer_feedback``: the raw feedback log. A correction is also promoted
  into ``learned_memories`` so the next answer can use it; the log keeps the
  original question/answer pair for audit even if the memory is later
  deleted.

Deduplication is by fingerprint (normalized question + content), so teaching
the same thing twice (e.g. re-running the teaching script) is idempotent.
"""

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from src.ingestion.normalize import normalize_for_retrieval

DEFAULT_DB_PATH = Path("data/sanad.db")

# A deliberately small, closed vocabulary: free-form kinds would make the
# stats meaningless ("fact", "Fact", "معلومة" ... all different).
MEMORY_KINDS = ("fact", "qa", "correction", "rule", "definition")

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
    last_used_at TEXT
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
    created_at TEXT NOT NULL
);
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
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_learning_db(db_path: Path | None = None) -> None:
    with get_connection(db_path):
        pass


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _fingerprint(question: str | None, content: str) -> str:
    payload = f"{normalize_for_retrieval(question or '')}\n{normalize_for_retrieval(content)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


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
) -> dict:
    """Teach SANAD one memory. Idempotent by normalized question+content.

    Returns the stored memory (with ``duplicate=True`` when it already
    existed). On a duplicate we only fill in missing metadata (branch/tags)
    instead of overwriting the original content.
    """
    content = _validate_teach_inputs(content, kind)
    question = (question or "").strip() or None
    branch = (branch or "").strip() or None
    tags = [t.strip() for t in (tags or []) if t and t.strip()]
    fingerprint = _fingerprint(question, content)
    now = _now()

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM learned_memories WHERE fingerprint = ?", (fingerprint,)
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
                fingerprint, status, use_count, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', 0, ?, ?)""",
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


def get_memory(memory_id: str, db_path: Path | None = None) -> dict | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM learned_memories WHERE memory_id = ?", (memory_id,)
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
) -> dict:
    """Paged listing with the same filters the API exposes."""
    clauses = ["status = ?"]
    params: list = [status]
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
    limit = max(1, min(int(limit), 5000))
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


def forget_memory(memory_id: str, db_path: Path | None = None) -> bool:
    """Hard-delete one memory. Returns False when it never existed."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM learned_memories WHERE memory_id = ?", (memory_id,)
        )
        return cursor.rowcount > 0


def mark_memories_used(memory_ids: list[str], db_path: Path | None = None) -> None:
    if not memory_ids:
        return
    now = _now()
    with get_connection(db_path) as conn:
        conn.executemany(
            "UPDATE learned_memories SET use_count = use_count + 1, last_used_at = ? "
            "WHERE memory_id = ?",
            [(now, memory_id) for memory_id in memory_ids],
        )


def record_feedback(
    question: str,
    rating: int,
    answer: str | None = None,
    correction: str | None = None,
    db_path: Path | None = None,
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

    memory_id = None
    if correction:
        memory = teach_memory(
            content=correction,
            question=question,
            kind="correction",
            source="feedback",
            db_path=db_path,
        )
        memory_id = memory["memory_id"]
    elif rating > 0 and answer and len(answer) >= 20:
        memory = teach_memory(
            content=answer,
            question=question,
            kind="qa",
            source="feedback",
            db_path=db_path,
        )
        memory_id = memory["memory_id"]

    feedback_id = f"fb_{uuid.uuid4().hex}"
    with get_connection(db_path) as conn:
        conn.execute(
            """INSERT INTO answer_feedback
               (feedback_id, question, answer, rating, correction, memory_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (feedback_id, question, answer, rating, correction, memory_id, _now()),
        )
    return {"feedback_id": feedback_id, "memory_id": memory_id, "learned": memory_id is not None}


def memory_stats(db_path: Path | None = None) -> dict:
    with get_connection(db_path) as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM learned_memories WHERE status = 'active'"
        ).fetchone()[0]
        by_kind = {
            row["kind"]: row["n"]
            for row in conn.execute(
                "SELECT kind, COUNT(*) AS n FROM learned_memories "
                "WHERE status = 'active' GROUP BY kind ORDER BY n DESC"
            )
        }
        by_branch = {
            (row["branch"] or "unassigned"): row["n"]
            for row in conn.execute(
                "SELECT branch, COUNT(*) AS n FROM learned_memories "
                "WHERE status = 'active' GROUP BY branch ORDER BY n DESC"
            )
        }
        feedback = conn.execute("SELECT COUNT(*) FROM answer_feedback").fetchone()[0]
        used = conn.execute(
            "SELECT COALESCE(SUM(use_count), 0) FROM learned_memories"
        ).fetchone()[0]
    return {
        "total_memories": total,
        "by_kind": by_kind,
        "by_branch": by_branch,
        "feedback_entries": feedback,
        "total_recalls": used,
    }
