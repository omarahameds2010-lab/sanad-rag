"""Weighted RRF fusion.

``hybrid_retrieve`` fuses the semantic and BM25 rankings with Reciprocal
Rank Fusion. Weighting one side must change the ranking without changing
the candidate set, and the default weights must reproduce classic
equal-weight RRF exactly.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.retrieval import hybrid

RRF_K = hybrid.RRF_K


def _hit(chunk_id):
    return {"chunk_id": chunk_id, "score": 1.0}


def _patch_retrievers(monkeypatch, semantic, keyword):
    monkeypatch.setattr(hybrid, "get_client", lambda: object())
    monkeypatch.setattr(
        hybrid,
        "semantic_search",
        lambda client, vector, top_k=5, collection=None, query_filter=None: semantic[:top_k],
    )
    monkeypatch.setattr(
        hybrid,
        "bm25_search",
        lambda text, top_k=5, collection=None, payload_filter=None: keyword[:top_k],
    )


def test_default_weights_are_equal_rrf(monkeypatch):
    _patch_retrievers(monkeypatch, semantic=[_hit("a")], keyword=[_hit("c")])

    results = hybrid.hybrid_retrieve([0.1], "سؤال", top_k=5)

    # Equal weights: rank-0 contributions from both lists tie exactly.
    assert [r["chunk_id"] for r in results] == ["a", "c"]
    assert results[0]["fused_score"] == pytest.approx(results[1]["fused_score"])
    assert results[0]["fused_score"] == pytest.approx(1.0 / (RRF_K + 1))


def test_semantic_weight_favours_semantic_rank(monkeypatch):
    _patch_retrievers(monkeypatch, semantic=[_hit("a")], keyword=[_hit("c")])

    results = hybrid.hybrid_retrieve([0.1], "سؤال", top_k=5, semantic_weight=2.0)

    assert [r["chunk_id"] for r in results] == ["a", "c"]
    assert results[0]["fused_score"] == pytest.approx(2.0 / (RRF_K + 1))
    assert results[1]["fused_score"] == pytest.approx(1.0 / (RRF_K + 1))


def test_keyword_weight_favours_keyword_rank(monkeypatch):
    _patch_retrievers(monkeypatch, semantic=[_hit("a")], keyword=[_hit("c")])

    results = hybrid.hybrid_retrieve([0.1], "سؤال", top_k=5, keyword_weight=2.0)

    assert [r["chunk_id"] for r in results] == ["c", "a"]
    assert results[0]["fused_score"] == pytest.approx(2.0 / (RRF_K + 1))


def test_chunk_in_both_lists_sums_weighted_contributions(monkeypatch):
    _patch_retrievers(monkeypatch, semantic=[_hit("a")], keyword=[_hit("a")])

    results = hybrid.hybrid_retrieve([0.1], "سؤال", top_k=5)

    assert len(results) == 1
    assert results[0]["fused_score"] == pytest.approx(2.0 / (RRF_K + 1))


def test_negative_weight_is_rejected(monkeypatch):
    _patch_retrievers(monkeypatch, semantic=[], keyword=[])

    with pytest.raises(ValueError):
        hybrid.hybrid_retrieve([0.1], "سؤال", semantic_weight=-1.0)
    with pytest.raises(ValueError):
        hybrid.hybrid_retrieve([0.1], "سؤال", keyword_weight=-1.0)
