# Learning in SANAD

SANAD learns through a **durable memory**, not through weight updates.
There is no fine-tuning here: embedding and LLM weights are untouched.
What changes is what SANAD can recall and put in front of the generator.

```
teach / feedback ──► learned_memories (SQLite) ──► recall (Arabic matcher)
                                                        │
                                                        ▼
                         /query  ──► generation context (before retrieved chunks)
                         /query/extractive ──► learned_passages (separate field)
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

- `learned_memories` — `memory_id`, `kind` (fact/qa/correction/rule/definition),
  optional trigger `question`, `content`, `source`, `branch`, `tags`,
  a unique `fingerprint`, usage counters and timestamps.
- `answer_feedback` — the raw feedback log (`question`, `answer`, `rating`,
  `correction`, the promoted `memory_id`).

Teaching is idempotent: the fingerprint is the SHA-256 of the normalized
question + content, so re-running a bank only adds what changed.

Learning rules from feedback (deliberately conservative):

- a **correction** always becomes a `correction` memory tied to the question;
- a **positive rating without correction** promotes the answer to a `qa`
  memory when it is substantial (≥ 20 chars);
- a **negative rating without correction** is logged but teaches nothing —
  we know it was wrong, not what is right.

## Recall (`src/learning/recall.py`)

Matching is lexical and deterministic:

1. normalize with the same Arabic normalization used for documents
   (diacritics stripped, alef/ya/ta-marbuta unified);
2. tokenize, drop Arabic stopwords, map common Egyptian colloquial words to
   MSA (`إيه` → `ما`, `ليه` → `لماذا`, `ازاي` → `كيف`, ...);
3. light stemming: one definite-article prefix, one common
   pronoun/plural suffix, then a consonant skeleton (`أحكام`/`حكم`,
   `أعرب`/`إعراب` meet);
4. score by IDF-weighted coverage of the question tokens; an exact trigger
   question match is 1.0, a one-word question must appear in the trigger
   question (content-only matches are heavily discounted).

IDF is computed over the current bank on every recall, so rare words
(entities, technical terms) dominate the score and a question about France
does not match a memory about Cairo just because both say "capital".

**Known limit:** this is not root-based morphology. Words sharing
consonants can over-match (`الفاعل` and `الفعل` both reduce to `فعل`).
`min_score`, the branch filter and the trigger-question field are the
guards. A semantic recall arm can be added later without changing the
store.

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
| `/learn` | POST | teach one memory (`content`, optional `question`, `kind`, `branch`, `tags`) |
| `/learn/bulk` | POST | teach up to 500 entries; invalid rows are counted, not fatal |
| `/learned` | GET | list memories (`kind`, `branch`, `query`, `limit`, `offset`) |
| `/learned/{memory_id}` | GET | read one memory |
| `/learned/{memory_id}` | DELETE | forget one memory |
| `/feedback` | POST | rate an answer (-1/0/1) and optionally correct it |
| `/recall` | POST | inspect what would be recalled for a question |
| `/learning/stats` | GET | totals by kind/branch + feedback counts |

## Teaching banks

Banks live in `data/learning/*.json` (or `.jsonl`):

```json
{
  "memories": [
    {
      "question": "كم عدد سور القرآن الكريم؟",
      "content": "عدد سور القرآن الكريم 114 سورة.",
      "branch": "quran",
      "tags": ["علوم القرآن"]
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
`sanad_tutor_knowledge.json` and `sanad_curriculum_knowledge.json` ship with
420 verified entries across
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
