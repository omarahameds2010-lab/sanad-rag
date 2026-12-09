# Multi-tenant chat (`POST /chat`)

A grounded conversational endpoint: the LLM only phrases an answer from what
SANAD gives it. Evidence order is fixed by the pipeline:

1. **Learned memories** recalled from the caller's tenant (never another
   tenant), respecting user/scope visibility.
2. **Retrieved document passages** (unchanged hybrid ranking, optional
   `branch`/`source_ids` filters).
3. **Style rules** (`branch = "style"`) as instructions, never citations.
   Role-tagged rules (`role:student` / `role:teacher`) are applied first, with
   untagged rules as the fallback.

The generation prompt is the existing grounding prompt: answer only from the
context and say so explicitly when the evidence is missing. The primary LLM is
the configured one (`GEMINI_API_KEY` → Gemini, otherwise `FakeLLM` for dev);
if it raises, the existing fallback LLM answers instead.

## Request

```json
{
  "question": "ما الفرق بين الحال والتمييز؟",
  "tenant_id": "tenant-a",
  "user_id": "student-42",
  "user_role": "student",
  "top_k": 5,
  "branch": "nahw",
  "source_ids": ["source-1"],
  "use_learned_memory": true
}
```

| Field | Type | Default | Notes |
|---|---|---|---|
| `question` | string 1..2000 | required | sanitized |
| `tenant_id` | string? | `default` | body wins, then `X-Tenant-Id`, then `default`; ≤100 chars |
| `user_id` | string? | none | body wins, then `X-User-Id` |
| `user_role` | `student` \| `teacher` | `student` | selects role style rules |
| `top_k` | int 1..20 | 5 | document passages |
| `branch` | string? | none | library branch filter |
| `source_ids` | string[]? | none | Explorer sub-filter |
| `use_learned_memory` | bool | true | tenant memory + style rules |

## Response

```json
{
  "answer": "...",
  "cited_chunk_ids": ["..."],
  "learned_memory_ids": ["mem_..."],
  "model_used": "gemini-3.8-flash",
  "retrieval_ms": 12.3,
  "generation_ms": 840.1
}
```

`learned_memory_ids` are reported separately and never counted as document
citations (`cited_chunk_ids` only carries document chunk ids). The response
shape of `/query` and `/query/extractive` is unchanged.

## Teaching tenant material

```bash
curl -X POST http://localhost:8000/learn \
  -H "Content-Type: application/json" \
  -H "X-Tenant-Id: tenant-a" \
  -H "X-User-Id: student-42" \
  -d '{"content":"الفاعل مرفوع.","question":"ما إعراب الفاعل؟","scope":"tenant"}'
```

`scope` is `private` (default; only its owner), `tenant` (everyone in the
tenant) or `shared` (every tenant). Style rules use `"branch": "style"` and
may carry `"tags": ["role:student"]`.

## Limits

- Tenancy is enforced in SQL (`WHERE tenant_id = ?`) on every memory read and
  write; the headers are only the entry contract. This service is not the
  LMS's security boundary by itself.
- Legacy rows (before scoping) live in tenant `default`; header-less calls
  still see exactly them, which is what keeps old integrations working.
- `user_id IS NULL` rows are readable by every user of their tenant (they
  predate user scoping). New private memories always store the caller's id.
- No streaming, no conversation history and no cross-tenant aggregation:
  every call is independent and answers from one tenant's evidence.
