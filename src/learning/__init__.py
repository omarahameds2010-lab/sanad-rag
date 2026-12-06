"""Learning layer for SANAD.

What "learning" means here, honestly: SANAD does not fine-tune embedding or
LLM weights. It learns the way a retrieval system can learn cheaply and
auditably — every taught fact, correction, or piece of feedback is stored in
SQLite with provenance, recalled by the Arabic-aware matcher at query time,
and fed to the generation context ahead of ordinary retrieved chunks.

Why a memory layer instead of fine-tuning:
- zero GPU budget (the project constraint), instant updates, and a full
  audit trail of *why* the system said something;
- a wrong memory can be deleted in one call instead of retraining;
- it composes with the existing evaluation harness: retrieval evaluation is
  untouched (the harness calls ``retrieve_passages``, which never injects
  learned memories), while the answer path can use them.

Modules:
- ``memory``: SQLite store (teach / list / forget / feedback / stats).
- ``recall``: Arabic-aware lexical matching of a question to memories.
"""

from src.learning.memory import (
    MEMORY_KINDS,
    forget_memory,
    get_memory,
    list_memories,
    memory_stats,
    record_feedback,
    teach_many,
    teach_memory,
)
from src.learning.recall import recall_memories, score_memory

__all__ = [
    "MEMORY_KINDS",
    "forget_memory",
    "get_memory",
    "list_memories",
    "memory_stats",
    "recall_memories",
    "record_feedback",
    "score_memory",
    "teach_many",
    "teach_memory",
]
