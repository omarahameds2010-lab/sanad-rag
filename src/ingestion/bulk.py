"""Bulk, resumable, auditable ingestion runner.

Why this exists:
``scripts/ingest_corpus.py`` ingests the audited manifest one document at a
time and is perfect for benchmarks, but a large teaching corpus needs more:
a durable progress manifest, content-hash dedup, a reject log with reasons,
and a batch ID that makes an entire tranche rollback-able. All of that lives
in this module so the core pipeline stays small.

Design decisions (recorded here, no ADR needed because no public contract
changes):
- State is a JSON manifest on disk (``data/ingestion/`` by default), written
  atomically after every document. Kill the process mid-run and rerun: the
  same command resumes, completed documents are skipped by content hash +
  chunker + embedding model.
- Batch tagging rides on the existing payload metadata (``ingest_batch_id``),
  so no vector-store schema change is needed and rollback is a payload
  filter delete.
- Quality filters only *reject* and *log*. They never rewrite text, so the
  original display text survives unchanged.
- A rejected or failed document is recorded in the state file with its
  reason. Nothing is silently dropped.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

from src.ingestion.normalize import normalize_for_retrieval

DEFAULT_STATE_DIR = Path("data/ingestion")
DEFAULT_STATE_PATH = DEFAULT_STATE_DIR / "manifest.json"
DEFAULT_REJECT_LOG = DEFAULT_STATE_DIR / "rejects.jsonl"

# Conservative defaults: the audited corpus is Arabic-first, so a document
# that is mostly Latin script or full of Unicode replacement characters is
# almost certainly OCR garbage or the wrong file.
MIN_DOCUMENT_CHARS = 200
MIN_ARABIC_LETTER_RATIO = 0.70
MAX_REPLACEMENT_RATIO = 0.01
MIN_NORMALIZED_UNIQUE_RATIO = 0.50
MAX_TOP_LINE_RATIO = 0.10

# Near-duplicate detection: word 5-shingles + 64 MinHash permutations.
# Exact hashes miss OCR/formatting variants of the same book; Jaccard on
# shingles catches them without pairwise full-text comparison.
SHINGLE_SIZE = 5
MINHASH_PERMUTATIONS = 64
NEAR_DUPLICATE_THRESHOLD = 0.90


def _now() -> str:
    return datetime.now(UTC).isoformat()


def content_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_sha256(text: str) -> str:
    """Hash of the retrieval-normalized chunk, so diacritic-only variants
    count as the same content for dedup."""
    return hashlib.sha256(normalize_for_retrieval(text).encode("utf-8")).hexdigest()


def _shingles(text: str) -> set[str]:
    tokens = normalize_for_retrieval(text).split()
    if len(tokens) < SHINGLE_SIZE:
        return {" ".join(tokens)} if tokens else set()
    return {
        " ".join(tokens[i : i + SHINGLE_SIZE])
        for i in range(len(tokens) - SHINGLE_SIZE + 1)
    }


def minhash_signature(text: str, permutations: int = MINHASH_PERMUTATIONS) -> list[str]:
    """MinHash signature (hex) of the normalized word shingles.

    Stored in the state manifest; two documents are near-duplicates when
    their signatures agree on enough positions (an unbiased estimate of
    Jaccard similarity).
    """
    shingles = _shingles(text)
    if not shingles:
        return []
    encoded = [s.encode("utf-8") for s in shingles]
    signature: list[str] = []
    for seed in range(permutations):
        key = seed.to_bytes(2, "little")
        signature.append(
            min(
                hashlib.blake2b(item, digest_size=8, key=key).digest()
                for item in encoded
            ).hex()
        )
    return signature


def signature_similarity(a: list[str], b: list[str]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(1 for x, y in zip(a, b) if x == y) / len(a)


def find_near_duplicate(
    signature: list[str],
    state: dict,
    threshold: float = NEAR_DUPLICATE_THRESHOLD,
) -> str | None:
    """Return the source_id of the most similar ingested document, if any.

    Linear in the number of stored documents: fine for thousands, and the
    documented limit is that a future LSH banding can replace it without
    changing the manifest format.
    """
    if not signature:
        return None
    best_id, best_score = None, threshold
    for source_id, record in state["documents"].items():
        if record.get("status") != "ingested":
            continue
        stored = record.get("minhash")
        if not stored:
            continue
        score = signature_similarity(signature, stored)
        if score >= best_score:
            best_id, best_score = source_id, score
    return best_id


def inspect_quality(
    text: str,
    min_chars: int = MIN_DOCUMENT_CHARS,
    min_arabic_ratio: float = MIN_ARABIC_LETTER_RATIO,
    max_replacement_ratio: float = MAX_REPLACEMENT_RATIO,
) -> list[str]:
    """Return reject reasons (empty list = acceptable).

    These are the same failure classes ``scripts/audit_corpus.py`` audits for
    (filler, English padding, mojibake, line inflation), applied per document
    before it reaches the index. Reasons are always logged, never hidden.
    """
    reasons: list[str] = []
    stripped = text.strip()
    if not stripped:
        return ["empty"]
    if len(stripped) < min_chars:
        reasons.append("too-short")

    if len(stripped) and text.count("\ufffd") / len(stripped) > max_replacement_ratio:
        reasons.append("mojibake")

    letters = [ch for ch in text if ch.isalpha()]
    if letters:
        arabic = sum(1 for ch in letters if "\u0600" <= ch <= "\u06ff")
        if arabic / len(letters) < min_arabic_ratio:
            reasons.append("not-mostly-arabic")

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) >= 20:
        unique_ratio = len(set(lines)) / len(lines)
        if unique_ratio < MIN_NORMALIZED_UNIQUE_RATIO:
            reasons.append("template-repetition")
        top_ratio = Counter(lines).most_common(1)[0][1] / len(lines)
        if top_ratio > MAX_TOP_LINE_RATIO:
            reasons.append("single-line-inflation")
    return reasons


def load_state(path: Path = DEFAULT_STATE_PATH) -> dict:
    if not path.exists():
        return {"version": 1, "documents": {}}
    with open(path, encoding="utf-8") as f:
        state = json.load(f)
    state.setdefault("version", 1)
    state.setdefault("documents", {})
    return state


def save_state(state: dict, path: Path = DEFAULT_STATE_PATH) -> None:
    """Atomic write (temp + replace): a crash can never leave a half-written
    manifest that makes the next run skip or redo the wrong documents."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def append_reject(record: dict, path: Path = DEFAULT_REJECT_LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _document_key(source: dict) -> str:
    return source["source_id"]


class BulkSummary(TypedDict):
    """Typed counters: a bare dict literal would infer every value as object."""

    batch_id: str
    ingested: int
    skipped: int
    rejected: int
    failed: int
    chunks: int
    dry_run: bool


def _already_ingested(
    record: dict | None, digest: str, chunker_type: str, embedding_name: str
) -> bool:
    return bool(
        record
        and record.get("status") == "ingested"
        and record.get("sha256") == digest
        and record.get("chunker_type") == chunker_type
        and record.get("embedding_model") == embedding_name
    )


def run_bulk(
    sources: list[dict],
    embedding_model,
    batch_id: str,
    chunker_type: str = "arabic",
    state_path: Path = DEFAULT_STATE_PATH,
    reject_log_path: Path = DEFAULT_REJECT_LOG,
    ingest_fn: Callable | None = None,
    max_documents: int | None = None,
    dry_run: bool = False,
    quality_kwargs: dict | None = None,
    near_duplicate_threshold: float | None = NEAR_DUPLICATE_THRESHOLD,
) -> BulkSummary:
    """Ingest sources in order with checkpointing, dedup and a reject log.

    ``sources`` items: ``{source_id, path, title?, branch?, expected_sha256?,
    expected_chars?}``.

    Returns a summary ``{batch_id, ingested, skipped, rejected, failed,
    chunks, dry_run}``. With ``dry_run`` nothing is written and no state is
    changed.
    """
    if ingest_fn is None:
        from src.ingestion.pipeline import ingest_document as ingest_fn  # type: ignore[assignment]

    quality_kwargs = quality_kwargs or {}
    embedding_name = embedding_model.name if embedding_model is not None else "dry-run"
    state: dict = (
        load_state(state_path) if not dry_run else {"version": 1, "documents": {}}
    )
    seen_chunk_hashes: set[str] = set()
    summary: BulkSummary = {
        "batch_id": batch_id,
        "ingested": 0,
        "skipped": 0,
        "rejected": 0,
        "failed": 0,
        "chunks": 0,
        "dry_run": dry_run,
    }

    processed = 0
    for source in sources:
        if max_documents is not None and processed >= max_documents:
            break
        processed += 1
        source_id = _document_key(source)
        path = Path(source["path"])

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            _record_failure(state, source, f"unreadable: {exc}", batch_id, dry_run, state_path)
            summary["failed"] += 1
            continue

        digest = content_sha256(text)
        record = state["documents"].get(source_id)
        if _already_ingested(record, digest, chunker_type, embedding_name):
            summary["skipped"] += 1
            continue

        expected = source.get("expected_sha256")
        if expected and expected != digest:
            _record_failure(
                state,
                source,
                f"sha256 mismatch (manifest {expected[:12]}…, file {digest[:12]}…)",
                batch_id,
                dry_run,
                state_path,
            )
            summary["failed"] += 1
            continue

        expected_chars = source.get("expected_chars")
        if expected_chars is not None and len(text) != expected_chars:
            _record_failure(
                state,
                source,
                f"char count mismatch (manifest {expected_chars}, file {len(text)})",
                batch_id,
                dry_run,
                state_path,
            )
            summary["failed"] += 1
            continue

        reasons = inspect_quality(text, **quality_kwargs)
        if reasons:
            record = {
                "source_id": source_id,
                "path": str(path),
                "sha256": digest,
                "chars": len(text),
                "status": "rejected",
                "reasons": reasons,
                "ingest_batch_id": batch_id,
                "updated_at": _now(),
            }
            state["documents"][source_id] = record
            if not dry_run:
                append_reject(record, reject_log_path)
                save_state(state, state_path)
            summary["rejected"] += 1
            continue

        signature = minhash_signature(text) if near_duplicate_threshold else []
        if near_duplicate_threshold:
            duplicate_of = find_near_duplicate(signature, state, near_duplicate_threshold)
            if duplicate_of:
                record = {
                    "source_id": source_id,
                    "path": str(path),
                    "sha256": digest,
                    "chars": len(text),
                    "status": "rejected",
                    "reasons": [f"near-duplicate-of:{duplicate_of}"],
                    "ingest_batch_id": batch_id,
                    "updated_at": _now(),
                }
                state["documents"][source_id] = record
                if not dry_run:
                    append_reject(record, reject_log_path)
                    save_state(state, state_path)
                summary["rejected"] += 1
                continue

        if dry_run:
            summary["ingested"] += 1
            summary["chunks"] += source.get("expected_chunks", 0)
            continue

        metadata = {
            "dataset": source.get("dataset", "sanad-bulk"),
            "file": path.name,
            "source_path": str(path),
            "content_sha256": digest,
            "ingest_batch_id": batch_id,
        }
        if source.get("title"):
            metadata["title"] = source["title"]
        if source.get("branch"):
            metadata["branch"] = source["branch"]

        try:
            result = ingest_fn(
                source_id=source_id,
                raw_text=text,
                embedding_model=embedding_model,
                metadata=metadata,
                chunker_type=chunker_type,
                chunk_dedup_hashes=seen_chunk_hashes,
            )
        except Exception as exc:
            _record_failure(state, source, f"{type(exc).__name__}: {exc}", batch_id, False, state_path)
            summary["failed"] += 1
            continue

        n_chunks = int(result.get("n_chunks", 0))
        state["documents"][source_id] = {
            "source_id": source_id,
            "path": str(path),
            "sha256": digest,
            "chars": len(text),
            "status": "ingested",
            "n_chunks": n_chunks,
            "chunker_type": chunker_type,
            "embedding_model": embedding_model.name,
            "ingest_batch_id": batch_id,
            "minhash": signature,
            "updated_at": _now(),
        }
        save_state(state, state_path)  # checkpoint after every document
        summary["ingested"] += 1
        summary["chunks"] += n_chunks

    if not dry_run:
        save_state(state, state_path)
    return summary


def _record_failure(
    state: dict,
    source: dict,
    reason: str,
    batch_id: str,
    dry_run: bool,
    state_path: Path,
) -> None:
    state["documents"][_document_key(source)] = {
        "source_id": _document_key(source),
        "path": str(source.get("path")),
        "status": "failed",
        "reason": reason,
        "ingest_batch_id": batch_id,
        "updated_at": _now(),
    }
    if not dry_run:
        save_state(state, state_path)


def rollback_batch(batch_id: str, collections: list[str] | None = None) -> dict[str, int]:
    """Delete every point written by one batch (payload filter on
    ``ingest_batch_id``). Returns deleted counts per collection.

    Requires the running process to own the vector store (same rule as any
    Qdrant access in this project).
    """
    from qdrant_client.models import FieldCondition, Filter, MatchValue

    from src.retrieval.vector_store import COLLECTION_NAME, get_client

    client = get_client()
    if collections is None:
        collections = [
            collection.name
            for collection in client.get_collections().collections
            if collection.name == COLLECTION_NAME
            or collection.name.startswith(COLLECTION_NAME + "_")
        ]
    selector = Filter(
        must=[FieldCondition(key="ingest_batch_id", match=MatchValue(value=batch_id))]
    )
    deleted: dict[str, int] = {}
    for collection in collections:
        points, _ = client.scroll(
            collection_name=collection,
            scroll_filter=selector,
            limit=100_000,
            with_payload=False,
        )
        count = len(points)
        if count:
            client.delete(collection_name=collection, points_selector=selector)
        deleted[collection] = count
    return deleted


def mark_batch_rolled_back(batch_id: str, state_path: Path = DEFAULT_STATE_PATH) -> int:
    """Mark state entries of a rolled-back batch so a rerun re-ingests them."""
    state = load_state(state_path)
    changed = 0
    for record in state["documents"].values():
        if record.get("ingest_batch_id") == batch_id and record.get("status") == "ingested":
            record["status"] = "rolled_back"
            record["updated_at"] = _now()
            changed += 1
    if changed:
        save_state(state, state_path)
    return changed
