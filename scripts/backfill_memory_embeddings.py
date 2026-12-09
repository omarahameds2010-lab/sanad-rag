"""Backfill learned-memory embeddings for optional semantic recall.

Semantic recall only uses vectors that were explicitly stored for the exact
embedding model in use (``memory_embeddings`` keyed by ``memory_id, model``).
This script walks the active memories, embeds ``question + content`` with the
configured model (``EMBEDDING_MODEL`` via ``scripts/_models.py``) and stores
the vectors. It is idempotent and resumable: memories that already have a
current vector for the same model are skipped, so re-running after an
interruption (or after teaching new memories) only does the missing work.

Re-run it whenever the embedding model changes: vectors are per model name
and old ones are simply ignored, not reused.

Examples:
  .venv/Scripts/python scripts/backfill_memory_embeddings.py --dry-run
  .venv/Scripts/python scripts/backfill_memory_embeddings.py
  .venv/Scripts/python scripts/backfill_memory_embeddings.py --batch-size 64 --limit 500
  .venv/Scripts/python scripts/backfill_memory_embeddings.py --db data/sanad.db
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.learning.memory import get_connection, upsert_memory_embedding  # noqa: E402

DEFAULT_BATCH_SIZE = 200

# A memory is pending when it is active and has no embedding for this model,
# or the stored one is stale (different dimensions, or written before the
# memory was edited). ``updated_at`` uses the same UTC ISO format on both
# tables, so string comparison is chronological.
_PENDING_WHERE = """
    m.status = 'active'
    AND (
        e.memory_id IS NULL
        OR e.dims != ?
        OR e.updated_at < m.updated_at
    )
"""

PENDING_SQL = f"""
SELECT m.memory_id, m.tenant_id, m.question, m.content
FROM learned_memories m
LEFT JOIN memory_embeddings e
    ON e.memory_id = m.memory_id AND e.model = ?
WHERE {_PENDING_WHERE}
ORDER BY m.memory_id
LIMIT ?
"""

PENDING_COUNT_SQL = f"""
SELECT COUNT(*)
FROM learned_memories m
LEFT JOIN memory_embeddings e
    ON e.memory_id = m.memory_id AND e.model = ?
WHERE {_PENDING_WHERE}
"""


def embedding_text(question: str | None, content: str) -> str:
    """What gets embedded: the trigger question (when present) plus content."""
    question = (question or "").strip()
    return f"{question}\n{content}" if question else content


def backfill(
    db_path: Path | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    limit: int | None = None,
    dry_run: bool = False,
    embedding_model=None,
) -> dict:
    """Embed pending memories in batches. Returns a summary dict.

    ``embedding_model`` is injectable for tests; when omitted the configured
    model is loaded through ``_models.get_embedding_model``. ``dry_run`` only
    counts pending rows. ``limit`` caps how many memories this run handles,
    which together with the skip-if-current query makes the script resumable.
    """
    if embedding_model is None:
        from scripts._models import get_embedding_model

        embedding_model = get_embedding_model()

    model_name = embedding_model.name
    dims = int(embedding_model.dimensions)
    batch_size = max(1, int(batch_size))
    remaining = max(0, int(limit)) if limit is not None else None

    summary = {
        "model": model_name,
        "dims": dims,
        "pending": 0,
        "embedded": 0,
        "batches": 0,
        "dry_run": bool(dry_run),
    }

    with get_connection(db_path) as conn:
        pending = conn.execute(PENDING_COUNT_SQL, (model_name, dims)).fetchone()[0]
    if remaining is not None:
        pending = min(pending, remaining)
    summary["pending"] = pending
    if dry_run or pending == 0:
        return summary

    processed = 0
    while remaining is None or processed < remaining:
        size = batch_size if remaining is None else min(batch_size, remaining - processed)
        if size <= 0:
            break
        # Read a batch, close the connection, then write: keeping a read
        # cursor open while upserts open their own connection can lock the
        # database on the same file.
        with get_connection(db_path) as conn:
            rows = conn.execute(PENDING_SQL, (model_name, dims, size)).fetchall()
        if not rows:
            break

        texts = [embedding_text(row["question"], row["content"]) for row in rows]
        vectors = embedding_model.embed(texts)
        for row, vector in zip(rows, vectors):
            stored = upsert_memory_embedding(
                row["memory_id"],
                model_name,
                vector,
                db_path=db_path,
                tenant_id=row["tenant_id"],
            )
            if stored:
                summary["embedded"] += 1
        processed += len(rows)
        summary["batches"] += 1
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Backfill learned-memory embeddings for semantic recall"
    )
    parser.add_argument("--db", default=None, help="SQLite path (default: data/sanad.db)")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"memories per embedding batch (default: {DEFAULT_BATCH_SIZE})",
    )
    parser.add_argument("--limit", type=int, default=None, help="max memories this run")
    parser.add_argument(
        "--dry-run", action="store_true", help="count pending memories, write nothing"
    )
    args = parser.parse_args(argv)

    summary = backfill(
        db_path=Path(args.db) if args.db else None,
        batch_size=args.batch_size,
        limit=args.limit,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
