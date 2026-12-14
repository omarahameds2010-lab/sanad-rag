"""Measure chunking preservation under strict and relaxed criteria.

The frozen Benchmark v1 remap is strict: every stored evidence passage must
appear verbatim inside one chunk. That is the right requirement for keeping
the labels comparable, but it is not the same as asking whether an answer-
bearing sentence is still present somewhere in the collection.

This script reports both:

1. ``strict``: the full evidence string is a substring of one chunk (same
   criterion used by ``remap_golden_ids.py``).
2. ``answer_sentence``: the evidence sentence with the largest token overlap
   with the reference answer is a substring of one chunk.
3. ``evidence_80``: one chunk contains at least 80% of the evidence's
   normalized token occurrences (a multiset, not distinct types).
4. ``relaxed``: every evidence passage satisfies (2) or (3).

Whitespace is normalized before the relaxed substring checks because the
source documents use newlines between some sentences while the evidence
strings use spaces. The strict check is left unchanged so its count remains
comparable with the frozen analysis.

Reads  : data/golden_dataset/sanad_library_golden.json
Writes : paper/results/chunking_relaxed.json
         paper/results/chunking_relaxed.md
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from remap_golden_ids import chunk_golden_sources, load_golden  # noqa: E402

from src.chunking.arabic_chunker import split_sentences  # noqa: E402
from src.ingestion.normalize import normalize_for_retrieval  # noqa: E402

GOLDEN = ROOT / "data" / "golden_dataset" / "sanad_library_golden.json"
OUT_JSON = ROOT / "paper" / "results" / "chunking_relaxed.json"
OUT_MD = ROOT / "paper" / "results" / "chunking_relaxed.md"
ARMS = (
    ("arabic_800", "arabic", 800),
    ("baseline_800", "baseline", 800),
    ("arabic_1000", "arabic", 1000),
)


def normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", normalize_for_retrieval(text), flags=re.UNICODE))


def token_counts(text: str) -> Counter[str]:
    """Count token occurrences after the same normalization as ``tokens``."""
    return Counter(re.findall(r"[^\W_]+", normalize_for_retrieval(text), flags=re.UNICODE))


def answer_sentence(evidence: str, reference_answer: str) -> str:
    """Pick the evidence sentence that best matches the reference answer."""
    sentences = split_sentences(normalize_ws(evidence))
    if not sentences:
        return normalize_ws(evidence)
    reference_tokens = tokens(reference_answer)
    if not reference_tokens:
        return sentences[0]
    return max(
        sentences,
        key=lambda sentence: (
            len(tokens(sentence) & reference_tokens),
            len(sentence),
        ),
    )


def preservation_for_question(
    question: dict,
    chunks: dict[str, list[str]],
    source_id: str,
) -> dict:
    evidence_list = question.get("evidence") or []
    if not evidence_list:
        return {
            "strict": False,
            "answer_sentence": False,
            "evidence_80": False,
            "relaxed": False,
        }

    chunk_texts = [normalize_ws(chunk) for chunk in chunks[source_id]]
    strict = all(
        any(evidence in chunk for chunk in chunks[source_id])
        for evidence in evidence_list
    )
    sentence_hits = []
    coverage_hits = []
    for evidence in evidence_list:
        sentence = answer_sentence(evidence, question.get("reference_answer", ""))
        sentence_hits.append(any(sentence in chunk for chunk in chunk_texts))

        evidence_counts = token_counts(evidence)
        total_tokens = sum(evidence_counts.values())
        coverage_hits.append(
            bool(total_tokens)
            and any(
                sum((evidence_counts & token_counts(chunk)).values()) / total_tokens
                >= 0.80
                for chunk in chunk_texts
            )
        )

    return {
        "strict": strict,
        "answer_sentence": all(sentence_hits),
        "evidence_80": all(coverage_hits),
        "relaxed": all(
            sentence_hit or coverage_hit
            for sentence_hit, coverage_hit in zip(sentence_hits, coverage_hits)
        ),
    }


def summarize(questions: list[dict], chunks: dict[str, list[str]]) -> dict:
    failures = {
        "strict": [],
        "answer_sentence": [],
        "evidence_80": [],
        "relaxed": [],
    }
    for question in questions:
        source_id = question["relevant_chunk_ids"][0].partition("::")[0]
        result = preservation_for_question(question, chunks, source_id)
        for criterion, preserved in result.items():
            if not preserved:
                failures[criterion].append(question["id"])

    n = len(questions)
    return {
        "n": n,
        "strict_preserved": n - len(failures["strict"]),
        "strict_failures": len(failures["strict"]),
        "answer_sentence_preserved": n - len(failures["answer_sentence"]),
        "answer_sentence_failures": len(failures["answer_sentence"]),
        "evidence_80_preserved": n - len(failures["evidence_80"]),
        "evidence_80_failures": len(failures["evidence_80"]),
        "relaxed_preserved": n - len(failures["relaxed"]),
        "relaxed_failures": len(failures["relaxed"]),
        "failure_ids": failures,
    }


def main() -> int:
    golden = load_golden(GOLDEN)
    questions = golden["questions"]
    result = {
        "criteria": {
            "strict": "full evidence string appears verbatim in one chunk",
            "answer_sentence": (
                "the evidence sentence with the largest token overlap with the "
                "reference answer appears verbatim in one chunk after whitespace "
                "normalization"
            ),
            "evidence_80": (
                "one chunk contains at least 80% of the evidence's normalized "
                "token occurrences (multiset)"
            ),
            "relaxed": "every evidence passage passes answer_sentence or evidence_80",
        },
        "arms": {},
    }
    for arm_name, chunker, chunk_chars in ARMS:
        chunks = chunk_golden_sources(
            golden,
            chunker=chunker,
            max_chunk_chars=chunk_chars,
            overlap_sentences=1,
        )
        result["arms"][arm_name] = {
            "chunker": chunker,
            "chunk_chars": chunk_chars,
            "n_chunks": sum(len(items) for items in chunks.values()),
            **summarize(questions, chunks),
        }

    OUT_JSON.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# Chunking preservation: strict vs relaxed",
        "",
        "The strict criterion requires the full evidence string in one chunk.",
        "The relaxed criterion accepts an answer-bearing sentence or at least",
        "80% of the evidence's normalized token occurrences. See the JSON file for the exact definitions.",
        "",
        "| Arm | Chunks | Strict preserved | Answer sentence | 80% evidence | Relaxed |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm_name, item in result["arms"].items():
        lines.append(
            f"| {arm_name} | {item['n_chunks']} | "
            f"{item['strict_preserved']}/{item['n']} | "
            f"{item['answer_sentence_preserved']}/{item['n']} | "
            f"{item['evidence_80_preserved']}/{item['n']} | "
            f"{item['relaxed_preserved']}/{item['n']} |"
        )
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote {OUT_JSON}")
    print(f"wrote {OUT_MD}")
    for arm_name, item in result["arms"].items():
        print(
            arm_name,
            "strict",
            f"{item['strict_preserved']}/{item['n']}",
            "sentence",
            f"{item['answer_sentence_preserved']}/{item['n']}",
            "80%",
            f"{item['evidence_80_preserved']}/{item['n']}",
            "relaxed",
            f"{item['relaxed_preserved']}/{item['n']}",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
