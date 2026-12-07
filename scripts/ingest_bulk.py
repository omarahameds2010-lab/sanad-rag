"""Bulk-ingest a large Arabic corpus safely, resumably and traceably.

This is the scale-up entry point built on ``src/ingestion/bulk.py``:

- sources come from the audited corpus manifest (default) or explicit file
  paths (``--source``), never from a blind directory walk;
- every document is content-hashed, quality-checked (rejects are logged with
  reasons), deduplicated and tagged with an ``ingest_batch_id``;
- progress is checkpointed after every document: stop it, rerun the same
  command, and it resumes without duplicates;
- ``--rollback BATCH_ID`` deletes exactly one batch by payload filter.

Examples:
    python scripts/ingest_bulk.py --dry-run
    python scripts/ingest_bulk.py --limit 2
    python scripts/ingest_bulk.py --source path/to/book.txt --branch adab
    python scripts/ingest_bulk.py --rollback batch_20261207_150000
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from _models import get_embedding_model  # noqa: E402

from src.corpus.manifest import (  # noqa: E402
    DEFAULT_MANIFEST,
    load_manifest,
    manifest_sources,
)
from src.ingestion.bulk import (  # noqa: E402
    DEFAULT_REJECT_LOG,
    DEFAULT_STATE_PATH,
    mark_batch_rolled_back,
    rollback_batch,
    run_bulk,
)


def build_sources(args) -> list[dict]:
    if args.source:
        sources = []
        for raw in args.source:
            path = Path(raw)
            sources.append(
                {
                    "source_id": f"{path.stem}_v1",
                    "path": str(path if path.is_absolute() else ROOT / path),
                    "title": args.title or path.stem,
                    "branch": args.branch,
                }
            )
        return sources

    manifest = load_manifest(args.manifest)
    return [
        {
            "source_id": source.source_id,
            "path": str(ROOT / source.file),
            "title": source.title,
            "branch": source.branch,
            "expected_sha256": source.sha256,
            "expected_chars": source.chars,
        }
        for source in manifest_sources(manifest)
    ]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--source", action="append", default=None,
                        help="explicit file path (repeatable); overrides the manifest")
    parser.add_argument("--title", default=None, help="title for --source documents")
    parser.add_argument("--branch", default=None, help="branch for --source documents")
    parser.add_argument("--chunker", default="arabic",
                        choices=["arabic", "baseline", "hierarchical", "structured"])
    parser.add_argument("--batch-id", default=None,
                        help="batch tag (default: batch_<timestamp>)")
    parser.add_argument("--state", default=str(DEFAULT_STATE_PATH))
    parser.add_argument("--reject-log", default=str(DEFAULT_REJECT_LOG))
    parser.add_argument("--limit", type=int, default=None,
                        help="stop after N documents (for a pilot tranche)")
    parser.add_argument("--dry-run", action="store_true",
                        help="quality-check and plan only; write nothing")
    parser.add_argument("--rollback", default=None, metavar="BATCH_ID",
                        help="delete every point written by this batch, then exit")
    parser.add_argument("--qdrant-path", default=None,
                        help="use this local Qdrant directory instead of data/qdrant_local "
                             "(isolated pilot; never the running server's store)")
    args = parser.parse_args()

    if args.qdrant_path:
        # Isolated pilot/test store: avoids the embedded-Qdrant file lock held
        # by a running dev server and guarantees the real index is untouched.
        os.environ["QDRANT_URL"] = "local"
        from src.retrieval import vector_store

        vector_store.DEFAULT_LOCAL_PATH = args.qdrant_path

    state_path = Path(args.state)
    reject_log = Path(args.reject_log)

    if args.rollback:
        deleted = rollback_batch(args.rollback)
        changed = mark_batch_rolled_back(args.rollback, state_path)
        total = sum(deleted.values())
        print(f"Rolled back {args.rollback}: {total} points deleted, "
              f"{changed} manifest entries marked rolled_back")
        for collection, count in deleted.items():
            if count:
                print(f"  {collection}: {count}")
        return 0

    sources = build_sources(args)
    if not sources:
        print("No sources selected.", file=sys.stderr)
        return 2

    batch_id = args.batch_id or f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    embedding_model = None if args.dry_run else get_embedding_model()
    if embedding_model is not None:
        print(f"Embedding model: {embedding_model.name} ({embedding_model.dimensions}d)")
    print(f"Batch: {batch_id} | sources: {len(sources)} | chunker: {args.chunker}")

    summary = run_bulk(
        sources=sources,
        embedding_model=embedding_model,
        batch_id=batch_id,
        chunker_type=args.chunker,
        state_path=state_path,
        reject_log_path=reject_log,
        max_documents=args.limit,
        dry_run=args.dry_run,
    )
    print(
        f"\n{'DRY RUN' if summary['dry_run'] else 'DONE'}: "
        f"ingested={summary['ingested']} skipped={summary['skipped']} "
        f"rejected={summary['rejected']} failed={summary['failed']} "
        f"chunks={summary['chunks']}"
    )
    print(f"State: {state_path} | Rejects: {reject_log}")
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
