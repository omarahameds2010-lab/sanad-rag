"""Arabic-aware recall: match a question to learned memories.

Why lexical matching as the always-available arm:
- memories are short and corrected by humans, so exact word overlap is
  already a strong signal;
- it is deterministic and testable, needs no model load, and works on the
  same machine where the embedding model may not be available;
- the embedding index stays reserved for the document corpus, so learning
  cannot silently corrupt retrieval evaluation.

An optional semantic arm can be enabled by passing an ``EmbeddingModel``;
it only uses embeddings that were explicitly backfilled for that model and
silently falls back to lexical matching on any failure. The lexical arm is
never removed.

Matching steps (all documented because they are the actual algorithm):
1. normalize with the same function used for document retrieval
   (diacritics stripped, alef/ya/ta-marbuta unified);
2. tokenize, drop Arabic stopwords, map common Egyptian colloquial words
   to their MSA equivalents;
3. apply a conservative light stemmer (definite article + common
   pronoun/plural suffixes + consonant skeleton);
4. score = how much of the question is covered by the memory, weighted by
   IDF; exact question matches short-circuit to 1.0.

Known limit: this is not root-based morphology. Unrelated words sharing a
consonant skeleton can over-match; ``min_score`` and the branch filter are
the guards.
"""

import math
import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from src.ingestion.normalize import normalize_for_retrieval
from src.learning import memory as memory_store
from src.learning.memory import (
    DEFAULT_TENANT_ID,
    get_memory_embeddings,
    list_memories,
    mark_memories_used,
    memory_bank_version,
    memory_embeddings_version,
)

if TYPE_CHECKING:
    from src.embeddings.base import EmbeddingModel

# Common Arabic function words. Removing them stops "ما هو ..." from
# matching every memory that happens to contain "ما" or "هو".
ARABIC_STOPWORDS = frozenset(
    {
        "من", "في", "على", "الى", "عن", "ان", "ما", "لا", "هل", "قد", "كان",
        "هي", "هو", "هذا", "هذه", "ذلك", "التي", "الذي", "مع", "او", "و",
        "ثم", "بل", "لكن", "كل", "بعض", "بين", "عند", "بعد", "قبل", "حتى",
        "اذا", "لم", "لن", "كي", "لكي", "يا", "اي", "اين", "كيف", "متى",
        "لماذا", "ماذا", "هناك", "هنا", "ايضا", "فقط", "غير", "مثل", "كما",
        "عنه", "عنها", "فيه", "فيها", "منه", "منها", "له", "لها", "به",
        "بها", "مما", "لما",
        # Question fillers students actually type: they carry intent, not
        # content, and matching them against memories only adds noise.
        "عايز", "عاوز", "عايزه", "عاوزه", "اعرف", "يعني", "احسب", "اشرح",
        "وضح", "فسر", "ممكن", "لو", "سمحت", "فضلك", "بقى", "كمان", "تاني",
        "لان", "مثل", "طب", "بس", "الان",
        # Pronouns / possessives: grammatical glue, never the topic.
        "انا", "انت", "انتو", "احنا", "هما", "هم", "هن",
        "بتاع", "بتاعه", "بتاعنا", "بتاعي", "بتاعتك", "بتاعك",
    }
)

# Egyptian colloquial -> MSA, already in normalized form (normalize_for_retrieval
# unifies hamza/alef and ta-marbuta before this map is consulted). Values that
# are stopwords are dropped by tokenize(), so mapping a filler to "ما" or
# "مثل" removes it from matching.
COLLOQUIAL_TO_MSA = {
    "ايه": "ما",
    "ليه": "لماذا",
    "فين": "اين",
    "امتى": "متى",
    "ازاي": "كيف",
    "ازي": "كيف",
    "عشان": "لان",
    "علشان": "لان",
    "دلوقتي": "الان",
    "كده": "هكذا",
    "كدا": "هكذا",
    "دي": "هذه",
    "ده": "هذا",
    "دول": "هؤلاء",
    "مش": "ليس",
    "لسه": "ما زال",
    "زي": "مثل",
    "اللي": "الذي",
    "مين": "من",
    "كام": "كم",
    "انهي": "اي",
    "مفيش": "لا",
    "امبارح": "امس",
    "النهارده": "اليوم",
    "بكره": "غدا",
    "بكرة": "غدا",
    "بليل": "ليلا",
    "الصبح": "صباحا",
    "بعدين": "لاحقا",
    "حاجه": "شي",
    "حاجات": "اشياء",
    "الحاجات": "الاشياء",
    "راجل": "رجل",
    "ست": "امراه",
    "عيل": "ولد",
    "شغل": "عمل",
    "فلوس": "مال",
    "خد": "اخذ",
    "جاب": "احضر",
    "راح": "ذهب",
    "ساب": "ترك",
    "لاقي": "وجد",
    "لاقى": "وجد",
    "شاف": "راي",
    "شوف": "انظر",
    "هزر": "مزح",
    "هزار": "مزاح",
    "اتعلم": "تعلم",
    "ذاكر": "درس",
    "مذاكره": "دراسه",
    "حافظ": "حفظ",
    "كويس": "جيد",
    "حلو": "جميل",
    "وحش": "سييء",
    "غلط": "خطا",
    "صح": "صحيح",
    "شاطر": "ماهر",
    "كتير": "كثير",
    "شويه": "قليل",
    "اوي": "جدا",
    "خالص": "تماما",
    "برضه": "ايضا",
    "محتاج": "احتاج",
    "ينفع": "يمكن",
    "خلاص": "انتهى",
    "اقدر": "استطيع",
    "احب": "اريد",
    "عرف": "علم",
    "افتكر": "تذكر",
    "اتكلم": "تكلم",
    "يبقي": "يكون",
    "يبقى": "يكون",
    "بقا": "يكون",
    "مدرس": "معلم",
    "مساله": "مساله",
}

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

# Seat-of-hamza spelling varies across the corpus and user input
# (دائرة/دايرة, مسؤول/مسوول). Unify locally in the learning matcher only,
# without touching the shared retrieval normalization.
_HAMZA_VARIANTS = str.maketrans({"ئ": "ي", "ؤ": "و", "ء": ""})

_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")
_SUFFIXES = ("هما", "هم", "هن", "كما", "كم", "كن", "نا", "ها", "ون", "ين", "ات", "ان", "ه", "ي")


def _light_stem(token: str) -> str:
    """Strip one definite-article prefix and one common suffix.

    Conservative on purpose: only strip when at least three characters
    remain, otherwise "الله" would become "له" and "بيت" would vanish.
    """
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            token = token[len(prefix):]
            break
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            token = token[: -len(suffix)]
            break
    # Root-ish fallback: Arabic often varies its long vowels (أحكام / حكم,
    # أعرب / إعراب). Reducing to the consonant skeleton unifies those forms;
    # it also merges words sharing consonants (الفاعل / الفعل), which is the
    # documented limit of this matcher. IDF weighting and min_score keep the
    # collisions from dominating recall.
    if len(token) >= 4:
        reduced = token.replace("ا", "").replace("و", "").replace("ي", "")
        if len(reduced) >= 3:
            token = reduced
    return token


def tokenize(text: str) -> list[str]:
    """Normalize -> split -> colloquial map -> stopwords -> light stem."""
    normalized = normalize_for_retrieval(text or "")
    tokens: list[str] = []
    for raw in _TOKEN_RE.findall(normalized):
        token = raw.lower().translate(_HAMZA_VARIANTS)
        token = COLLOQUIAL_TO_MSA.get(token, token)
        if token in ARABIC_STOPWORDS:
            continue
        stemmed = _light_stem(token)
        if stemmed and stemmed not in ARABIC_STOPWORDS:
            tokens.append(stemmed)
    return tokens


def _memory_text(memory: dict) -> str:
    """The one text a memory is matched on: stored trigger + content."""
    return f"{memory.get('question') or ''} {memory.get('content') or ''}"


def _coverage(question_tokens: set[str], text: str) -> float:
    if not question_tokens:
        return 0.0
    text_tokens = set(tokenize(text))
    if not text_tokens:
        return 0.0
    return len(question_tokens & text_tokens) / len(question_tokens)


def score_memory(question: str, memory: dict) -> float:
    """0..1 relevance. 1.0 means the question equals the stored trigger."""
    normalized_question = normalize_for_retrieval(question or "")
    if not normalized_question:
        return 0.0

    memory_question = memory.get("question") or ""
    memory_content = memory.get("content") or ""

    normalized_memory_question = normalize_for_retrieval(memory_question)
    if normalized_memory_question and normalized_question == normalized_memory_question:
        return 1.0
    if (
        len(normalized_question) >= 5
        and normalized_question in normalize_for_retrieval(memory_content)
    ):
        return 0.98

    question_tokens = set(tokenize(question))
    if not question_tokens:
        return 0.0

    content_coverage = _coverage(question_tokens, memory_content)
    question_coverage = _coverage(question_tokens, memory_question) if memory_question else 0.0

    # A memory whose stored trigger question matches should outrank one that
    # merely shares words with the content.
    return max(content_coverage, question_coverage * 0.95)


def _idf_weights_from_tokens(token_sets) -> dict[str, float]:
    """IDF from already-tokenized memories (the cache stores these)."""
    n = len(token_sets)
    df: dict[str, int] = {}
    for tokens in token_sets:
        for token in tokens:
            df[token] = df.get(token, 0) + 1
    return {token: math.log((n + 1) / (count + 0.5)) + 0.5 for token, count in df.items()}


def _idf_weights(memories: list[dict]) -> dict[str, float]:
    """Inverse document frequency over the current memory bank.

    Why it matters: without it, a question like "ما هي عاصمة فرنسا؟" gets
    0.5 coverage from a memory about Cairo just because "عاصمة" matched.
    Rare tokens ("فرنسا", unmatched here) carry more weight than common ones
    ("عاصمة"), so half-matching the wrong entity no longer looks relevant.
    """
    return _idf_weights_from_tokens(
        [set(tokenize(_memory_text(memory))) for memory in memories]
    )


def _weighted_score(
    question_tokens: set[str],
    memory: dict,
    idf: dict[str, float],
    default_weight: float,
    memory_tokens: set[str] | frozenset[str] | None = None,
) -> float:
    if memory_tokens is None:
        memory_tokens = set(
            tokenize(f"{memory.get('question') or ''} {memory.get('content') or ''}")
        )
    if not question_tokens or not memory_tokens:
        return 0.0
    total_weight = sum(idf.get(token, default_weight) for token in question_tokens)
    matched_weight = sum(
        idf.get(token, default_weight) for token in question_tokens & memory_tokens
    )
    coverage = matched_weight / total_weight if total_weight else 0.0

    # A one-word question is too ambiguous to trust against content alone:
    # "الإعراب" appears inside many unrelated memories. Require it in the
    # stored trigger question, otherwise heavily discount it.
    if len(question_tokens) == 1:
        question_field_tokens = set(tokenize(memory.get("question") or ""))
        if not (question_tokens & question_field_tokens):
            return coverage * 0.45
    return coverage


def _lexical_score(
    normalized_question: str,
    question_tokens: set[str],
    memory: dict,
    idf: dict[str, float],
    default_weight: float,
    memory_tokens: set[str] | frozenset[str] | None = None,
    *,
    memory_question_norm: str | None = None,
    memory_content_norm: str | None = None,
) -> float:
    """One memory's lexical score, shared by recall and the eval harness.

    Keeping this in one place means an evaluation can precompute the memory
    token sets (the expensive part) and still measure exactly the score the
    answer path computes, not a reimplementation of it. The ``*_norm``
    keyword arguments let a warm cache pass the already-normalized fields;
    omitting them keeps the exact original behavior.
    """
    normalized_memory_question = (
        memory_question_norm
        if memory_question_norm is not None
        else normalize_for_retrieval(memory.get("question") or "")
    )
    normalized_content = (
        memory_content_norm
        if memory_content_norm is not None
        else normalize_for_retrieval(memory.get("content") or "")
    )
    if normalized_memory_question and normalized_question == normalized_memory_question:
        return 1.0
    if len(normalized_question) >= 5 and normalized_question in normalized_content:
        return 0.98
    return _weighted_score(question_tokens, memory, idf, default_weight, memory_tokens)


def memory_visible_to(memory: dict, user_id: str | None) -> bool:
    """Read rule inside one tenant.

    A caller with no user id sees the whole tenant (legacy/dev behavior).
    A caller with one sees their own private memories, tenant-scoped and
    shared memories, and rows written before user scoping existed
    (``user_id IS NULL``). Another user's private memory is never visible.
    """
    if not user_id:
        return True
    if memory.get("scope") in ("tenant", "shared"):
        return True
    owner = memory.get("user_id")
    return owner is None or owner == user_id


def style_rank(memories: list[dict], user_role: str | None) -> list[dict]:
    """Applicable style rules: role-specific first, global as the fallback.

    The role is stored as a tag (``role:student`` / ``role:teacher``) so no
    schema change is needed. A rule tagged for another role is not
    applicable at all; an untagged rule applies to everyone.
    """

    def roles_of(memory: dict) -> set[str]:
        return {
            tag.split(":", 1)[1]
            for tag in (memory.get("tags") or [])
            if tag.startswith("role:") and ":" in tag
        }

    applicable = [
        memory
        for memory in memories
        if not roles_of(memory) or (user_role is not None and user_role in roles_of(memory))
    ]

    def key(memory: dict) -> tuple:
        role_specific = bool(user_role and f"role:{user_role}" in (memory.get("tags") or []))
        return (0 if role_specific else 1, memory.get("created_at") or "")

    return sorted(applicable, key=key)


def _cosine_scores(
    query_vector: list[float],
    memory_vectors: dict[str, list[float]],
) -> dict[str, float]:
    """Cosine similarity of one query against each memory vector.

    Uses NumPy when it is installed (it is a Qdrant dependency in practice)
    and plain Python otherwise, so semantic recall never becomes a hard
    dependency. Vectors whose dimension differs from the query's are skipped:
    they were written by another model/size and a dot product across them
    would be meaningless rather than merely inaccurate.
    """
    query = [float(value) for value in query_vector]
    query_norm = math.sqrt(sum(value * value for value in query))
    if not query_norm:
        return {}

    scores: dict[str, float] = {}
    try:
        import numpy as np
    except Exception:  # NumPy is optional acceleration, not a requirement.
        np = None

    if np is not None:
        query_array = np.asarray(query, dtype="float32")
        for memory_id, vector in memory_vectors.items():
            array = np.asarray(vector, dtype="float32")
            if array.shape != query_array.shape:
                continue
            denominator = query_norm * float(np.linalg.norm(array))
            if denominator:
                scores[memory_id] = float(np.dot(query_array, array) / denominator)
        return scores

    for memory_id, vector in memory_vectors.items():
        if len(vector) != len(query):
            continue
        values = [float(value) for value in vector]
        norm = math.sqrt(sum(value * value for value in values))
        if not norm:
            continue
        scores[memory_id] = sum(a * b for a, b in zip(query, values)) / (query_norm * norm)
    return scores


# ---------------------------------------------------------------------------
# In-process caches for the answer path
# ---------------------------------------------------------------------------
# Rebuilding the lexical precomputation (tokenizing ~16k memories, IDF) and
# re-reading every stored vector on each call dominated recall latency. Both
# are pure functions of the bank, so they are cached as immutable snapshots
# keyed by (database, tenant, filters, model, bank version). The version is a
# SQLite aggregate (memory_bank_version / memory_embeddings_version), so a
# teach/forget/backfill from ANY process invalidates naturally; the caches are
# bounded LRUs under one lock. Tenant is always part of the key: a snapshot
# can never be served across tenants.


@dataclass(frozen=True)
class _BankSnapshot:
    """One tenant/branch/user view of the bank, ready to score against."""

    memories: tuple[dict, ...]
    tokens: tuple[frozenset[str], ...]
    idf: dict[str, float]
    default_weight: float
    normalized_questions: tuple[str, ...]
    normalized_contents: tuple[str, ...]


@dataclass(frozen=True)
class _VectorGroup:
    """Vectors of one dimension, row-normalized, in a fixed id order."""

    memory_ids: tuple[str, ...]
    matrix: Any  # numpy ndarray when available, else tuple of float tuples
    numpy: bool


@dataclass(frozen=True)
class _EmbeddingSnapshot:
    """All of one model's vectors for one tenant, grouped by dimension."""

    groups: dict[int, _VectorGroup]


_CACHE_LOCK = threading.Lock()
_BANK_CACHE_MAX = 4
_EMBEDDING_CACHE_MAX = 2
_bank_cache: OrderedDict[tuple, _BankSnapshot] = OrderedDict()
_embedding_cache: OrderedDict[tuple, _EmbeddingSnapshot] = OrderedDict()


def clear_recall_caches() -> None:
    """Drop the in-process recall caches (tests, teaching CLIs, ops)."""
    with _CACHE_LOCK:
        _bank_cache.clear()
        _embedding_cache.clear()


def _cache_lookup(cache: OrderedDict, key: tuple):
    with _CACHE_LOCK:
        value = cache.get(key)
        if value is not None:
            cache.move_to_end(key)
        return value


def _cache_store(cache: OrderedDict, key: tuple, value, max_entries: int) -> None:
    with _CACHE_LOCK:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > max_entries:
            cache.popitem(last=False)


def _db_key(db_path) -> str:
    """Stable per-file key; the default is resolved at call time.

    Tests and the teaching CLI replace ``memory.DEFAULT_DB_PATH``, so reading
    the module attribute here (not an import-time copy) keeps the cache keyed
    to the database actually being read.
    """
    resolved = db_path if db_path is not None else memory_store.DEFAULT_DB_PATH
    return os.path.normcase(os.path.abspath(str(resolved)))


def _load_bank_snapshot(
    branch: str | None,
    db_path,
    tenant_id: str,
    user_id: str | None,
    user_role: str | None,
) -> _BankSnapshot:
    listing = list_memories(
        branch=branch, status="active", limit=100000, db_path=db_path, tenant_id=tenant_id
    )
    memories = [m for m in listing["items"] if memory_visible_to(m, user_id)]
    if branch == "style":
        memories = style_rank(memories, user_role)
    tokens = tuple(frozenset(tokenize(_memory_text(memory))) for memory in memories)
    idf = _idf_weights_from_tokens(tokens)
    return _BankSnapshot(
        memories=tuple(memories),
        tokens=tokens,
        idf=idf,
        default_weight=max(idf.values(), default=1.0),
        normalized_questions=tuple(
            normalize_for_retrieval(memory.get("question") or "") for memory in memories
        ),
        normalized_contents=tuple(
            normalize_for_retrieval(memory.get("content") or "") for memory in memories
        ),
    )


def _bank_snapshot(
    branch: str | None,
    db_path,
    tenant_id: str,
    user_id: str | None,
    user_role: str | None,
) -> _BankSnapshot:
    try:
        version = memory_bank_version(db_path, tenant_id=tenant_id)
        key: tuple = (_db_key(db_path), tenant_id, branch, user_id, user_role, version)
    except Exception:
        # Versioning is an optimization; any failure just means no caching.
        return _load_bank_snapshot(branch, db_path, tenant_id, user_id, user_role)
    cached = _cache_lookup(_bank_cache, key)
    if cached is not None:
        return cached
    snapshot = _load_bank_snapshot(branch, db_path, tenant_id, user_id, user_role)
    _cache_store(_bank_cache, key, snapshot, _BANK_CACHE_MAX)
    return snapshot


def _build_vector_group(memory_ids: list[str], vectors: list[list[float]]) -> _VectorGroup | None:
    """Row-normalize one dimension group, dropping zero vectors.

    A zero vector has no direction: the uncached cosine code skips it, so the
    normalized matrix drops it too instead of producing NaNs.
    """
    try:
        import numpy as np
    except Exception:  # NumPy is optional acceleration, not a requirement.
        np = None
    if np is not None:
        matrix = np.asarray(vectors, dtype="float32")
        norms = np.linalg.norm(matrix, axis=1)
        keep = norms > 0
        if not keep.any():
            return None
        kept_ids = tuple(mid for mid, flag in zip(memory_ids, keep) if flag)
        return _VectorGroup(kept_ids, matrix[keep] / norms[keep, None], True)
    rows = []
    python_ids: list[str] = []
    for memory_id, vector in zip(memory_ids, vectors):
        norm = math.sqrt(sum(float(value) * float(value) for value in vector))
        if not norm:
            continue
        python_ids.append(memory_id)
        rows.append(tuple(float(value) / norm for value in vector))
    if not rows:
        return None
    return _VectorGroup(tuple(python_ids), tuple(rows), False)


def _load_embedding_snapshot(model: str, db_path, tenant_id: str) -> _EmbeddingSnapshot:
    stored = get_memory_embeddings(model, db_path=db_path, tenant_id=tenant_id)
    by_dims: dict[int, tuple[list[str], list[list[float]]]] = {}
    for memory_id, vector in stored.items():
        dims = len(vector)
        if not dims:
            continue
        ids, vectors = by_dims.setdefault(dims, ([], []))
        ids.append(memory_id)
        vectors.append(vector)
    groups: dict[int, _VectorGroup] = {}
    for dims, (ids, vectors) in by_dims.items():
        group = _build_vector_group(ids, vectors)
        if group is not None:
            groups[dims] = group
    return _EmbeddingSnapshot(groups)


def _embedding_snapshot(model: str, db_path, tenant_id: str) -> _EmbeddingSnapshot:
    try:
        version = memory_embeddings_version(model, db_path, tenant_id=tenant_id)
        key: tuple = (_db_key(db_path), tenant_id, model, version)
    except Exception:
        return _load_embedding_snapshot(model, db_path, tenant_id)
    cached = _cache_lookup(_embedding_cache, key)
    if cached is not None:
        return cached
    snapshot = _load_embedding_snapshot(model, db_path, tenant_id)
    _cache_store(_embedding_cache, key, snapshot, _EMBEDDING_CACHE_MAX)
    return snapshot


def _cosine_scores_from_snapshot(
    query_vector: list[float],
    snapshot: _EmbeddingSnapshot,
) -> dict[str, float]:
    """Cosine of one query against the cached, row-normalized matrix.

    Same semantics as ``_cosine_scores``: vectors of another dimension are
    ignored (grouped by dimension at build time) and zero vectors never score.
    """
    query = [float(value) for value in query_vector]
    query_norm = math.sqrt(sum(value * value for value in query))
    if not query_norm:
        return {}
    group = snapshot.groups.get(len(query))
    if group is None:
        return {}
    if group.numpy:
        import numpy as np

        unit_query = np.asarray(query, dtype="float32") / np.float32(query_norm)
        similarities = group.matrix @ unit_query
        return {
            memory_id: float(similarity)
            for memory_id, similarity in zip(group.memory_ids, similarities)
        }
    unit_query_py = [value / query_norm for value in query]
    return {
        memory_id: sum(a * b for a, b in zip(unit_query_py, row))
        for memory_id, row in zip(group.memory_ids, group.matrix)
    }


def _semantic_scores(
    question: str,
    embedding_model: "EmbeddingModel",
    db_path,
    tenant_id: str,
) -> dict[str, float]:
    """Semantic cosine scores, or {} on any failure (never raises)."""
    try:
        snapshot = _embedding_snapshot(embedding_model.name, db_path, tenant_id)
        if not snapshot.groups:
            # No vectors for this model: do not pay for embedding the query.
            return {}
        return _cosine_scores_from_snapshot(embedding_model.embed_query(question), snapshot)
    except Exception:  # Learning must never break answering.
        return {}


def recall_memories(
    question: str,
    top_k: int = 3,
    min_score: float = 0.4,
    branch: str | None = None,
    mark_used: bool = False,
    db_path=None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    user_id: str | None = None,
    user_role: str | None = None,
    embedding_model: "EmbeddingModel | None" = None,
    semantic_weight: float = 0.9,
) -> list[dict]:
    """Return the learned memories most relevant to ``question``.

    Always tenant-scoped (the hard isolation boundary); inside the tenant it
    applies ``memory_visible_to`` so a student never reads a classmate's
    private memory. An empty list is the normal answer when nothing was
    taught or nothing matches strongly enough; callers must treat learning
    as an optional layer, never as a reason to fail a query.

    ``embedding_model`` enables the optional semantic arm: the question is
    embedded once and blended with the lexical score for memories that have a
    stored vector for that exact model. Any failure (no stored embeddings,
    no NumPy, dimension mismatch, model exception) quietly keeps the lexical
    score. ``semantic_weight`` is the semantic share of the blend (0..1).
    The defaults (0.9 / 0.4) are the measured winner of the paraphrase
    evaluation in ``scripts/evaluate_memory_recall.py``; see
    docs/learning.md for the arm table.
    """
    if not (question or "").strip():
        return []

    snapshot = _bank_snapshot(branch, db_path, tenant_id, user_id, user_role)
    memories = snapshot.memories
    if not memories:
        return []

    semantic_scores: dict[str, float] = {}
    weight = min(max(float(semantic_weight), 0.0), 1.0)
    if embedding_model is not None and weight > 0:
        semantic_scores = _semantic_scores(question, embedding_model, db_path, tenant_id)

    idf = snapshot.idf
    # Unseen question tokens are maximally rare: never let them count as a
    # cheap match just because they are absent from the bank's vocabulary.
    default_weight = snapshot.default_weight
    question_tokens = set(tokenize(question))
    normalized_question = normalize_for_retrieval(question)
    scored = []
    for index, memory in enumerate(memories):
        score = _lexical_score(
            normalized_question,
            question_tokens,
            memory,
            idf,
            default_weight,
            snapshot.tokens[index],
            memory_question_norm=snapshot.normalized_questions[index],
            memory_content_norm=snapshot.normalized_contents[index],
        )
        if semantic_scores:
            semantic = min(max(semantic_scores.get(memory["memory_id"], 0.0), 0.0), 1.0)
            # Weighted blend, floored by the lexical score: turning semantics
            # on can promote a memory, never demote one that already matched.
            score = max(score, (1.0 - weight) * score + weight * semantic)
        if score >= min_score:
            scored.append({**memory, "score": round(score, 4)})

    scored.sort(key=lambda m: (-m["score"], -int(m.get("use_count") or 0), m.get("created_at") or ""))
    recalled = scored[: max(1, int(top_k))]
    if mark_used and recalled:
        try:
            mark_memories_used(
                [m["memory_id"] for m in recalled],
                db_path=db_path,
                tenant_id=tenant_id,
            )
        except Exception:
            # Usage counters are observability, not correctness: a locked DB
            # must never turn a successful recall into a failed query.
            pass
    return recalled
