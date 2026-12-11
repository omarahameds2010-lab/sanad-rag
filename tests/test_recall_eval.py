"""Fast tests for the memory-recall evaluation harness.

No bge-m3, no network: the sweep is fed deterministic fake vectors and the
metric math is checked against hand-computed values. The real eval set file
is validated for shape and size, not for model quality.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import evaluate_memory_recall as harness
import pytest


def test_recall_at_k():
    ranks = [1, 2, 3, None, 10]
    assert harness.recall_at_k(ranks, 1) == pytest.approx(1 / 5)
    assert harness.recall_at_k(ranks, 3) == pytest.approx(3 / 5)
    assert harness.recall_at_k(ranks, 5) == pytest.approx(3 / 5)
    assert harness.recall_at_k([], 3) == 0.0


def test_mean_reciprocal_rank():
    ranks = [1, 2, 3, None, 10]
    expected = (1 + 1 / 2 + 1 / 3 + 0 + 1 / 10) / 5
    assert harness.mean_reciprocal_rank(ranks) == pytest.approx(expected)
    assert harness.mean_reciprocal_rank([]) == 0.0


def test_fuse_matches_recall_blend():
    # max() floor: semantics can promote, never demote.
    assert harness.fuse_score(0.8, 0.2, 0.5) == pytest.approx(0.8)
    assert harness.fuse_score(0.2, 0.9, 0.5) == pytest.approx(0.55)
    assert harness.fuse_score(0.2, 0.9, 0.0) == pytest.approx(0.2)
    assert harness.fuse_score(0.2, 0.9, 1.0) == pytest.approx(0.9)
    # Semantic is clamped to 0..1 exactly like recall_memories.
    assert harness.fuse_score(0.2, 1.5, 1.0) == pytest.approx(1.0)
    assert harness.fuse_score(0.2, -0.5, 1.0) == pytest.approx(0.2)


def test_expected_rank_uses_recall_tie_breakers():
    scores = [0.5, 0.5, 0.5]
    rounded = [0.5, 0.5, 0.5]
    uses = [0, 2, 1]
    created = ["a", "b", "c"]
    # The expected memory has the highest use_count, so it ranks first.
    assert harness.expected_rank(scores, rounded, 1, 0.3, uses, created) == 1
    # Among equal scores/uses, the older created_at sorts first.
    assert harness.expected_rank(scores, rounded, 2, 0.3, [0, 0, 0], created) == 3
    # A higher score always wins over use_count.
    assert harness.expected_rank([0.9, 0.5, 0.5], [0.9, 0.5, 0.5], 1, 0.3, uses, created) == 2


def test_expected_rank_threshold_filters_misses():
    scores = [0.4, 0.2]
    rounded = [0.4, 0.2]
    assert harness.expected_rank(scores, rounded, 0, 0.5, [0, 0], ["a", "b"]) is None
    assert harness.expected_rank(scores, rounded, 0, 0.3, [0, 0], ["a", "b"]) == 1


def test_eval_set_file_is_valid():
    pairs = harness.load_eval_set(harness.DEFAULT_EVAL_PATH)
    assert 120 <= len(pairs) <= 150
    assert len({pair["expected_memory_id"] for pair in pairs}) == len(pairs)
    assert len({pair["branch"] for pair in pairs}) >= 10
    for pair in pairs:
        assert pair["query"].strip()
        assert pair["expected_memory_id"].startswith("mem_")
        assert pair["source_question"].strip()


def test_run_sweep_semantic_arm_finds_zero_overlap_memory():
    memories = [
        {
            "memory_id": "mem_a",
            "question": "ما عاصمة فرنسا؟",
            "content": "باريس هي عاصمة فرنسا.",
            "use_count": 0,
            "created_at": "2026-01-01",
        },
        {
            "memory_id": "mem_b",
            "question": "ما عاصمة مصر؟",
            "content": "القاهرة هي عاصمة مصر.",
            "use_count": 0,
            "created_at": "2026-01-02",
        },
    ]
    pairs = [
        {
            "query": "المدينة اللي فيها برج إيفل",
            "expected_memory_id": "mem_a",
            "source_question": "ما عاصمة فرنسا؟",
            "branch": "misc",
        }
    ]
    stored = {"mem_a": [1.0, 0.0], "mem_b": [0.0, 1.0]}
    rows = harness.run_sweep(
        memories,
        pairs,
        [[1.0, 0.0]],
        stored,
        weights=(0.0, 1.0),
        min_scores=(0.3, 0.55),
    )
    by_arm = {(row["semantic_weight"], row["min_score"]): row for row in rows}
    # Lexical-only cannot bridge the vocabulary gap.
    assert by_arm[(0.0, 0.3)]["recall@1"] == 0.0
    assert by_arm[(0.0, 0.3)]["mrr"] == 0.0
    # Pure semantic puts the expected memory first and clears the threshold.
    assert by_arm[(1.0, 0.55)]["recall@1"] == 1.0
    assert by_arm[(1.0, 0.55)]["mrr"] == 1.0
    assert by_arm[(1.0, 0.55)]["misses"] == 0


def _row(weight, min_score, r5, mrr, r1=0.0, misses=0):
    return {
        "semantic_weight": weight,
        "min_score": min_score,
        "recall@1": r1,
        "recall@3": r5,
        "recall@5": r5,
        "mrr": mrr,
        "misses": misses,
        "median_miss_rank": None,
    }


def test_pick_winner_respects_recall_at_5_floor():
    rows = [
        _row(0.0, 0.3, 0.5, 0.20),
        _row(0.0, 0.55, 0.4, 0.30),
        _row(0.7, 0.4, 0.5, 0.28),  # same R@5 as lexical best, best MRR
        _row(0.9, 0.4, 0.45, 0.40),  # higher MRR but regresses R@5
    ]
    winner = harness.pick_winner(rows)
    assert (winner["semantic_weight"], winner["min_score"]) == (0.7, 0.4)


def test_should_change_defaults_needs_a_real_margin():
    rows = [
        _row(0.0, 0.3, 0.5, 0.20),
        _row(0.7, 0.4, 0.5, 0.23),
    ]
    change, margin = harness.should_change_defaults(rows[1], rows)
    assert margin == pytest.approx(0.03)
    assert change is False
    rows[1]["mrr"] = 0.26
    change, margin = harness.should_change_defaults(rows[1], rows)
    assert margin == pytest.approx(0.06)
    assert change is True
    # Lexical-only can never be a reason to turn the semantic arm on.
    change, _ = harness.should_change_defaults(rows[0], rows)
    assert change is False


class _BatchModel:
    name = "bge-m3-fake"

    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(list(texts))
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text):
        raise AssertionError("symmetric models must be batched through embed")


def test_embed_queries_batches_symmetric_models():
    model = _BatchModel()
    queries = [f"سؤال {index}" for index in range(40)]
    vectors = harness.embed_queries(model, queries, batch_size=16)
    assert len(vectors) == 40
    assert [len(call) for call in model.calls] == [16, 16, 8]
