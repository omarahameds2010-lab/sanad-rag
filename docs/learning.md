# Learning in SANAD

SANAD learns through a **durable memory**, not through weight updates.
There is no fine-tuning here: embedding and LLM weights are untouched.
What changes is what SANAD can recall and put in front of the generator.

```
teach / feedback â”€â”€â–º learned_memories (SQLite) â”€â”€â–º recall (Arabic matcher)
                                                        â”‚
                                                        â–¼
                         /query  â”€â”€â–º generation context (before retrieved chunks)
                         /query/extractive â”€â”€â–º learned_passages (separate field)
```

## Why memory instead of fine-tuning

| | Memory layer | Fine-tuning |
|---|---|---|
| Cost | zero GPU | GPU + training data |
| Update time | one API call | retrain + redeploy |
| Auditability | every memory has provenance | opaque |
| Reversible | delete one row | retrain |
| Evaluation impact | none on retrieval metrics | hard to isolate |

The project constraint is a student budget with no GPU cluster, and the
evaluation-first philosophy demands that every claim be traceable. A memory
row is traceable; a weight delta is not.

## The store (`src/learning/memory.py`)

Two SQLite tables in the same `data/sanad.db` used by the evaluation
harness:

- `learned_memories` â€” `memory_id`, `kind` (fact/qa/correction/rule/definition),
  optional trigger `question`, `content`, `source`, `branch`, `tags`,
  a unique `fingerprint`, usage counters and timestamps.
- `answer_feedback` â€” the raw feedback log (`question`, `answer`, `rating`,
  `correction`, the promoted `memory_id`).

Teaching is idempotent: the fingerprint is the SHA-256 of the normalized
question + content, so re-running a bank only adds what changed.

Learning rules from feedback (deliberately conservative):

- a **correction** always becomes a `correction` memory tied to the question;
- a **positive rating without correction** promotes the answer to a `qa`
  memory when it is substantial (â‰¥ 20 chars);
- a **negative rating without correction** is logged but teaches nothing â€”
  we know it was wrong, not what is right.

## Recall (`src/learning/recall.py`)

Matching is lexical and deterministic:

1. normalize with the same Arabic normalization used for documents
   (diacritics stripped, alef/ya/ta-marbuta unified);
2. tokenize, drop Arabic stopwords, map common Egyptian colloquial words to
   MSA (`Ø¥ÙŠÙ‡` â†’ `Ù…Ø§`, `Ù„ÙŠÙ‡` â†’ `Ù„Ù…Ø§Ø°Ø§`, `Ø§Ø²Ø§ÙŠ` â†’ `ÙƒÙŠÙ`, ...);
3. light stemming: one definite-article prefix, one common
   pronoun/plural suffix, then a consonant skeleton (`Ø£Ø­ÙƒØ§Ù…`/`Ø­ÙƒÙ…`,
   `Ø£Ø¹Ø±Ø¨`/`Ø¥Ø¹Ø±Ø§Ø¨` meet);
4. score by IDF-weighted coverage of the question tokens; an exact trigger
   question match is 1.0, a one-word question must appear in the trigger
   question (content-only matches are heavily discounted).

IDF is computed over the current bank (cached per bank version, see *Recall
caching* below), so rare words (entities, technical terms) dominate the
score and a question about France does not match a memory about Cairo just
because both say "capital".

**Known limit:** this is not root-based morphology. Words sharing
consonants can over-match (`Ø§Ù„ÙØ§Ø¹Ù„` and `Ø§Ù„ÙØ¹Ù„` both reduce to `ÙØ¹Ù„`).
`min_score`, the branch filter and the trigger-question field are the
guards. See *Semantic recall (optional)* below for the embedding arm.

### Semantic recall (optional)

Lexical recall always runs and stays the fallback. When an `EmbeddingModel`
is passed to `recall_memories(..., embedding_model=model)`, SANAD also
embeds the question once and compares it with the memories that have a
stored vector for that exact model name:

- vectors live in `memory_embeddings` (`memory_id`, `model`, `dims`,
  float32 `vector` BLOB, `updated_at`), keyed by `(memory_id, model)` and
  always joined back to `learned_memories`, so a tenant can never read
  another tenant's vectors; forgetting a memory deletes its vectors;
- the semantic score is a cosine similarity computed over the same
  tenant/branch-filtered candidates (capped at 5000) as the lexical arm;
- fusion is `max(lexical, (1 - semantic_weight) * lexical + semantic_weight
  * semantic)` with `semantic_weight` defaulting to 0.9 and `min_score` to
  0.4 (measured, not guessed: see *Measured recall defaults* below). At that
  weight a semantic-only match contributes 90% of its cosine, while the
  `max` keeps any stronger lexical match. Enabling semantics can only
  promote a memory, never demote one that already matched.

Vectors are **not** created automatically. Run the backfill after teaching
new memories (and after changing the embedding model):

```
.venv/Scripts/python scripts/backfill_memory_embeddings.py --dry-run
.venv/Scripts/python scripts/backfill_memory_embeddings.py
.venv/Scripts/python scripts/backfill_memory_embeddings.py --batch-size 64 --limit 500
```

The backfill is idempotent and resumable: it skips memories that already
have a current vector for the same model and dimensions.

**Limits:** vectors are stored per model name, so changing the embedding
model requires re-running the backfill (old rows are ignored, never
reused); vectors of a different dimension are skipped; NumPy is used when
available and plain Python otherwise; and any failure in the semantic arm
(no stored embeddings, model error, missing dependency) silently falls
back to lexical recall. Learning must never break answering.

### Recall caching

`recall_memories` keeps two bounded in-process LRU caches of immutable
snapshots (one lock, no time-based expiry): the tokenized bank + IDF per
(database, tenant, branch, user, role, bank version), and one model's
row-normalized vector matrix per (database, tenant, model, embeddings
version). A version is a cheap SQLite aggregate over the tenant's rows
(`COUNT`, `MAX(updated_at)`, `MAX(memory_id)`, `MAX(last_used_at)`; for
vectors also `COUNT`/`MAX(updated_at)`/`MAX(memory_id)`), so a
teach/forget/feedback/backfill from *any* process invalidates on the next
call. The tenant is part of every key: a snapshot is never served across
tenants. The call after a change pays the rebuild (cold); later calls are
warm. `clear_recall_caches()` drops everything.

## Integration points

- `answer_question(..., use_learned_memory=True)` prepends recalled
  memories to the LLM context. They are **not** added to
  `retrieved_chunk_ids`, so the evaluation harness (which calls
  `retrieve_passages`) still measures the document index only.
- `/query` uses learned memory by default (`use_learned_memory: true`).
- `/query/extractive` returns memories in `learned_passages`, kept separate
  from document `passages`/`cited_chunk_ids`, so every citation is
  traceable to either an ingested source or a taught memory.
- `source_ids` scoping disables learned memory: the caller asked for those
  documents only.

### Style and behaviour rules

Memories taught under the reserved branch `style` (kind `rule`) are
**always** appended to the generation context of `/query`, after the
documents, regardless of the question. They are instructions, not
evidence: they never appear in `learned_memory_ids`, `retrieved_chunk_ids`
or the extractive passages, and they are placed last so a dev extractive
backend (FakeLLM echoes the first chunk) cannot echo a rule as an answer.
This is how SANAD's tone (direct answer, firm correction of wrong facts,
brief analysis, light humour when appropriate, no invention) is taught and
edited like any other knowledge: `POST /learn` with `branch: "style"`.


Learning is an additive layer: any recall failure returns an empty list
rather than breaking the answer path.

## API

All endpoints require `X-API-Key` like the rest of the API.

| Endpoint | Method | Purpose |
|---|---|---|
| `/learn` | POST | teach one memory (`content`, optional `question`, `kind`, `branch`, `tags`, `scope`) |
| `/learn/bulk` | POST | teach up to 500 entries; invalid rows are counted, not fatal |
| `/learned` | GET | list memories (`kind`, `branch`, `query`, `limit`, `offset`) |
| `/learned/{memory_id}` | GET | read one memory |
| `/learned/{memory_id}` | DELETE | forget one memory |
| `/feedback` | POST | rate an answer (-1/0/1) and optionally correct it |
| `/recall` | POST | inspect what would be recalled for a question |
| `/learning/stats` | GET | totals by kind/branch + feedback counts |
| `/chat` | POST | grounded conversational answer (see `docs/multi_tenant_chat.md`) |

## Multi-tenant memory

Every memory and feedback row carries a tenant:

- `tenant_id` (`TEXT NOT NULL DEFAULT 'default'`), `user_id` (nullable)
  and `scope` (`private` | `tenant` | `shared`) on `learned_memories`;
  `tenant_id`/`user_id` on `answer_feedback`.
- Old databases are upgraded in place on the next connection
  (`PRAGMA table_info` + `ALTER TABLE`); existing rows read as tenant
  `default`, scope `private`, and keep their original fingerprint, so nothing
  is lost and re-teaching old facts stays idempotent.
- The table's `UNIQUE(fingerprint)` predates tenancy and cannot be dropped
  without rebuilding the table, so the tenant is folded into the hash for
  non-default tenants: the same fact can exist in two tenants, and still
  deduplicates inside one.
- Reads always filter by tenant. Inside a tenant, `recall` returns the
  caller's private memories + `tenant`/`shared` memories + pre-scoping rows
  (`user_id IS NULL`); another user's private memory is never returned.
- Style rules (`branch = "style"`) are scoped the same way. Tag a rule
  `role:student` or `role:teacher` to target one role; untagged rules apply
  to everyone, and a rule tagged for another role is ignored.

Callers set the scope with `X-Tenant-Id` / `X-User-Id` headers (or the
`tenant_id`/`user_id` body fields on POST requests). Without them the call
stays on the `default` tenant, exactly like before tenancy. Values are
length-checked (≤100 chars) and sanitized.

## Teaching banks

Banks live in `data/learning/*.json` (or `.jsonl`):

```json
{
  "memories": [
    {
      "question": "ÙƒÙ… Ø¹Ø¯Ø¯ Ø³ÙˆØ± Ø§Ù„Ù‚Ø±Ø¢Ù† Ø§Ù„ÙƒØ±ÙŠÙ…ØŸ",
      "content": "Ø¹Ø¯Ø¯ Ø³ÙˆØ± Ø§Ù„Ù‚Ø±Ø¢Ù† Ø§Ù„ÙƒØ±ÙŠÙ… 114 Ø³ÙˆØ±Ø©.",
      "branch": "quran",
      "tags": ["Ø¹Ù„ÙˆÙ… Ø§Ù„Ù‚Ø±Ø¢Ù†"]
    }
  ]
}
```

Load them offline (no API server needed):

```bash
# Windows
.venv\Scripts\python scripts/teach_sanad.py --dry-run
.venv\Scripts\python scripts/teach_sanad.py
.venv\Scripts\python scripts/teach_sanad.py --stats
```

`sanad_core_knowledge.json`, `sanad_more_knowledge.json`,
`sanad_tutor_knowledge.json`, `sanad_curriculum_knowledge.json`,
`sanad_arabic_deep_knowledge.json`, `sanad_quran_hadith_deep.json`,
`sanad_school_subjects.json` and `sanad_style_and_life.json` ship with
1834 verified entries across
nahw/sarf/balagha/arood/quran/hadith/lugha/adab/sira/misc/style. Add files to
`data/learning/` and re-run the script; duplicates are skipped.

## Honest limitations

- Recall is lexical: paraphrases with different vocabulary can be missed.
- The memory is local SQLite, single-writer; it is not a distributed
  knowledge service.
- Teaching changes answers, not model capability. If a memory is wrong,
  SANAD will confidently repeat it: curate the bank and use
  `DELETE /learned/{id}`.
- No automatic forgetting/decay yet; `use_count`/`last_used_at` are
  recorded so a future policy can be added.

<!-- recall-eval:start -->
## Measured recall defaults

Evaluation set: **147 paraphrase pairs** over adab 20, arood 5, balagha 30, hadith 6, lugha 8, misc 20, nahw 30, quran 6, sarf 8, sira 8, style 6 (`data/learning/recall_eval.json`). Each query is a restatement of a stored question (colloquial, synonym or concept) and is validated to not copy it verbatim; the expected memory id was verified against the bank.

All arms (147 queries, 15,898-memory bank, bge-m3):

| semantic_weight | min_score | Recall@1 | Recall@3 | Recall@5 | MRR | misses | median miss rank |
|---|---|---|---|---|---|---|---|
| 0.0 | 0.30 | 0.639 | 0.789 | 0.850 | 0.736 | 3 | 207 |
| 0.0 | 0.40 | 0.633 | 0.776 | 0.823 | 0.721 | 10 | 6.5 |
| 0.0 | 0.50 | 0.578 | 0.721 | 0.762 | 0.662 | 24 | 5.0 |
| 0.0 | 0.55 | 0.558 | 0.694 | 0.728 | 0.636 | 31 | 4 |
| 0.0 | 0.60 | 0.531 | 0.660 | 0.687 | 0.604 | 38 | 3.0 |
| 0.3 | 0.30 | 0.687 | 0.878 | 0.912 | 0.790 | 1 | 804 |
| 0.3 | 0.40 | 0.680 | 0.871 | 0.905 | 0.783 | 3 | 18 |
| 0.3 | 0.50 | 0.646 | 0.810 | 0.830 | 0.732 | 15 | 2 |
| 0.3 | 0.55 | 0.605 | 0.769 | 0.782 | 0.689 | 23 | 1 |
| 0.3 | 0.60 | 0.565 | 0.707 | 0.721 | 0.639 | 33 | 1 |
| 0.5 | 0.30 | 0.701 | 0.884 | 0.918 | 0.802 | 1 | 59 |
| 0.5 | 0.40 | 0.701 | 0.884 | 0.918 | 0.802 | 1 | 59 |
| 0.5 | 0.50 | 0.694 | 0.871 | 0.898 | 0.790 | 4 | 3.0 |
| 0.5 | 0.55 | 0.653 | 0.810 | 0.830 | 0.737 | 15 | 2 |
| 0.5 | 0.60 | 0.592 | 0.735 | 0.748 | 0.668 | 29 | 1 |
| 0.7 | 0.30 | 0.728 | 0.898 | 0.925 | 0.821 | 0 | - |
| 0.7 | 0.40 | 0.728 | 0.898 | 0.925 | 0.820 | 1 | 11 |
| 0.7 | 0.50 | 0.728 | 0.898 | 0.925 | 0.820 | 1 | 11 |
| 0.7 | 0.55 | 0.694 | 0.864 | 0.891 | 0.786 | 6 | 1.0 |
| 0.7 | 0.60 | 0.626 | 0.776 | 0.796 | 0.706 | 22 | 1.0 |
| 0.9 | 0.30 | 0.735 | 0.912 | 0.932 | 0.828 | 0 | - |
| 0.9 | 0.40 | 0.735 | 0.912 | 0.932 | 0.828 | 0 | - |
| 0.9 | 0.50 | 0.735 | 0.905 | 0.925 | 0.825 | 1 | 2 |
| 0.9 | 0.55 | 0.728 | 0.898 | 0.918 | 0.818 | 2 | 1.5 |
| 0.9 | 0.60 | 0.687 | 0.850 | 0.871 | 0.774 | 9 | 1 |
| 1.0 | 0.30 | 0.735 | 0.912 | 0.925 | 0.827 | 0 | - |
| 1.0 | 0.40 | 0.735 | 0.912 | 0.925 | 0.827 | 0 | - |
| 1.0 | 0.50 | 0.735 | 0.912 | 0.925 | 0.827 | 0 | - |
| 1.0 | 0.55 | 0.728 | 0.898 | 0.912 | 0.817 | 2 | 1.5 |
| 1.0 | 0.60 | 0.707 | 0.871 | 0.884 | 0.793 | 6 | 1.0 |

**Winner:** semantic_weight=0.9, min_score=0.40 (MRR 0.828, Recall@5 0.932).

Best lexical-only arm: MRR 0.736 at min_score=0.30. Arm shipped before this measurement (0.5/0.55): MRR 0.737, Recall@5 0.830.

Latency per real `recall_memories` call: **0.22s** semantic / 3.272s cold, vs 0.052s lexical-only / 1.34s cold (median of 3 warm calls; cold is the first call after clearing the in-process cache).

Limits: one run on one machine; the paraphrases were authored by the same model that runs the evaluation (authoring bias); the bank skews to nahw/balagha, so the numbers are weighted toward them.
<!-- recall-eval:end -->
