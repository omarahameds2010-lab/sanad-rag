"""Arabic-aware recall: match a question to learned memories.

Why lexical matching instead of a second vector index:
- memories are short and corrected by humans, so exact word overlap is
  already a strong signal;
- it is deterministic and testable, needs no model load, and works on the
  same machine where the embedding model may not be available;
- the embedding index stays reserved for the document corpus, so learning
  cannot silently corrupt retrieval evaluation.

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
import re

from src.ingestion.normalize import normalize_for_retrieval
from src.learning.memory import DEFAULT_TENANT_ID, list_memories, mark_memories_used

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


def _idf_weights(memories: list[dict]) -> dict[str, float]:
    """Inverse document frequency over the current memory bank.

    Why it matters: without it, a question like "ما هي عاصمة فرنسا؟" gets
    0.5 coverage from a memory about Cairo just because "عاصمة" matched.
    Rare tokens ("فرنسا", unmatched here) carry more weight than common ones
    ("عاصمة"), so half-matching the wrong entity no longer looks relevant.
    """
    n = len(memories)
    df: dict[str, int] = {}
    for memory in memories:
        tokens = set(tokenize(f"{memory.get('question') or ''} {memory.get('content') or ''}"))
        for token in tokens:
            df[token] = df.get(token, 0) + 1
    return {token: math.log((n + 1) / (count + 0.5)) + 0.5 for token, count in df.items()}


def _weighted_score(
    question_tokens: set[str],
    memory: dict,
    idf: dict[str, float],
    default_weight: float,
) -> float:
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


def recall_memories(
    question: str,
    top_k: int = 3,
    min_score: float = 0.55,
    branch: str | None = None,
    mark_used: bool = False,
    db_path=None,
    *,
    tenant_id: str = DEFAULT_TENANT_ID,
    user_id: str | None = None,
    user_role: str | None = None,
) -> list[dict]:
    """Return the learned memories most relevant to ``question``.

    Always tenant-scoped (the hard isolation boundary); inside the tenant it
    applies ``memory_visible_to`` so a student never reads a classmate's
    private memory. An empty list is the normal answer when nothing was
    taught or nothing matches strongly enough; callers must treat learning
    as an optional layer, never as a reason to fail a query.
    """
    if not (question or "").strip():
        return []

    listing = list_memories(
        branch=branch, status="active", limit=5000, db_path=db_path, tenant_id=tenant_id
    )
    memories = [m for m in listing["items"] if memory_visible_to(m, user_id)]
    if branch == "style":
        memories = style_rank(memories, user_role)
    if not memories:
        return []

    idf = _idf_weights(memories)
    # Unseen question tokens are maximally rare: never let them count as a
    # cheap match just because they are absent from the bank's vocabulary.
    default_weight = max(idf.values(), default=1.0)
    question_tokens = set(tokenize(question))
    normalized_question = normalize_for_retrieval(question)
    scored = []
    for memory in memories:
        normalized_memory_question = normalize_for_retrieval(memory.get("question") or "")
        normalized_content = normalize_for_retrieval(memory.get("content") or "")
        if normalized_memory_question and normalized_question == normalized_memory_question:
            score = 1.0
        elif len(normalized_question) >= 5 and normalized_question in normalized_content:
            score = 0.98
        else:
            score = _weighted_score(question_tokens, memory, idf, default_weight)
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
