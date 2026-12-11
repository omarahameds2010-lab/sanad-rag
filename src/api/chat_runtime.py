"""Grounded conversational endpoint: SANAD retrieves, the LLM only phrases.

The evidence order is fixed by the pipeline: learned memories (tenant
scoped) -> retrieved document passages -> style rules (instructions, never
citations). No new provider is introduced: Gemini/FakeLLM selection stays in
``src.api.deps._get_llm_clients`` and the existing grounding prompt.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from src.api import deps
from src.retrieval.query_pipeline import answer_question
from src.security import sanitize_input, verify_api_key

router = APIRouter(tags=["Chat"])

MAX_SCOPE_ID_CHARS = 100


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2_000)
    tenant_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    user_id: str | None = Field(default=None, max_length=MAX_SCOPE_ID_CHARS)
    user_role: Literal["student", "teacher"] = Field(default="student")
    top_k: int = Field(default=5, ge=1, le=20)
    branch: str | None = Field(default=None, max_length=40)
    source_ids: list[str] | None = Field(default=None, max_length=50)
    use_learned_memory: bool = Field(
        default=True,
        description="Use the tenant's learned memories and always-on style rules",
    )


class ChatResponse(BaseModel):
    answer: str
    cited_chunk_ids: list[str]
    learned_memory_ids: list[str]
    model_used: str
    retrieval_ms: float
    generation_ms: float
    # Additive citation-guard fields; omitted from the JSON while at their
    # defaults (response_model_exclude_defaults) so the existing /chat
    # contract stays byte-compatible when nothing was repaired.
    citations_repaired: bool = False
    unknown_cited_ids: list[str] = []


def _scope_value(
    raw: str | None, field: str, default: str | None
) -> str | None:
    """Cap, sanitize and default a tenant/user identifier."""
    value = (raw or "").strip()
    if len(value) > MAX_SCOPE_ID_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"{field} must be at most {MAX_SCOPE_ID_CHARS} characters",
        )
    value = sanitize_input(value, MAX_SCOPE_ID_CHARS).strip()
    return value or default


@router.post("/chat", response_model=ChatResponse, response_model_exclude_defaults=True)
def chat(
    request: ChatRequest,
    api_key: str = Depends(verify_api_key),
    x_tenant_id: str | None = Header(default=None, alias="X-Tenant-Id"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
):
    """Answer a question from SANAD's evidence with the configured LLM.

    Tenant/user come from the body, then ``X-Tenant-Id``/``X-User-Id``, then
    ``default``. Learned memory ids are reported separately and are never
    counted as document citations.
    """
    tenant_id = _scope_value(
        request.tenant_id or x_tenant_id, "tenant_id", "default"
    ) or "default"
    user_id = _scope_value(request.user_id or x_user_id, "user_id", None)
    clean_question = sanitize_input(request.question, 2_000)
    if not clean_question.strip():
        raise HTTPException(status_code=422, detail="question must not be empty")

    embedding_model = deps._get_embedding_model()
    primary_llm, fallback_llm = deps._get_llm_clients()

    result = answer_question(
        question=clean_question,
        embedding_model=embedding_model,
        primary_llm=primary_llm,
        fallback_llm=fallback_llm,
        top_k=request.top_k,
        source_ids=request.source_ids,
        branch=request.branch,
        use_learned_memory=request.use_learned_memory,
        tenant_id=tenant_id,
        user_id=user_id,
        user_role=request.user_role,
    )

    return ChatResponse(
        answer=result["answer"],
        # Learned memories live in their own context space; a dev extractive
        # backend may echo one, but it is not a document citation.
        cited_chunk_ids=[
            chunk_id
            for chunk_id in result["cited_chunk_ids"]
            if not chunk_id.startswith("learned::")
        ],
        learned_memory_ids=result.get("learned_memory_ids", []),
        model_used=result["model_used"],
        retrieval_ms=result["retrieval_ms"],
        generation_ms=result["generation_ms"],
        citations_repaired=result.get("citations_repaired", False),
        unknown_cited_ids=result.get("unknown_cited_ids", []),
    )
