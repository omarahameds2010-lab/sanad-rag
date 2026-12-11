"""
Query pipeline — the "Query path" from docs/architecture.md §3, made real:
normalize -> hybrid retrieve -> rerank (optional) -> generate (with fallback) -> timed response.

Phase 7 update: supports optional reranking for optimization comparisons.
Phase 8 update: supports parent-child (hierarchical) retrieval and query expansion.
"""

from time import perf_counter
from typing import Any

from src.embeddings.base import EmbeddingModel
from src.generation.citation_guard import GuardResult, guard_citations
from src.generation.llm_client import GenerationResult, LLMClient
from src.ingestion.normalize import normalize_for_retrieval
from src.retrieval.hybrid import hybrid_retrieve
from src.retrieval.reranker import Reranker
from src.retrieval.vector_store import collection_for_chunker, get_client


def retrieve_passages(
    question: str,
    embedding_model: EmbeddingModel,
    top_k: int = 5,
    reranker: Reranker | None = None,
    chunker_type: str = "arabic",
    enable_query_expansion: bool = False,
    source_ids: list[str] | None = None,
    branch: str | None = None,
    semantic_weight: float = 1.0,
    keyword_weight: float = 1.0,
) -> tuple[list[dict], float]:
    """Retrieval-only half of the query path (no LLM involved).

    Returns (retrieved_chunks, retrieval_ms). Shared by answer_question
    and the extractive endpoint so both rank identically.

    source_ids / branch scope retrieval to Explorer sub-filters; both
    handle None as "search everything" (backward compatible).

    semantic_weight / keyword_weight scale the RRF contributions of the
    semantic and BM25 rankings in the standard hybrid path (default 1/1 is
    classic equal-weight RRF).
    """
    from src.retrieval.vector_store import build_scope_filter

    retrieval_start = perf_counter()
    normalized_question = normalize_for_retrieval(question)
    question_vector = embedding_model.embed_query(normalized_question)
    query_filter = build_scope_filter(source_ids, branch)

    def payload_filter(payload: dict) -> bool:
        if source_ids and payload.get("source_id") not in source_ids:
            return False
        if branch and payload.get("branch") != branch:
            return False
        return True

    # Determine collections based on chunker type
    is_hierarchical = chunker_type == "hierarchical"

    if is_hierarchical:
        # For hierarchical: retrieve from children collection, then map to parents
        if enable_query_expansion:
            retrieved_chunks = _hierarchical_retrieve_with_expansion(
                question,
                embedding_model,
                top_k=top_k * 2 if reranker else top_k,
                reranker=reranker,
                query_filter=query_filter,
                payload_filter=payload_filter,
            )
        else:
            retrieved_chunks = _hierarchical_retrieve(
                question_vector,
                normalized_question,
                embedding_model,
                top_k=top_k * 2 if reranker else top_k,
                reranker=reranker,
                query_filter=query_filter,
                payload_filter=payload_filter,
            )
    else:
        # Standard retrieval (with optional query expansion)
        if enable_query_expansion:
            retrieved_chunks = _retrieve_with_expansion(
                question,
                embedding_model,
                top_k=top_k * 2 if reranker else top_k,
                chunker_type=chunker_type,
                reranker=reranker,
                query_filter=query_filter,
                payload_filter=payload_filter,
            )
        else:
            retrieve_k = top_k * 2 if reranker else top_k
            collection = collection_for_chunker(chunker_type, embedding_model.dimensions)
            retrieved_chunks = hybrid_retrieve(
                question_vector, normalized_question, top_k=retrieve_k, collection=collection,
                query_filter=query_filter, payload_filter=payload_filter,
                semantic_weight=semantic_weight, keyword_weight=keyword_weight,
            )

            # Apply reranking if provided
            if reranker:
                retrieved_chunks = reranker.rerank(normalized_question, retrieved_chunks, top_k=top_k)

    retrieval_ms = (perf_counter() - retrieval_start) * 1000
    return retrieved_chunks, retrieval_ms


def answer_question(
    question: str,
    embedding_model: EmbeddingModel,
    primary_llm: LLMClient,
    fallback_llm: LLMClient | None = None,
    top_k: int = 5,
    reranker: Reranker | None = None,
    chunker_type: str = "arabic",
    enable_query_expansion: bool = False,
    source_ids: list[str] | None = None,
    branch: str | None = None,
    use_learned_memory: bool = False,
    learned_top_k: int = 3,
    tenant_id: str = "default",
    user_id: str | None = None,
    user_role: str | None = None,
    semantic_weight: float = 1.0,
    keyword_weight: float = 1.0,
) -> dict:
    """
    Returns a dict matching the /query response contract in
    docs/architecture.md §4: {answer, cited_chunk_ids, retrieval_ms,
    generation_ms}, plus the additive citation-guard fields
    ``citations_repaired`` and ``unknown_cited_ids``.

    Args:
        question: user's question
        embedding_model: embedding model to use
        primary_llm: primary LLM for generation
        fallback_llm: fallback LLM if primary fails
        top_k: number of chunks to retrieve
        reranker: optional reranker to re-rank retrieved chunks
        chunker_type: chunking strategy used at ingestion time
        enable_query_expansion: whether to expand the query with Arabic synonyms/variations
        source_ids: optional Explorer sub-filter (only these sources)
        branch: optional Explorer sub-filter (library branch)
        use_learned_memory: prepend recalled learned memories to the LLM
            context. They are deliberately NOT added to
            ``retrieved_chunk_ids``: retrieval evaluation must keep
            measuring the document index only.
        learned_top_k: maximum number of learned memories to inject
    """
    retrieved_chunks, retrieval_ms = retrieve_passages(
        question=question,
        embedding_model=embedding_model,
        top_k=top_k,
        reranker=reranker,
        chunker_type=chunker_type,
        enable_query_expansion=enable_query_expansion,
        source_ids=source_ids,
        branch=branch,
        semantic_weight=semantic_weight,
        keyword_weight=keyword_weight,
    )

    learned_chunks = (
        _learned_context(
            question,
            branch,
            source_ids,
            learned_top_k,
            tenant_id=tenant_id,
            user_id=user_id,
            user_role=user_role,
            embedding_model=embedding_model,
        )
        if use_learned_memory
        else []
    )
    # Style/behaviour rules go AFTER the documents on purpose: they are
    # instructions, not evidence, and a dev extractive backend (FakeLLM)
    # echoes the first chunk — it must never echo a style rule as an answer.
    style_chunks = (
        _style_context(
            tenant_id=tenant_id, user_id=user_id, user_role=user_role
        )
        if use_learned_memory
        else []
    )
    context_chunks = learned_chunks + retrieved_chunks + style_chunks

    generation_start = perf_counter()
    fallback_used = False
    try:
        result = primary_llm.generate(question, context_chunks)
        used_model = primary_llm.name
    except Exception as primary_error:
        # Reliability strategy from docs/architecture.md §6: fall back
        # instead of surfacing a raw exception to the user.
        if fallback_llm is None:
            raise
        result = fallback_llm.generate(question, context_chunks)
        used_model = f"{fallback_llm.name} (fallback, primary failed: {primary_error})"
        fallback_used = True

    # Citation Guard: style rules are instructions, never evidence, so only
    # learned memories and retrieved documents are citable.
    evidence_chunks = learned_chunks + retrieved_chunks
    result, guard, used_model = _guarded_generation(
        question=question,
        context_chunks=context_chunks,
        evidence_chunks=evidence_chunks,
        result=result,
        used_model=used_model,
        fallback_llm=fallback_llm,
        fallback_used=fallback_used,
    )
    generation_ms = (perf_counter() - generation_start) * 1000

    return {
        "answer": result.answer,
        "cited_chunk_ids": guard.cited_ids,
        "citations_repaired": guard.repaired,
        "unknown_cited_ids": guard.unknown_ids,
        "retrieved_chunk_ids": [c["chunk_id"] for c in retrieved_chunks],
        "learned_memory_ids": [c["memory_id"] for c in learned_chunks],
        "retrieval_ms": round(retrieval_ms, 2),
        "generation_ms": round(generation_ms, 2),
        "model_used": used_model,
        "n_chunks_retrieved": len(retrieved_chunks),
        "reranker_used": reranker.name if reranker else "none",
        "chunker_type": chunker_type,
        "query_expansion_enabled": enable_query_expansion,
    }


def _guarded_generation(
    question: str,
    context_chunks: list[dict],
    evidence_chunks: list[dict],
    result: GenerationResult,
    used_model: str,
    fallback_llm: LLMClient | None,
    fallback_used: bool,
) -> tuple[GenerationResult, GuardResult, str]:
    """Guard citations, retrying once with the fallback per the documented policy.

    Retry only when every citation was unknown, the context is non-empty and
    a fallback exists that did not already produce this answer. A retry is
    kept only if it grounds at least one citation; otherwise the original
    guarded answer (with ``ok=False``) is returned.
    """
    guard = guard_citations(result.answer, result.cited_chunk_ids, evidence_chunks)
    every_citation_unknown = bool(guard.unknown_ids) and not guard.cited_ids
    if not (
        every_citation_unknown
        and evidence_chunks
        and fallback_llm is not None
        and not fallback_used
    ):
        return result, guard, used_model

    try:
        retry = fallback_llm.generate(question, context_chunks)
    except Exception:
        return result, guard, used_model

    retry_guard = guard_citations(retry.answer, retry.cited_chunk_ids, evidence_chunks)
    if not (retry_guard.ok or retry_guard.cited_ids):
        guard.notes.append(
            f"fallback retry '{fallback_llm.name}' produced no valid citations"
        )
        return result, guard, used_model

    retry_guard.notes.insert(
        0,
        f"regenerated once with fallback '{fallback_llm.name}' "
        "because no citation matched the context",
    )
    retry_guard.repaired = True
    return retry, retry_guard, f"{fallback_llm.name} (fallback, citation retry)"


def _learned_context(
    question: str,
    branch: str | None,
    source_ids: list[str] | None,
    top_k: int,
    tenant_id: str = "default",
    user_id: str | None = None,
    user_role: str | None = None,
    embedding_model: EmbeddingModel | None = None,
) -> list[dict]:
    """Recall learned memories as LLM context chunks.

    Skipped when the caller restricts retrieval to explicit source_ids: the
    user asked for those documents only, and a memory is not one of them.
    ``embedding_model`` enables semantic recall for memories that were
    backfilled for that model; recall falls back to lexical matching when the
    model is None or anything goes wrong. Any failure returns [] on purpose —
    learning is an additive layer and must never break the answer path.
    """
    if source_ids:
        return []
    try:
        from src.learning.recall import recall_memories

        memories = recall_memories(
            question,
            top_k=top_k,
            branch=branch,
            tenant_id=tenant_id,
            user_id=user_id,
            user_role=user_role,
            embedding_model=embedding_model,
        )
    except Exception:
        return []
    return [
        {
            "chunk_id": f"learned::{memory['memory_id']}",
            "memory_id": memory["memory_id"],
            "source_id": "learned-memory",
            "branch": memory.get("branch") or "learned",
            "raw_text": memory["content"],
            "text": memory["content"],
            "score": memory["score"],
            "fused_score": memory["score"],
            "is_learned": True,
        }
        for memory in memories
    ]


def _style_context(
    top_k: int = 5,
    tenant_id: str = "default",
    user_id: str | None = None,
    user_role: str | None = None,
) -> list[dict]:
    """Always-on style/behaviour rules taught under branch ``style``.

    They are deliberately not recalled by similarity: a rule like "be firm
    with a wrong fact" has no lexical overlap with the question, but it must
    shape every answer. Appended after the evidence so they read as
    instructions, and excluded from ``learned_memory_ids`` and from the
    extractive evidence list (they are not sources).

    Scoped like every memory read: the caller's tenant only, then the
    caller's visible rules; role-tagged rules (``role:student`` /
    ``role:teacher``) come first with global style as the fallback.

    Any failure returns []: style is an additive layer, never a reason to
    fail a query.
    """
    try:
        from src.learning.memory import list_memories
        from src.learning.recall import memory_visible_to, style_rank

        items = list_memories(
            branch="style",
            status="active",
            limit=max(top_k * 4, 20),
            tenant_id=tenant_id,
        )["items"]
        items = [m for m in items if memory_visible_to(m, user_id)]
        items = style_rank(items, user_role)[:top_k]
    except Exception:
        return []
    return [
        {
            "chunk_id": f"learned::{memory['memory_id']}",
            "memory_id": memory["memory_id"],
            "source_id": "learned-style",
            "branch": "style",
            "raw_text": memory["content"],
            "text": memory["content"],
            "score": 1.0,
            "fused_score": 1.0,
            "is_learned": True,
            "is_style": True,
        }
        for memory in items
    ]


def recall_learned_passages(
    question: str,
    top_k: int = 3,
    branch: str | None = None,
    source_ids: list[str] | None = None,
    tenant_id: str = "default",
    user_id: str | None = None,
    user_role: str | None = None,
    embedding_model: EmbeddingModel | None = None,
) -> list[dict]:
    """Learned memories formatted as extractive passages (no LLM).

    Kept separate from the document passages: ``/query/extractive`` returns
    them in their own field so a citation can always be traced back to
    either an ingested source or a taught memory, never confused.
    """
    chunks = _learned_context(
        question,
        branch,
        source_ids,
        top_k,
        tenant_id=tenant_id,
        user_id=user_id,
        user_role=user_role,
        embedding_model=embedding_model,
    )
    return [
        {
            "chunk_id": chunk["chunk_id"],
            "source_id": chunk["source_id"],
            "branch": chunk["branch"],
            "text": chunk["raw_text"],
            "score": float(chunk["score"]),
        }
        for chunk in chunks
    ]


def _hierarchical_retrieve(
    question_vector: list[float],
    normalized_question: str,
    embedding_model: EmbeddingModel,
    top_k: int = 5,
    reranker: Reranker | None = None,
    query_filter=None,
    payload_filter=None,
) -> list[dict]:
    """
    Hierarchical (parent-child) retrieval:
    1. Search child chunks in the children collection
    2. Map retrieved children to their parent chunks
    3. Deduplicate parents (keep highest-scoring child per parent)
    4. Return parent chunks for LLM context
    """
    from src.retrieval.bm25_index import bm25_search
    from src.retrieval.hybrid import RRF_K
    from src.retrieval.vector_store import search as semantic_search
    
    client = get_client()
    dims = embedding_model.dimensions
    
    # Search child collection
    child_collection = collection_for_chunker("hierarchical_children", dims)
    
    # Semantic search on children
    semantic_results = semantic_search(client, question_vector, top_k=top_k * 2, collection=child_collection, query_filter=query_filter)
    # BM25 search on children
    keyword_results = bm25_search(normalized_question, top_k=top_k * 2, collection=child_collection, payload_filter=payload_filter)
    
    # Fuse with RRF (same as hybrid_retrieve)
    fused_scores: dict[str, float] = {}
    payload_by_id: dict[str, dict] = {}
    
    for rank, result in enumerate(semantic_results):
        cid = result["chunk_id"]
        fused_scores[cid] = fused_scores.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
        payload_by_id[cid] = result
    
    for rank, result in enumerate(keyword_results):
        cid = result["chunk_id"]
        fused_scores[cid] = fused_scores.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
        payload_by_id.setdefault(cid, result)
    
    ranked_child_ids = sorted(fused_scores, key=lambda cid: fused_scores[cid], reverse=True)
    top_children = [
        {**payload_by_id[cid], "fused_score": fused_scores[cid]}
        for cid in ranked_child_ids[:top_k]
    ]
    
    # Map children to parents. Keyed by (source_id, parent_id) because
    # parent_ids restart at parent_0 inside every source document —
    # keying by parent_id alone returns a parent from the wrong document.
    parent_map: dict[tuple[str, str], dict] = {}

    for child in top_children:
        parent_id = child.get("parent_id")
        source_id = child.get("source_id", "")
        if not parent_id:
            continue

        key = (source_id, parent_id)
        score = child.get("fused_score", 0.0)
        child_id = child.get("chunk_id")

        if key not in parent_map or score > parent_map[key]["best_score"]:
            # Fetch parent chunk from parents collection
            parent_collection = collection_for_chunker("hierarchical_parents", dims)
            parent_payload = _fetch_parent_by_id(client, parent_collection, parent_id, source_id=source_id)

            if parent_payload:
                parent_map[key] = {
                    "payload": parent_payload,
                    "best_score": score,
                    "child_ids": [child_id],
                }
        else:
            parent_map[key]["child_ids"].append(child_id)

    # Convert parent map to list of chunks for LLM
    parent_chunks = []
    for (source_id, parent_id), data in parent_map.items():
        payload = data["payload"]
        payload = {
            **payload,
            "fused_score": data["best_score"],
            "child_ids": data["child_ids"],
            # Full stable ID (matches the Qdrant point ID scheme
            # "{source_id}::parent::{parent_id}") so citations are unambiguous
            # across documents.
            "chunk_id": f"{source_id}::parent::{parent_id}",
        }
        parent_chunks.append(payload)
    
    # Sort by best score
    parent_chunks.sort(key=lambda c: c.get("fused_score", 0.0), reverse=True)
    
    # Apply reranking if provided (rerank parents based on question)
    if reranker:
        parent_chunks = reranker.rerank(normalized_question, parent_chunks, top_k=top_k)
    else:
        parent_chunks = parent_chunks[:top_k]
    
    return parent_chunks


def _fetch_parent_by_id(
    client, collection: str, parent_id: str, source_id: str | None = None
) -> dict | None:
    """Fetch a parent chunk by its parent_id from the parents collection.

    source_id scoping is required because parent_ids restart at parent_0
    inside every source document.
    """
    from qdrant_client.models import FieldCondition, Filter, MatchValue

    try:
        conditions: list[Any] = [FieldCondition(key="parent_id", match=MatchValue(value=parent_id))]
        if source_id:
            conditions.append(FieldCondition(key="source_id", match=MatchValue(value=source_id)))
        results = client.scroll(
            collection_name=collection,
            scroll_filter=Filter(must=conditions),
            limit=1,
            with_payload=True,
        )
        if results[0]:
            point = results[0][0]
            return {"chunk_id": parent_id, **point.payload}
    except Exception:
        pass
    return None


def _retrieve_with_expansion(
    question: str,
    embedding_model: EmbeddingModel,
    top_k: int = 5,
    chunker_type: str = "arabic",
    reranker: Reranker | None = None,
    query_filter=None,
    payload_filter=None,
) -> list[dict]:
    """
    Retrieve using multi-query expansion (Arabic synonyms/templates) + RRF fusion.
    """
    from src.retrieval.query_expansion import expand_and_retrieve

    return expand_and_retrieve(
        question,
        embedding_model,
        top_k=top_k,
        chunker_type=chunker_type,
        reranker=reranker,
        max_variations=3,
        query_filter=query_filter,
        payload_filter=payload_filter,
    )


def _hierarchical_retrieve_with_expansion(
    question: str,
    embedding_model: EmbeddingModel,
    top_k: int = 5,
    reranker: Reranker | None = None,
    query_filter=None,
    payload_filter=None,
) -> list[dict]:
    """
    Hierarchical retrieval with query expansion:
    1. Expand query into variations
    2. For each variation, run hierarchical retrieval
    3. Fuse parent results across variations via RRF
    """
    from src.retrieval.query_expansion import expand_query
    
    expanded_queries = expand_query(question, max_variations=3)
    
    all_parent_scores: dict[str, float] = {}
    parent_payloads: dict[str, dict] = {}
    
    for q_idx, expanded_q in enumerate(expanded_queries):
        # Get embedding for this variation
        from src.ingestion.normalize import normalize_for_retrieval
        normalized = normalize_for_retrieval(expanded_q)
        question_vector = embedding_model.embed_query(normalized)
        
        # Run standard hierarchical retrieval for this variation
        parents = _hierarchical_retrieve(
            question_vector,
            normalized,
            embedding_model,
            top_k=top_k * 2,
            reranker=None,  # Don't rerank intermediate results
            query_filter=query_filter,
            payload_filter=payload_filter,
        )
        
        # Fuse across query variations
        for rank, parent in enumerate(parents):
            parent_id = parent.get("chunk_id")
            if not parent_id:
                continue
            score = 1.0 / (60 + rank + 1 + q_idx * 0.1)  # RRF with query damping
            all_parent_scores[parent_id] = all_parent_scores.get(parent_id, 0.0) + score
            parent_payloads[parent_id] = parent
    
    # Rank fused parents
    ranked_parent_ids = sorted(all_parent_scores, key=lambda pid: all_parent_scores[pid], reverse=True)
    fused_parents = [
        {**parent_payloads[pid], "fused_score": all_parent_scores[pid]}
        for pid in ranked_parent_ids[:top_k]
    ]
    
    # Apply reranking if provided
    if reranker:
        from src.ingestion.normalize import normalize_for_retrieval
        normalized_original = normalize_for_retrieval(question)
        fused_parents = reranker.rerank(normalized_original, fused_parents, top_k=top_k)
    else:
        fused_parents = fused_parents[:top_k]
    
    return fused_parents