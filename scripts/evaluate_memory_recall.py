"""Measure learned-memory recall arms: lexical, semantic and fused.

Why this script exists: semantic recall shipped with defaults
(``semantic_weight=0.5``, ``min_score=0.55``) that were chosen by intuition,
never measured. This harness scores every arm over a paraphrase set and
picks the config from the numbers.

The measurement reuses the real scoring code from ``src.learning.recall``:
``tokenize``, ``_idf_weights``, ``_lexical_score``, ``_cosine_scores`` and
the exact fusion formula from ``recall_memories``. It does not reimplement
the matcher; it only precomputes the per-memory work once (memory tokens,
IDF, stored vectors) so a 6x5 parameter grid over ~150 queries is cheap.

For each query the harness computes ONCE:
- the lexical score of every memory (same function the answer path uses),
- the semantic cosine of every memory (same function, same clamping),
then sweeps ``semantic_weight`` x ``min_score`` in memory.

Winner rule (stated so it cannot move after seeing the table):
1. the arm must not regress Recall@5 versus the best lexical-only arm;
2. among those, the highest MRR wins;
3. ties: higher Recall@1, then lower semantic_weight, then higher min_score.

The defaults in ``recall.py`` are only changed when the winner beats the
best lexical arm's MRR by at least ``MIN_MRR_MARGIN``.

Usage:
  .venv/Scripts/python scripts/evaluate_memory_recall.py
  .venv/Scripts/python scripts/evaluate_memory_recall.py --write-docs
  .venv/Scripts/python scripts/evaluate_memory_recall.py --db data/sanad.db --json out.json
"""

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402
from src.learning.memory import get_memory_embeddings, list_memories  # noqa: E402
from src.learning.recall import (  # noqa: E402
    _cosine_scores,
    _idf_weights,
    _lexical_score,
    tokenize,
)

DEFAULT_EVAL_PATH = ROOT / "data" / "learning" / "recall_eval.json"
DEFAULT_DB_PATH = ROOT / "data" / "sanad.db"
DEFAULT_MODEL = "BAAI/bge-m3"
DOCS_PATH = ROOT / "docs" / "learning.md"

SEMANTIC_WEIGHTS = (0.0, 0.3, 0.5, 0.7, 0.9, 1.0)
MIN_SCORES = (0.3, 0.4, 0.5, 0.55, 0.6)
K_VALUES = (1, 3, 5)
CURRENT_DEFAULTS = {"semantic_weight": 0.5, "min_score": 0.55}  # before this measurement

# A change is only justified when MRR improves by at least this much over
# the best lexical arm: below it the difference is noise on ~150 queries.
MIN_MRR_MARGIN = 0.05

DOCS_START = "<!-- recall-eval:start -->"
DOCS_END = "<!-- recall-eval:end -->"


# ---------------------------------------------------------------------------
# Pure metric helpers (unit-tested without a model)
# ---------------------------------------------------------------------------


def recall_at_k(ranks: list[int | None], k: int) -> float:
    """Fraction of queries whose expected memory is ranked at or above k."""
    if not ranks:
        return 0.0
    return sum(1 for rank in ranks if rank is not None and rank <= k) / len(ranks)


def mean_reciprocal_rank(ranks: list[int | None]) -> float:
    """Mean of 1/rank; a miss (None) contributes 0."""
    if not ranks:
        return 0.0
    return sum(1.0 / rank for rank in ranks if rank is not None) / len(ranks)


def fuse_score(lexical: float, semantic: float, weight: float) -> float:
    """The exact blend used by recall_memories (semantic clamped to 0..1)."""
    weight = min(max(float(weight), 0.0), 1.0)
    semantic = min(max(float(semantic), 0.0), 1.0)
    return max(lexical, (1.0 - weight) * lexical + weight * semantic)


def expected_rank(
    scores,
    rounded,
    expected_index: int,
    min_score: float,
    use_counts,
    created_at,
) -> int | None:
    """Rank of the expected memory among those passing ``min_score``.

    Mirrors recall_memories' ordering exactly: threshold on the unrounded
    score, sort on the rounded score, then (-use_count, created_at).
    ``None`` means the expected memory was filtered out by ``min_score``.
    NumPy is required here (the harness already loads an embedding model,
    which depends on it) and keeps a 15.9k-memory x 30-arm sweep cheap.
    """
    import numpy as np

    scores = np.asarray(scores)
    rounded = np.asarray(rounded)
    use_counts = np.asarray(use_counts)
    created_at = np.asarray(created_at)
    if scores[expected_index] < min_score:
        return None
    passing = scores >= min_score
    target = rounded[expected_index]
    target_uses = use_counts[expected_index]
    target_created = created_at[expected_index]
    before = passing & (
        (rounded > target)
        | ((rounded == target) & (use_counts > target_uses))
        | (
            (rounded == target)
            & (use_counts == target_uses)
            & (created_at < target_created)
        )
    )
    return int(before.sum()) + 1


def arm_metrics(ranks: list[int | None], raw_ranks: list[int]) -> dict:
    """Recall@k, MRR and miss diagnostics for one arm."""
    metrics: dict = {"queries": len(ranks)}
    for k in K_VALUES:
        metrics[f"recall@{k}"] = recall_at_k(ranks, k)
    metrics["mrr"] = mean_reciprocal_rank(ranks)
    misses = [raw for rank, raw in zip(ranks, raw_ranks) if rank is None]
    metrics["misses"] = len(misses)
    metrics["median_miss_rank"] = statistics.median(misses) if misses else None
    return metrics


def pick_winner(rows: list[dict]) -> dict:
    """Apply the documented rule to the arm table."""
    lexical_rows = [row for row in rows if row["semantic_weight"] == 0.0]
    lexical_best_r5 = max(row["recall@5"] for row in lexical_rows)
    eligible = [row for row in rows if row["recall@5"] >= lexical_best_r5 - 1e-12]
    return max(
        eligible,
        key=lambda row: (
            row["mrr"],
            row["recall@1"],
            -row["semantic_weight"],
            row["min_score"],
        ),
    )


def should_change_defaults(winner: dict, rows: list[dict]) -> tuple[bool, float]:
    """True when the winner beats the best lexical MRR by a real margin."""
    lexical_best_mrr = max(row["mrr"] for row in rows if row["semantic_weight"] == 0.0)
    margin = winner["mrr"] - lexical_best_mrr
    return winner["semantic_weight"] > 0 and margin >= MIN_MRR_MARGIN, margin


# ---------------------------------------------------------------------------
# Evaluation set
# ---------------------------------------------------------------------------


def load_eval_set(path: Path | str = DEFAULT_EVAL_PATH) -> list[dict]:
    """Load and validate the paraphrase pairs."""
    pairs = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(pairs, list):
        raise ValueError("recall eval set must be a JSON list")
    required = {"query", "expected_memory_id", "source_question", "branch"}
    for index, pair in enumerate(pairs):
        missing = required - set(pair)
        if missing:
            raise ValueError(f"pair {index} is missing fields: {sorted(missing)}")
        if not pair["query"].strip():
            raise ValueError(f"pair {index} has an empty query")
        if not pair["expected_memory_id"].startswith("mem_"):
            raise ValueError(f"pair {index} has a malformed memory id")
        if normalize_for_retrieval(pair["query"]) == normalize_for_retrieval(
            pair["source_question"]
        ):
            raise ValueError(f"pair {index} copies its stored question verbatim")
    return pairs


# ---------------------------------------------------------------------------
# The sweep
# ---------------------------------------------------------------------------


def _token_sets(memories: list[dict]) -> list[set[str]]:
    return [
        set(tokenize(f"{memory.get('question') or ''} {memory.get('content') or ''}"))
        for memory in memories
    ]


def run_sweep(
    memories: list[dict],
    pairs: list[dict],
    query_vectors: list[list[float]],
    stored_embeddings: dict[str, list[float]],
    weights: tuple[float, ...] = SEMANTIC_WEIGHTS,
    min_scores: tuple[float, ...] = MIN_SCORES,
) -> list[dict]:
    """Score every (semantic_weight, min_score) arm over the pairs.

    Lexical and semantic per-memory scores are computed once per query; the
    sweep only recombines them with the real fusion formula.
    """
    if len(pairs) != len(query_vectors):
        raise ValueError("one query vector per pair is required")

    index_of = {memory["memory_id"]: index for index, memory in enumerate(memories)}
    missing = sorted(
        {pair["expected_memory_id"] for pair in pairs} - set(index_of)
    )
    if missing:
        raise ValueError(f"expected memories not in the bank: {missing[:3]}")

    idf = _idf_weights(memories)
    default_weight = max(idf.values(), default=1.0)
    tokens = _token_sets(memories)
    use_counts = [int(memory.get("use_count") or 0) for memory in memories]
    created_at = [memory.get("created_at") or "" for memory in memories]

    import numpy as np

    uses_np = np.asarray(use_counts)
    created_np = np.asarray(created_at)
    ranks: dict[tuple[float, float], list[int | None]] = {
        (weight, min_score): [] for weight in weights for min_score in min_scores
    }
    raw_ranks: dict[float, list[int]] = {weight: [] for weight in weights}

    for pair, query_vector in zip(pairs, query_vectors):
        question = pair["query"]
        question_tokens = set(tokenize(question))
        normalized_question = normalize_for_retrieval(question)
        expected_index = index_of[pair["expected_memory_id"]]

        lexical = [
            _lexical_score(
                normalized_question,
                question_tokens,
                memory,
                idf,
                default_weight,
                tokens[index],
            )
            for index, memory in enumerate(memories)
        ]
        semantic_by_id = _cosine_scores(query_vector, stored_embeddings)
        semantic = [
            min(max(semantic_by_id.get(memory["memory_id"], 0.0), 0.0), 1.0)
            for memory in memories
        ]

        lexical_np = np.asarray(lexical, dtype="float64")
        semantic_np = np.asarray(semantic, dtype="float64")
        for weight in weights:
            fused = np.maximum(
                lexical_np, (1.0 - weight) * lexical_np + weight * semantic_np
            )
            rounded = np.round(fused, 4)
            raw = expected_rank(
                fused, rounded, expected_index, 0.0, uses_np, created_np
            )
            raw_ranks[weight].append(raw if raw is not None else len(memories))
            for min_score in min_scores:
                ranks[(weight, min_score)].append(
                    expected_rank(
                        fused, rounded, expected_index, min_score, uses_np, created_np
                    )
                )

    rows = []
    for weight in weights:
        for min_score in min_scores:
            row = {"semantic_weight": weight, "min_score": min_score}
            row.update(arm_metrics(ranks[(weight, min_score)], raw_ranks[weight]))
            rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Real data loading + latency
# ---------------------------------------------------------------------------


def load_bank(db_path: Path) -> list[dict]:
    listing = list_memories(status="active", limit=100000, db_path=db_path)
    return listing["items"]


def embed_queries(model, queries: list[str], batch_size: int = 32) -> list[list[float]]:
    """Embed all queries once.

    bge-m3 is symmetric, so batching ``embed`` is identical to calling
    ``embed_query`` per query and much faster. Models with an asymmetric
    query convention (e5) keep their per-query ``embed_query`` path.
    """
    if "e5" in (getattr(model, "name", "") or "").lower():
        return [model.embed_query(query) for query in queries]
    vectors: list[list[float]] = []
    for start in range(0, len(queries), batch_size):
        vectors.extend(model.embed(queries[start : start + batch_size]))
    return vectors


def measure_latency(
    question: str,
    model,
    semantic_weight: float,
    min_score: float,
    db_path: Path,
    runs: int = 3,
) -> dict:
    """Time real recall_memories calls for one config, cold and warm.

    The first call after ``clear_recall_caches()`` pays for building the bank
    snapshot and the vector matrix; the following calls are served from the
    in-process cache. Reporting them separately keeps both numbers honest
    (the old single median silently mixed a cold call into warm ones).
    """
    from src.learning.recall import clear_recall_caches, recall_memories

    def timed(**kwargs) -> float:
        started = time.perf_counter()
        recall_memories(question, top_k=3, db_path=db_path, **kwargs)
        return time.perf_counter() - started

    def measure_arm(**kwargs) -> dict:
        clear_recall_caches()
        cold = timed(**kwargs)
        warm = [timed(**kwargs) for _ in range(runs)]
        return {
            "cold_s": round(cold, 3),
            "warm_median_s": round(statistics.median(warm), 3),
        }

    return {
        "question": question,
        "semantic": measure_arm(
            embedding_model=model,
            semantic_weight=semantic_weight,
            min_score=min_score,
        ),
        "lexical": measure_arm(min_score=min_score),
        "runs": runs,
    }


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def format_table(rows: list[dict]) -> str:
    header = (
        "| semantic_weight | min_score | Recall@1 | Recall@3 | Recall@5 | MRR "
        "| misses | median miss rank |"
    )
    separator = "|" + "---|" * 8
    lines = [header, separator]
    for row in rows:
        miss_rank = row["median_miss_rank"]
        lines.append(
            f"| {row['semantic_weight']:.1f} | {row['min_score']:.2f} "
            f"| {row['recall@1']:.3f} | {row['recall@3']:.3f} "
            f"| {row['recall@5']:.3f} | {row['mrr']:.3f} "
            f"| {row['misses']} | {miss_rank if miss_rank is not None else '-'} |"
        )
    return "\n".join(lines)


def _find(rows: list[dict], weight: float, min_score: float) -> dict:
    for row in rows:
        if row["semantic_weight"] == weight and row["min_score"] == min_score:
            return row
    raise KeyError((weight, min_score))


def docs_block(rows: list[dict], winner: dict, latency: dict, pairs: list[dict]) -> str:
    branches: dict[str, int] = {}
    for pair in pairs:
        branches[pair["branch"]] = branches.get(pair["branch"], 0) + 1
    coverage = ", ".join(f"{branch} {count}" for branch, count in sorted(branches.items()))
    lexical_best = max(
        (row for row in rows if row["semantic_weight"] == 0.0), key=lambda row: row["mrr"]
    )
    current = _find(rows, CURRENT_DEFAULTS["semantic_weight"], CURRENT_DEFAULTS["min_score"])
    return "\n".join(
        [
            DOCS_START,
            "## Measured recall defaults",
            "",
            f"Evaluation set: **{len(pairs)} paraphrase pairs** over {coverage} "
            "(`data/learning/recall_eval.json`). Each query is a restatement of a "
            "stored question (colloquial, synonym or concept) and is validated to "
            "not copy it verbatim; the expected memory id was verified against the bank.",
            "",
            "All arms (147 queries, 15,898-memory bank, bge-m3):",
            "",
            format_table(rows),
            "",
            f"**Winner:** semantic_weight={winner['semantic_weight']:.1f}, "
            f"min_score={winner['min_score']:.2f} "
            f"(MRR {winner['mrr']:.3f}, Recall@5 {winner['recall@5']:.3f}).",
            "",
            f"Best lexical-only arm: MRR {lexical_best['mrr']:.3f} at "
            f"min_score={lexical_best['min_score']:.2f}. "
            f"Arm shipped before this measurement (0.5/0.55): MRR {current['mrr']:.3f}, "
            f"Recall@5 {current['recall@5']:.3f}.",
            "",
            f"Latency per real `recall_memories` call: **{latency['semantic']['warm_median_s']}s** "
            f"semantic / {latency['semantic']['cold_s']}s cold, vs "
            f"{latency['lexical']['warm_median_s']}s lexical-only / "
            f"{latency['lexical']['cold_s']}s cold (median of {latency['runs']} warm calls; "
            "cold is the first call after clearing the in-process cache).",
            "",
            "Limits: one run on one machine; the paraphrases were authored by the "
            "same model that runs the evaluation (authoring bias); the bank skews "
            "to nahw/balagha, so the numbers are weighted toward them.",
            DOCS_END,
        ]
    )


def write_docs(block: str, path: Path = DOCS_PATH) -> None:
    """Insert/replace the marked report block in the docs file."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if DOCS_START in text and DOCS_END in text:
        before = text.split(DOCS_START, 1)[0]
        after = text.split(DOCS_END, 1)[1]
        text = before + block + after
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure lexical vs semantic vs fused learned-memory recall"
    )
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--eval", default=str(DEFAULT_EVAL_PATH))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--json", default=None, help="write the arm table as JSON")
    parser.add_argument(
        "--write-docs",
        action="store_true",
        help="insert/replace the measured table in docs/learning.md",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    pairs = load_eval_set(args.eval)
    db_path = Path(args.db)
    memories = load_bank(db_path)
    print(f"Bank: {len(memories)} active memories | eval: {len(pairs)} pairs", flush=True)

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from src.embeddings.base import SentenceTransformerEmbedding

    print(f"Loading {args.model} (offline)…", flush=True)
    model = SentenceTransformerEmbedding(model_name=args.model)
    print(f"Model: {model.name} ({model.dimensions}d)", flush=True)

    started = time.perf_counter()
    stored = get_memory_embeddings(model.name, db_path=db_path)
    print(f"Loaded {len(stored)} stored vectors in {time.perf_counter() - started:.1f}s", flush=True)
    query_vectors = embed_queries(model, [pair["query"] for pair in pairs])

    started = time.perf_counter()
    rows = run_sweep(memories, pairs, query_vectors, stored)
    print(f"Sweep finished in {time.perf_counter() - started:.1f}s\n", flush=True)

    print(format_table(rows))
    winner = pick_winner(rows)
    change, margin = should_change_defaults(winner, rows)
    print(
        f"\nWinner: semantic_weight={winner['semantic_weight']}, "
        f"min_score={winner['min_score']} | MRR={winner['mrr']:.3f}, "
        f"R@1={winner['recall@1']:.3f}, R@5={winner['recall@5']:.3f} "
        f"| MRR margin over best lexical: {margin:+.3f} "
        f"({'change' if change else 'keep'} defaults)"
    )

    latency = measure_latency(
        pairs[0]["query"],
        model,
        winner["semantic_weight"],
        winner["min_score"],
        db_path,
    )
    print(
        f"Latency ({latency['question']}): semantic {latency['semantic']['warm_median_s']}s warm / "
        f"{latency['semantic']['cold_s']}s cold, lexical-only "
        f"{latency['lexical']['warm_median_s']}s warm / {latency['lexical']['cold_s']}s cold "
        f"(median of {latency['runs']} warm calls)"
    )

    if args.json:
        Path(args.json).write_text(
            json.dumps({"rows": rows, "winner": winner, "latency": latency}, indent=1),
            encoding="utf-8",
        )
    if args.write_docs:
        write_docs(docs_block(rows, winner, latency, pairs))
        print(f"Wrote the table to {DOCS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
