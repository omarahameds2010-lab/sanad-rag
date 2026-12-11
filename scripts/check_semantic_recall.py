"""Check semantic recall against lexical-only recall (10 paraphrases).

For each paraphrased question we know which memory should answer it, then
compare the rank of that memory in the lexical arm vs the fused arm after
the embedding backfill.

Usage:
    $env:EMBEDDING_MODEL='bge-m3'
    .venv/Scripts/python.exe scripts/check_semantic_recall.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.learning.recall import recall_memories  # noqa: E402

# (paraphrased question, substring that identifies the expected memory)
CASES = [
    ("فين مركز حكم مصر؟", "ما عاصمة مصر؟"),
    ("إيه أساسيات الإسلام الخمسة؟", "ما أركان الإسلام؟"),
    ("إزاي أحسب الجهد من التيار والمقاومة؟", "ما قانون أوم؟"),
    ("عندي رهبة قبل الامتحان أعمل إيه؟", "قلق الامتحان"),
    ("أنواع الكلام في العربي إيه؟", "أقسام الكلمة"),
    ("مين مؤلف معجم لسان العرب؟", "لسان العرب"),
    ("إزاي النبات بيصنع غذاءه؟", "التمثيل الضوئي"),
    ("ليه بيحصل زلزال؟", "الصفائح التكتونية"),
    ("إزاي نحسب مساحة دايرة؟", "مساحة الدائرة"),
    ("إيه الحديث اللي رواه كتير مستحيل يتفقوا على الكذب؟", "الحديث المتواتر"),
]


def rank_of(memories: list[dict], target: str) -> int | None:
    for index, memory in enumerate(memories, start=1):
        haystack = f"{memory.get('question') or ''} {memory.get('content') or ''}"
        if target in haystack:
            return index
    return None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from src.embeddings.base import SentenceTransformerEmbedding

    print("Loading bge-m3 (cached)…", flush=True)
    model = SentenceTransformerEmbedding(model_name="BAAI/bge-m3")
    print(f"Model: {model.name} ({model.dimensions}d)\n")

    header = f"{'paraphrase':<45} {'lexical':>8} {'fused':>8} {'tuned':>8}"
    print(header)
    print("-" * len(header))
    improvements = 0
    for question, target in CASES:
        lexical = rank_of(recall_memories(question, top_k=5), target)
        fused = rank_of(
            recall_memories(question, top_k=5, embedding_model=model), target
        )
        tuned = rank_of(
            recall_memories(
                question,
                top_k=5,
                embedding_model=model,
                semantic_weight=0.7,
                min_score=0.40,
            ),
            target,
        )
        if tuned is not None and (lexical is None or tuned < lexical):
            improvements += 1
        print(f"{question:<45} {lexical!s:>8} {fused!s:>8} {tuned!s:>8}")

    print(f"\nImproved or newly found (tuned arm): {improvements}/{len(CASES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
