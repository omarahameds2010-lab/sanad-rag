"""Learning API: teach SANAD, inspect its memory, and give feedback.

Design notes:
- Every write endpoint requires the same ``X-API-Key`` as the rest of the
  API; teaching is a privileged action that changes future answers.
- Teaching is idempotent (normalized question+content fingerprint), so
  retrying a request or re-loading a bank cannot duplicate memories.
- ``/feedback`` is the online-learning path: a correction becomes a
  ``correction`` memory, a positive rating can promote a good answer.
"""

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from pydantic import BaseModel, Field

from src.learning.memory import (
    MEMORY_KINDS,
    forget_memory,
    get_memory,
    list_feedback,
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
MAX_SCOPE_ID_CHARS = 100


def _scope_id(raw: str | None, field: str, default: str | None) -> str | None:
    """Length-check, sanitize and default one tenant/user identifier."""
    value = (raw or "").strip()
    if len(value) > MAX_SCOPE_ID_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"{field} must be at most {MAX_SCOPE_ID_CHARS} characters",
        )
    value = sanitize_input(value, MAX_SCOPE_ID_CHARS).strip()
    return value or default


def _scope(
    body_tenant: str | None = None,
    body_user: str | None = None,
    header_tenant: str | None = None,
    header_user: str | None = None,
) -> tuple[str, str | None]:
    """Resolve (tenant_id, user_id): body field, then header, then default.

    Identifiers are sanitized and capped; tenancy is enforced again by every
    SQL query, so this is only the entry contract, not the isolation itself.
    """
    return (
        _scope_id(body_tenant or header_tenant, "tenant_id", "default") or "default",
        _scope_id(body_user or header_user, "user_id", None),
    )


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
    tenant_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    user_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    scope: str | None = Field(default=None, max_length=20)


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
    tenant_id: str = "default"
    user_id: str | None = None
    scope: str = "private"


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
    tenant_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    user_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    scope: str | None = Field(default=None, max_length=20)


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
    tenant_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    user_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)


class FeedbackResponse(BaseModel):
    feedback_id: str
    memory_id: str | None = None
    learned: bool


class RecallRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    top_k: int = Field(default=5, ge=1, le=20)
    branch: str | None = Field(default=None, max_length=40)
    tenant_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    user_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)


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
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
):
    """Teach one fact, rule, definition, Q&A pair or correction.

    Tenant: ``X-Tenant-Id`` header or ``tenant_id`` body field (default
    ``default``); user: ``X-User-Id`` or ``user_id``.
    """
    tenant_id, user_id = _scope(
        request.tenant_id, request.user_id, x_tenant_id, x_user_id
    )
    try:
        memory = teach_memory(
            content=sanitize_input(request.content, MAX_CONTENT_CHARS),
            question=sanitize_input(request.question, 2_000) if request.question else None,
            kind=request.kind,
            source=sanitize_input(request.source, 100) or "api",
            branch=sanitize_input(request.branch, 40) if request.branch else None,
            tags=request.tags,
            tenant_id=tenant_id,
            user_id=user_id,
            scope=request.scope or "private",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return memory


@router.post("/learn/bulk", response_model=BulkTeachResponse)
def learn_bulk(
    request: BulkTeachRequest,
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
):
    """Teach up to 500 entries in one call (used by the teaching CLI)."""
    tenant_id, user_id = _scope(
        request.tenant_id, request.user_id, x_tenant_id, x_user_id
    )
    entries = []
    for item in request.memories:
        entry = item.model_dump()
        entry["content"] = sanitize_input(entry["content"], MAX_CONTENT_CHARS)
        if entry.get("question"):
            entry["question"] = sanitize_input(entry["question"], 2_000)
        entries.append(entry)
    try:
        return teach_many(
            entries,
            source="api",
            tenant_id=tenant_id,
            user_id=user_id,
            scope=request.scope or "private",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/learned", response_model=MemoryListResponse)
def learned_memories(
    api_key: str = Depends(verify_api_key),
    kind: str | None = Query(default=None, max_length=40),
    branch: str | None = Query(default=None, max_length=40),
    query: str | None = Query(default=None, max_length=500),
    limit: int = Query(default=100, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
):
    """List learned memories (newest first) with optional filters."""
    tenant_id, user_id = _scope(None, None, x_tenant_id, x_user_id)
    if kind and kind not in MEMORY_KINDS:
        raise HTTPException(status_code=422, detail=f"kind must be one of {MEMORY_KINDS}")
    return list_memories(
        kind=kind,
        branch=branch,
        query=query,
        limit=limit,
        offset=offset,
        tenant_id=tenant_id,
        user_id=user_id,
    )


@router.get("/learned/{memory_id}", response_model=MemoryResponse)
def learned_memory(
    memory_id: str = Path(..., min_length=4, max_length=64),
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
):
    tenant_id, _ = _scope(None, None, x_tenant_id, None)
    memory = get_memory(memory_id, tenant_id=tenant_id)
    if memory is None:
        raise HTTPException(status_code=404, detail=f"No memory found for id={memory_id}")
    return memory


@router.delete("/learned/{memory_id}")
def forget(
    memory_id: str = Path(..., min_length=4, max_length=64),
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
):
    """Forget one memory. Returns 404 when it never existed in this tenant."""
    tenant_id, _ = _scope(None, None, x_tenant_id, None)
    if not forget_memory(memory_id, tenant_id=tenant_id):
        raise HTTPException(status_code=404, detail=f"No memory found for id={memory_id}")
    return {"memory_id": memory_id, "forgotten": True}


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def feedback(
    request: FeedbackRequest,
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
):
    """Rate an answer (-1/0/1) and optionally correct it.

    A correction is learned immediately; a positive rating without a
    correction promotes the answer itself when it is substantial.
    """
    tenant_id, user_id = _scope(
        request.tenant_id, request.user_id, x_tenant_id, x_user_id
    )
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
            tenant_id=tenant_id,
            user_id=user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/feedback")
def recent_feedback(
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    limit: int = Query(default=50, ge=1, le=500),
):
    """Recent feedback inside the caller's tenant, newest first.

    Feeds the review table in the memory page: a teacher can see ratings and
    corrections without querying the database directly.
    """
    tenant_id, _ = _scope(None, None, x_tenant_id, x_user_id)
    return {"items": list_feedback(limit=limit, tenant_id=tenant_id)}


@router.post("/recall")
def recall(
    request: RecallRequest,
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
):
    """Inspect what SANAD would recall for a question (debugging/teaching)."""
    tenant_id, user_id = _scope(
        request.tenant_id, request.user_id, x_tenant_id, x_user_id
    )
    memories = recall_memories(
        sanitize_input(request.question, 2_000),
        top_k=request.top_k,
        branch=request.branch,
        tenant_id=tenant_id,
        user_id=user_id,
    )
    return {"memories": memories, "count": len(memories)}


@router.get("/learning/stats", response_model=StatsResponse)
def learning_stats(
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
):
    """What SANAD knows in this tenant: totals by kind and branch, plus feedback counts."""
    tenant_id, _ = _scope(None, None, x_tenant_id, None)
    return memory_stats(tenant_id=tenant_id)
