"""
BM25 keyword search — the other half of the hybrid retrieval design in
docs/architecture.md.

Why keyword search alongside semantic search: embeddings are good at
paraphrase/meaning but weak on exact terms (names, numbers, rare technical
words) — especially with a dev-only HashEmbedding that has no real
semantic understanding at all. BM25 catches exact/near-exact term matches
that semantic search alone would miss.

The index is rebuilt from Qdrant, but it is now cached per collection for a
short TTL and paginated across the whole collection. The previous
implementation scrolled only the first 10,000 points, which silently
excluded most of a dictionary-sized corpus from keyword retrieval. With the
39-source corpus (~71k chunks) that would have made hybrid retrieval
misleading: the semantic half saw all chunks while the keyword half saw an
arbitrary prefix. A persistent/on-disk index remains the Production-tier
upgrade; this cache is the correct intermediate step for the current corpus.
"""

from __future__ import annotations

import re
import threading
import time

import numpy as np
from rank_bm25 import BM25Okapi

from src.ingestion.normalize import normalize_for_retrieval
from src.retrieval.vector_store import COLLECTION_NAME, get_client

# Qdrant scroll returns at most 10k points per page; loop until exhausted.
_SCROLL_PAGE_SIZE = 10_000
_CACHE_TTL_SECONDS = 300.0

_cache: dict[str, tuple[int, float, BM25Okapi, list[dict]]] = {}
_cache_lock = threading.Lock()


def _tokenize(text: str) -> list[str]:
    # Heritage dictionaries are heavily diacritized; a user query is not.
    # Normalize both sides before tokenizing, and drop punctuation so
    # ``كتب؟`` and ``كَتَبَ`` meet at the same token. Arabic attached
    # prefixes (و، ف، ب) remain a coarse approximation — good enough for
    # BM25 keyword matching, not used anywhere semantic.
    normalized = normalize_for_retrieval(text)
    return re.findall(r"[^\W_]+", normalized, flags=re.UNICODE)


def clear_bm25_cache() -> None:
    """Drop the in-process index (useful after an in-process re-ingest/test)."""
    with _cache_lock:
        _cache.clear()


def _scroll_all_payloads(client, collection: str) -> list[dict]:
    payloads: list[dict] = []
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=collection,
            limit=_SCROLL_PAGE_SIZE,
            with_payload=True,
            offset=offset,
        )
        payloads.extend(point.payload for point in points)
        if offset is None:
            break
    return payloads


def build_bm25_index(collection: str = COLLECTION_NAME) -> tuple[BM25Okapi, list[dict]] | None:
    client = get_client()
    if not client.collection_exists(collection):
        return None

    try:
        point_count = client.get_collection(collection).points_count or 0
    except Exception:
        point_count = 0

    now = time.monotonic()
    with _cache_lock:
        cached = _cache.get(collection)
        if (
            cached is not None
            and cached[0] == point_count
            and now - cached[1] < _CACHE_TTL_SECONDS
        ):
            return cached[2], cached[3]

    points = _scroll_all_payloads(client, collection)
    if not points:
        return None

    tokenized_corpus = [_tokenize(payload.get("raw_text", "")) for payload in points]
    bm25 = BM25Okapi(tokenized_corpus)

    with _cache_lock:
        _cache[collection] = (point_count, time.monotonic(), bm25, points)
    return bm25, points


def bm25_search(
    question: str,
    top_k: int = 5,
    collection: str = COLLECTION_NAME,
    payload_filter=None,
) -> list[dict]:
    index = build_bm25_index(collection)
    if index is None:
        return []
    bm25, corpus_payloads = index

    scores = np.asarray(bm25.get_scores(_tokenize(question)), dtype=float)
    if scores.size == 0:
        return []

    # Rank globally, then apply the scope filter. This keeps one cached index
    # for all branches/sources instead of rebuilding a 70k-document index for
    # every Explorer filter. RRF only consumes ranks, so a filtered global
    # ranking remains a meaningful keyword ranking inside the requested scope.
    ranked_indices = np.argsort(scores)[::-1]
    results: list[dict] = []
    for idx in ranked_indices:
        score = float(scores[idx])
        if score <= 0:
            break
        payload = corpus_payloads[int(idx)]
        if payload_filter is not None and not payload_filter(payload):
            continue
        results.append({"chunk_id": payload["chunk_id"], "score": score, **payload})
        if len(results) >= top_k:
            break
    return results
