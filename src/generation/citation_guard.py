"""Deterministic Citation Guard for grounded generation.

The LLM is asked to cite chunk ids from the retrieved context, but nothing
enforces it: it can cite ids that were never retrieved, repeat a citation, or
name an id in the answer text that does not exist. This module checks that
output against the context the model actually saw. It is pure string/set
logic -- no model call of its own -- so the result is reproducible and cheap
to test.

Failure policy (also implemented by ``answer_question``):

1. Unknown cited ids are dropped; known ids keep their order and duplicates
   collapse to one. Ids are never replaced or invented -- a missing citation
   stays missing.
2. If *every* citation was unknown and the context is non-empty, the query
   pipeline retries generation ONCE with the fallback LLM (when one is
   configured and it did not already produce this answer).
3. If the retry is unavailable, fails, or is still ungrounded, the guarded
   answer is returned with ``ok=False``.

The answer text is never rewritten: only the citation list is repaired.
Unknown ids mentioned in the text are reported in ``notes`` (and make
``ok`` false) so callers can surface them, but the text is left untouched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Id-like tokens in free text: bracketed ids ("[doc::parent::0]"), namespaced
# ids ("learned::mem_1"), and raw UUIDs. Deliberately conservative -- a plain
# word is never treated as a chunk id.
_ID_TOKEN_RE = re.compile(
    r"\[(?P<bracket>[A-Za-z0-9][A-Za-z0-9_.:-]{1,119})\]"
    r"|(?P<namespaced>[A-Za-z0-9_.-]+(?:::[A-Za-z0-9_.-]+)+)"
    r"|(?P<uuid>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}"
    r"-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)


@dataclass
class GuardResult:
    """Outcome of checking one generation against its context."""

    ok: bool
    cited_ids: list[str] = field(default_factory=list)
    unknown_ids: list[str] = field(default_factory=list)
    repaired: bool = False
    notes: list[str] = field(default_factory=list)


def _mentioned_ids(answer: str) -> list[str]:
    """Id-like tokens mentioned in the answer text, deduped, in order."""
    mentions: list[str] = []
    for match in _ID_TOKEN_RE.finditer(answer or ""):
        token = match.group("bracket") or match.group("namespaced") or match.group("uuid")
        if not token:
            continue
        if match.group("bracket") and token.isdigit():
            # "[12]" is a footnote marker, not a chunk id.
            continue
        if token not in mentions:
            mentions.append(token)
    return mentions


def guard_citations(
    answer: str,
    cited_ids: list[str],
    context_chunks: list[dict],
) -> GuardResult:
    """Validate ``cited_ids`` against the chunk ids in ``context_chunks``.

    Returns a :class:`GuardResult` whose ``cited_ids`` is the repaired list
    (known ids only, deduped, original order). ``unknown_ids`` holds the
    cited ids that were dropped. Ids mentioned in the answer text but absent
    from the context are only flagged in ``notes`` -- the answer is never
    rewritten.
    """
    known: set[str] = {
        str(chunk["chunk_id"]) for chunk in context_chunks if chunk.get("chunk_id")
    }

    original = list(cited_ids or [])
    seen: set[str] = set()
    deduped: list[str] = []
    duplicates = 0
    for chunk_id in original:
        if chunk_id in seen:
            duplicates += 1
            continue
        seen.add(chunk_id)
        deduped.append(chunk_id)

    unknown_ids = [chunk_id for chunk_id in deduped if chunk_id not in known]
    kept_ids = [chunk_id for chunk_id in deduped if chunk_id in known]

    notes: list[str] = []
    if duplicates:
        notes.append(f"removed {duplicates} duplicate citation(s)")
    for chunk_id in unknown_ids:
        notes.append(f"dropped unknown cited id '{chunk_id}' (not in retrieved context)")

    unknown_mentions = [mid for mid in _mentioned_ids(answer) if mid not in known]
    for chunk_id in unknown_mentions:
        notes.append(f"answer mentions unknown chunk id '{chunk_id}'")

    return GuardResult(
        ok=not unknown_ids and not unknown_mentions,
        cited_ids=kept_ids,
        unknown_ids=unknown_ids,
        repaired=kept_ids != original,
        notes=notes,
    )
