"""Learning API: teach SANAD, inspect its memory, and give feedback.

Design notes:
- Every write endpoint requires the same ``X-API-Key`` as the rest of the
  API; teaching is a privileged action that changes future answers.
- Teaching is idempotent (normalized question+content fingerprint), so
  retrying a request or re-loading a bank cannot duplicate memories.
- ``/feedback`` is the online-learning path: a correction becomes a
  ``correction`` memory, a positive rating can promote a good answer.
"""

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from pydantic import BaseModel, Field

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
from src.learning.recall import recall_memories
from src.security import sanitize_input, verify_api_key

router = APIRouter(tags=["Learning"])

MAX_CONTENT_CHARS = 20_000
MAX_TEACH_BATCH = 500


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class TeachRequest(BaseModel):
    content: str = Field(..., min_length=2, max_length=MAX_CONTENT_CHARS)
    question: str | None = Field(default=None, max_length=2_000)
    kind: str = Field(default="fact", max_length=40)
    source: str = Field(default="api", max_length=100)
    branch: str | None = Field(default=None, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=20)


class MemoryResponse(BaseModel):
    memory_id: str
    kind: str
    question: str | None = None
    content: str
    source: str | None = None
    branch: str | None = None
    tags: list[str] = []
    status: str = "active"
    use_count: int = 0
    created_at: str | None = None
    updated_at: str | None = None
    duplicate: bool = False


class BulkTeachItem(BaseModel):
    """Looser than TeachRequest on purpose: one bad row in a 500-entry bank
    must be counted, not reject the whole batch (teach_many validates)."""
    content: str = Field(default="", max_length=MAX_CONTENT_CHARS)
    question: str | None = Field(default=None, max_length=2_000)
    kind: str = Field(default="fact", max_length=40)
    source: str = Field(default="api", max_length=100)
    branch: str | None = Field(default=None, max_length=40)
    tags: list[str] | None = Field(default=None, max_length=20)


class BulkTeachRequest(BaseModel):
    memories: list[BulkTeachItem] = Field(..., min_length=1, max_length=MAX_TEACH_BATCH)


class BulkTeachResponse(BaseModel):
    taught: int
    duplicates: int
    invalid: int
    memory_ids: list[str]
    errors: list[str] = []


class MemoryListResponse(BaseModel):
    items: list[MemoryResponse]
    total: int
    limit: int
    offset: int


class FeedbackRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    answer: str | None = Field(default=None, max_length=MAX_CONTENT_CHARS)
    rating: int = Field(..., ge=-1, le=1)
    correction: str | None = Field(default=None, max_length=MAX_CONTENT_CHARS)


class FeedbackResponse(BaseModel):
    feedback_id: str
    memory_id: str | None = None
    learned: bool


class RecallRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    top_k: int = Field(default=5, ge=1, le=20)
    branch: str | None = Field(default=None, max_length=40)


class StatsResponse(BaseModel):
    total_memories: int
    by_kind: dict[str, int]
    by_branch: dict[str, int]
    feedback_entries: int
    total_recalls: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/learn", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def learn(
    request: TeachRequest,
    api_key: str = Depends(verify_api_key),
):
    """Teach one fact, rule, definition, Q&A pair or correction."""
    try:
        memory = teach_memory(
            content=sanitize_input(request.content, MAX_CONTENT_CHARS),
            question=sanitize_input(request.question, 2_000) if request.question else None,
            kind=request.kind,
            source=sanitize_input(request.source, 100) or "api",
            branch=sanitize_input(request.branch, 40) if request.branch else None,
            tags=request.tags,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return memory


@router.post("/learn/bulk", response_model=BulkTeachResponse)
def learn_bulk(
    request: BulkTeachRequest,
    api_key: str = Depends(verify_api_key),
):
    """Teach up to 500 entries in one call (used by the teaching CLI)."""
    entries = []
    for item in request.memories:
        entry = item.model_dump()
        entry["content"] = sanitize_input(entry["content"], MAX_CONTENT_CHARS)
        if entry.get("question"):
            entry["question"] = sanitize_input(entry["question"], 2_000)
        entries.append(entry)
    return teach_many(entries, source="api")


@router.get("/learned", response_model=MemoryListResponse)
def learned_memories(
    api_key: str = Depends(verify_api_key),
    kind: str | None = Query(default=None, max_length=40),
    branch: str | None = Query(default=None, max_length=40),
    query: str | None = Query(default=None, max_length=500),
    limit: int = Query(default=100, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
):
    """List learned memories (newest first) with optional filters."""
    if kind and kind not in MEMORY_KINDS:
        raise HTTPException(status_code=422, detail=f"kind must be one of {MEMORY_KINDS}")
    return list_memories(
        kind=kind, branch=branch, query=query, limit=limit, offset=offset
    )


@router.get("/learned/{memory_id}", response_model=MemoryResponse)
def learned_memory(
    memory_id: str = Path(..., min_length=4, max_length=64),
    api_key: str = Depends(verify_api_key),
):
    memory = get_memory(memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail=f"No memory found for id={memory_id}")
    return memory


@router.delete("/learned/{memory_id}")
def forget(
    memory_id: str = Path(..., min_length=4, max_length=64),
    api_key: str = Depends(verify_api_key),
):
    """Forget one memory. Returns 404 when it never existed."""
    if not forget_memory(memory_id):
        raise HTTPException(status_code=404, detail=f"No memory found for id={memory_id}")
    return {"memory_id": memory_id, "forgotten": True}


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def feedback(
    request: FeedbackRequest,
    api_key: str = Depends(verify_api_key),
):
    """Rate an answer (-1/0/1) and optionally correct it.

    A correction is learned immediately; a positive rating without a
    correction promotes the answer itself when it is substantial.
    """
    try:
        return record_feedback(
            question=sanitize_input(request.question, 2_000),
            rating=request.rating,
            answer=sanitize_input(request.answer, MAX_CONTENT_CHARS) if request.answer else None,
            correction=(
                sanitize_input(request.correction, MAX_CONTENT_CHARS)
                if request.correction
                else None
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/recall")
def recall(
    request: RecallRequest,
    api_key: str = Depends(verify_api_key),
):
    """Inspect what SANAD would recall for a question (debugging/teaching)."""
    memories = recall_memories(
        sanitize_input(request.question, 2_000),
        top_k=request.top_k,
        branch=request.branch,
    )
    return {"memories": memories, "count": len(memories)}


@router.get("/learning/stats", response_model=StatsResponse)
def learning_stats(api_key: str = Depends(verify_api_key)):
    """What SANAD knows: totals by kind and branch, plus feedback counts."""
    return memory_stats()
