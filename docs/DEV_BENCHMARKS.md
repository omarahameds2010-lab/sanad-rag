# SANAD Dev Benchmarks Log (Honest Plumbing Proof — NOT Production Numbers)

> **Read this first.** Every number below was produced on dev-only backends
> (`HashEmbedding` + Gemini-with-`FakeLLM`-fallback, embedded Qdrant on one
> Windows machine). They prove the pipeline, the endpoints, and the harness
> work end-to-end. They do **NOT** measure Arabic retrieval quality and must
> **NOT** be copied into `docs/benchmark_results.md`, which is reserved for
> runs with real embeddings (`bge-m3`/`multilingual-e5`) on a real host.
> Each evaluation row traces to a stored SQLite run (`data/sanad.db`,
> `evaluation_runs`) — nothing here is hand-typed.

> **2026-10-27 update:** `bge-m3` now loads and embeds on this host (the old
> scipy/Application Control blocker is gone). The first real retrieval-only
> runs (23-source and 35-source manifest corpora) are recorded in
> `docs/benchmark_results.md`. The rows below remain dev-only and are kept
> as pipeline history, not as retrieval-quality claims.

Environment (2026-10-16): Windows + Python 3.14 venv,
`EMBEDDING_MODEL=hash-dev` (128-dim trigram hash), LLM = Gemini 3.8 Flash
with `FakeLLM` fallback (fallback wired into `/evaluate/run` by commit
`456c988`; without it, Gemini 45s timeouts returned HTTP 500),
Qdrant embedded (`data/qdrant_local`), `bge-m3` unavailable on this host
(scipy DLL blocked by Application Control policy).

## 1. Test suite: 117/117 passing (2026-11-03)

| File | Tests | Covers |
|---|---|---|
| `test_security.py` | 23 | sanitization, injection detection, rate limit, auth, headers |
| `test_api.py` | 17 | health, ingest, query, extractive + branch/source filters, evaluate report |
| `test_query_expansion.py` | 9 | Arabic synonyms/templates, variation caps |
| `test_query_pipeline.py` | 9 | full contract, empty index, fallback, extractive parity, branch/source scope, prune |
| `test_hierarchical_chunking.py` | 9 | parent-child linkage, size invariants, long unpunctuated text |
| `test_evaluation_harness.py` | 9 | batch metrics, persistence, retrieval-only, no-ingest, warm-up, axes roundtrip, legacy migration |
| `test_phase8_integration.py` | 6 | hierarchical + rerank + expansion |
| `test_corpus_manifest.py` | 7 | SHA-256 manifest, filler removal, strict audit, full wave promotion |
| `test_ingestion_pipeline.py` | 5 | ingest → store → retrieve, stale-tail replacement |
| `test_chunking.py` | 7 | Arabic sentence splitting, long-sentence word-boundary fallback, structured heritage headings |
| `test_bm25_index.py` | 3 | full-collection pagination, cached index, post-ranking scope filter, score normalization |
| `test_vector_store.py` | 1 | bounded Qdrant upsert batches for dictionary-sized sources |
| `test_embeddings.py` | 5 | e5 query/passage prefixes, bge-m3 no-prefix, OpenAI dimensions |
| `test_reranker.py` | 3 | empty-query order preservation, empty chunks, no-op |
| `test_benchmark_docs.py` | 2 | 13-column results schema, header consistency |
| `test_runtime_validation.py` | 2 | forced teacher review on invalid grades |
| **Total** | **117** | **0 failures** |

Experimental axes (`embedding/llm/chunker/reranker/expansion/dev-flag`)
are now persisted per run — comparisons are DB-reproducible;
pre-existing rows read back with NULL axes.

Command: `$env:EMBEDDING_MODEL='hash-dev'; $env:QDRANT_URL='local'; $env:SANAD_API_KEYS='demo-key-123'; pytest tests/ -q`
(API server must be stopped first: embedded Qdrant takes an exclusive
file lock — a documented limitation, not a bug.)

## 1b. CI pipeline (2026-10-27)

The public badge was red for 21 consecutive runs. Root causes, all fixed:

| Symptom | Cause | Fix |
|---|---|---|
| Collection error in `tests.yml` | workflow installed a hand-written package subset instead of `requirements.txt` | installs `requirements-ci.txt` (same pins the suite verifies) |
| `ruff` failed | 175 violations, never linted | `pyproject.toml` selects E4/E7/E9/F/UP/I/RUF; **0 violations** on `src/ tests/ scripts/` |
| `pip-audit` failed | 14 CVEs in Starlette 0.46.0 | Starlette upgraded to 1.3.1 → **0 known vulnerabilities** |
| Qdrant service unhealthy | healthcheck used `wget`, absent from the image | runner-side probe of `/readyz` before tests |
| 5 auth tests failed without `.env` | app runs with auth **disabled** when `SANAD_API_KEYS` is unset (dev fail-open), while tests assert 401 | CI sets a test-only `SANAD_API_KEYS=demo-key-123` |

`ruff`/`mypy` also caught three real defects, fixed here: a duplicate
`"من"` dictionary key in `query_expansion.py` (the interrogative sense was
silently overwritten by the preposition sense), `c.max_score` read on a
dataclass that only defines `max` (`rubric.py`), and `temperature=` passed
to an Anthropic SDK version that no longer accepts it (`llm_client.py`).
The duck-typed `SimpleGradingConfig` was replaced by the real validated
`GradingConfig` model.

Verification, run in a clean venv with `requirements-ci.txt`, `.env` removed
and no `sentence-transformers`/`torch` installed (i.e. CI conditions):

| Mode | Result | Time |
|---|---|---|
| Embedded Qdrant (`tests.yml`) | **86 passed** | 3.91 s |
| Qdrant server 1.20.0 via Docker (`ci-cd.yml`) | **86 passed** | 4.71 s |
| `ruff check` / `mypy` | clean / clean (33 files) | — |
| `pip-audit -r requirements.txt` | 0 vulnerabilities | — |

CI deliberately omits the 2 GB torch install: every embedding import is
lazy. The cross-encoder test therefore exercises the documented keyword
fallback; real `bge-reranker-base` numbers stay in §2b (dev-host run).
Docker image build/push now happens only on releases, not on every commit.

Command: `python -m pytest tests/ -q` (CI simulation used the same command).

## 2. Retrieval evaluation on the real library (`sanad_library_golden.json`)

Golden questions are written against chunk text read verbatim from the
banks (chunk ids reproduced by re-chunking with the same `arabic`
settings). The shipped corpus is now governed by
`data/knowledge/corpus_manifest.json`: 39 sources with SHA-256 fingerprints,
enforced by `scripts/audit_corpus.py --strict` and
`tests/test_corpus_manifest.py`. Template filler (`adab_1..8`), the
English-padded `adab_al_talib` / `hadith_qudsiya_large` stubs, the
`seeds_*` generator inputs, and the 343 local-only `gen_supreme_core_*`
shards are excluded by policy and cannot be indexed by
`scripts/ingest_corpus.py`.

| run_id (short) | config | n | Precision@5 | Recall@5 | p50 (s) | p95 (s) |
|---|---|---|---|---|---|---|
| `3610f320` | library-baseline | 8 | 0.125 | 0.625 | 10.69 | 161.73 |
| `98e0969a` | library-pruned | 8 | 0.125 | 0.625 | 5.56 | 40.89 |
| `d740fec8` | library-v2 | 10 | 0.140 | 0.700 | 1.86 | 8.00 |
| `42ed6da4` | library-v3 | 12 | 0.150 | 0.750 | 0.57 | 12.82 |
| `736268c2` | library-v4 | 14 | 0.143 | 0.714 | 3.90 | 14.73 |
| `8257350b` | library-v5 | 16 | 0.150 | 0.750 | 12.91 | 152.17 |

## 2b. Phase 7 arm comparison (same golden v5, hash-dev)

First measured before/after of the optimization arms. Relative deltas
are meaningful even on dev embeddings; absolute values are not.

| run_id (short) | config | rerank | expansion | Precision@5 | Recall@5 |
|---|---|---|---|---|---|
| `8257350b` | library-v5 (baseline) | off | off | 0.150 | 0.750 |
| `fb791a1e` | library-exp | off | on | 0.138 | 0.688 |
| `97d3e429` | library-rerank | on (real `BAAI/bge-reranker-base`) | off | 0.150 | 0.750 |
| `f5e4bf9c` | library-both | on | on | 0.138 | 0.688 |

Reading: expansion slightly hurts here (11/16 vs 12/16) — synonym
variations add noise under coarse trigram retrieval; reranking changes
nothing on this set (same membership, reordered). Neither arm moves the
needle while retrieval itself is hash-based — the honest conclusion is
that **embeddings are the bottleneck**, not ranking. Caveats: the
reranker default is English-centric (`bge-reranker-base`, Arabic ideally
wants a multilingual reranker), and `evaluation_runs` storage drops the
`reranker_used` axis (comparison currently reproducible only from this
log + run_ids, not from the DB).

Reading: recall climbs as genuine banks are added (0.625 → 0.75);
precision stays ~0.13–0.15, the expected ceiling of trigram-hash
retrieval. Latency is Gemini-dominated (timeouts + fallback), **not**
retrieval time — pure retrieval answers in ~30–55ms (see §4).

## 2c. First real bge-m3 retrieval-only runs (2026-10-27)

Same golden v5 (16 questions), Qdrant server 1.20.0 in Docker, CPU-only.
No LLM was called; `--no-ingest` scored the already-ingested collection.

| run_id (short) | config | embedding | n | Precision@5 | Recall@5 | p50 (s) | p95 (s) |
|---|---|---|---|---|---|---|---|
| `0b5110ff` | bge-m3-arabic-23 | BAAI/bge-m3 (1024d) | 16 | 0.1875 | 0.9375 | 0.3156 | 0.6182 |
| `b0877c18` | bge-m3-arabic-35 (pre-fix) | BAAI/bge-m3 (1024d) | 16 | 0.1875 | 0.9375 | 0.3403 | 0.6115 |
| `64e2df16` | bge-m3-arabic-35 | BAAI/bge-m3 (1024d) | 16 | 0.1875 | 0.9375 | 0.3639 | 0.6194 |

Canonical rows with host and reproduction details:
`docs/benchmark_results.md`. `b0877c18` was the first 35-source pass; it
ran before the content correction described below and is superseded by
`64e2df16` (kept here for audit history). Against the hash-dev v5
baseline (0.150/0.750), recall rose by 0.1875 absolute (15/16 vs 12/16
questions hit) and precision by 0.0375. The latency is query embedding +
Qdrant search on CPU, so it is not comparable to the Gemini-dominated dev
latencies above.

The 35-source run added the 12 remaining audited files (169 genuine
chunks; 722 → 891). Its first flat chunking of the punctuation-free poem
`نظم الآجرومية` produced 2 chunks (max 11,522 chars); the chunker now
splits long sentences at word boundaries, producing 18 chunks (max 800).
The 23 earlier sources' chunk boundaries were verified byte-identical
(722/722) after that fix, so the golden labels remain valid. A content
correction moved 394 proverb lines that had been mislabeled at the top of
`duaa_quran_bank.txt` into `amthal_hikam.txt`; the duaa source now holds
153 lines of supplications and Quranic lessons. Both sources were
re-ingested, and the corrected 35-source collection has 891 points. The
larger corpus left precision/recall unchanged: the added genuine content
did not displace the correct top-5 results.

## 2d. 39-source heritage wave (2026-10-28)

The four OpenITI editions were cleaned, hashed, and added to the manifest. The
live `sanad_chunks_arabic_1024` collection now holds **71,124 points**:
70,233 structured heritage chunks plus 891 legacy Arabic chunks. The
collection is green; the manifest contains 39 sources and 42,099,096 verified
clean-text characters.

| run_id (short) | config | embedding | n | Precision@5 | Recall@5 | p50 (s) | p95 (s) |
|---|---|---|---|---|---|---|---|
| `781b69e5` | bge-m3-39-source-heritage | BAAI/bge-m3 (1024d) | 16 | 0.2 | 1.0 | 0.2664 | 0.4707 |

This run scored the existing collection with `--no-ingest --retrieval-only`;
no LLM, reranker, or query expansion was used. The stored chunker axis is
`arabic` because that was the harness flag; the collection is the mixed
39-source index described above. The run raised recall from 0.9375 to 1.0 and
precision from 0.1875 to 0.2 versus the 35-source run. The lower latency is
consistent with warm caches and run order, not a controlled speedup. Canonical
host and reproduction details are in `docs/benchmark_results.md`.

## 3. Live index snapshot (2026-10-16, `sanad_chunks_*`)

3,657 points total. Queryable library (`arabic_128`): 695 points across
27 sources — 17 genuine banks + golden samples + a few named test
residues (`branch-*-doc`, `doc1`, `test`). Legacy `*_1024` collections
(2,836 points) are stale remains from mixed-backend experiments, not
live data. 266 filler points were quarantined and deleted (commit
`e60b1c2`); the 10 filler sources are listed in
`scripts/prune_index.py::FILLER_SOURCES` with the audit rationale.

> **2026-11-03:** the embedded `arabic_128` dev index still holds the
> earlier 23-source wave (733 points across 31 source ids: 722 genuine
> points + 11 test residues) and is not the release index. The Docker-server
> `sanad_chunks_arabic_1024` release collection holds all 39 manifest sources
> and 71,124 points (70,233 structured heritage chunks + 891 legacy chunks),
> ingested with `BAAI/bge-m3`.

## 4. Live endpoint proofs (this host, hash-dev)

- `POST /query/extractive` (no LLM): 3 passages in **38.8ms**,
  `cited_chunk_ids == retrieved` by construction.
- `branch=nahw` → only `gen_fixed_irab` chunks; `branch=sarf` → only
  `gen_sarf_tables_p1`; `source_ids=[adab_2_v1, adab_3_v1]` → only those
  sources. All HTTP 200.
- `POST /evaluate/run` on 14 questions: HTTP 200 via fallback
  (previously HTTP 500 on Gemini timeout — fixed in `456c988`).

## 5. How to produce REAL numbers

1. Linux/Docker host without DLL restrictions.
2. `EMBEDDING_MODEL=bge-m3` (or `multilingual-e5`) + `QDRANT_URL`
   pointing at Qdrant server (`docker compose up -d qdrant` — no code
   change needed, `vector_store.get_client` already switches).
3. Re-ingest via `scripts/ingest_corpus.py --chunker structured` (the
   manifest is SHA-256-verified), then run
   `scripts/run_evaluation.py --retrieval-only --no-ingest` on
   `data/golden_dataset/sanad_library_golden.json`.
4. Append the resulting row to `docs/benchmark_results.md` — that file,
   not this one, is the production record.

> **2026-11-03 LMS scope update:** `sanad.scope.ts` now covers all 39 sources
> across 9 branches; the LMS API suite passes 358/358, and `tsc --noEmit` plus
> `nest build` are green. The table and E2E transcript below are the verified
> 35-source run; a fresh live 39-source E2E is still pending.

## 6. LMS integration verification (sanad-edtech)

Cross-repo proof that the Learning Platform actually consumes the
contracts above. SANAD commits: extractive endpoint (`a9f948c`),
branch filters (`117a508`, `7a002ee`), grading fallback (`456c988`),
forced review (`3ca918a`). LMS commits: `78b9d69` (SanadClient +
evaluate wiring + prisma secret fix), `3e4340d` (scope map, ask-sanad
proxy, AI grading panel).

| Check | Result |
|---|---|
| LMS api suite (`apps/api`, jest) | 187/187 passing (19 suites) |
| LMS api production build (`nest build` via pre-commit) | green, DI graph valid |
| LMS web suite (vitest) + `tsc --noEmit` | 51/51 passing, clean |
| Live `POST /query/extractive` + `branch`/`source_ids` filters | HTTP 200, scoped correctly |
| Live `POST /evaluate/submission` (2-criteria rubric) | `COMPLETED`, criteria scored, `needs_teacher_review` honored |
| Contract lessons (both enforced live) | `request_id`/`submission_id`/`question_id` must be UUIDs (else 422); rubric sum must equal `max_score` (else 422) |

### Live LMS -> SANAD extractive E2E (2026-10-28)

The Railway `DATABASE_URL` was completed by the owner, so the previously
blocked joint run is now recorded. The LMS API was built from commit
`5ac122d` (scope map: 35 sources across 8 branches) and booted on
`127.0.0.1:3102` against the Railway Postgres; `/api/health` reported
`database: up`. SANAD ran on `127.0.0.1:8000` with
`EMBEDDING_MODEL=BAAI/bge-m3` and `QDRANT_URL=http://localhost:6333`
(collection `sanad_chunks_arabic_1024`, 891 points / 35 sources;
`/health` = `{status: ok, qdrant_ok: true, db_ok: true}`).

Flow: teacher login on the seeded `sanad-demo` tenant ->
`GET /api/v1/assignments` (real seeded assignment
`2894d632-fc3e-499e-9bba-962eedcf09a6`, "واجب: إعراب وتحليل") ->
`POST /api/v1/assignments/<id>/ask-sanad`. The endpoint is pure
extractive retrieval; no LLM was called. The LMS resolves the branch
server-side and sends explicit `source_ids`; the browser never chooses
the scope.

| Branch | Scope sources | Passages | Cited | `retrieval_ms` | Top-3 sources |
|---|---:|---:|---:|---:|---|
| nahw | 9 | 5 | 5 | 310.39 | `huruf_maani_v1`, `gen_fixed_irab_v1`, `opensource_nazm_ajurrumiyya_v1` |
| adab | 9 | 5 | 5 | 312.46 | `amthal_hikam_v1` x3 |
| quran | 2 | 5 | 5 | 306.73 | `duaa_quran_bank_v1`, `juzamma_tafsir_v1` x2 |

The `nahw` scope includes the two new-wave banks (`irab_quran_hadith_v1`,
`opensource_nazm_ajurrumiyya_v1`); the live response retrieved a passage
from `opensource_nazm_ajurrumiyya_v1`. The `adab` scope includes the nine
adab banks, including `amthal_hikam_v1`; the `quran` scope includes
`duaa_quran_bank_v1`. This proves the LMS map and the 35-source SANAD
index agree at runtime.

Scope-map change: `sanad.scope.ts` previously covered 17 sources in 7
branches; it now covers all 35 sources in 8 branches (nahw 9, sarf 3,
balagha 5, arood 2, adab 9, lugha 3, quran 2, sira 2). The two SANAD
`misc` banks are surfaced where learners expect them:
`tahleel_egaba_v1` under adab and `tarikh_masr_v1` under sira. A new
`sanad.scope.spec.ts` pins the 35-source/8-branch invariant. The LMS API
suite is 357/357 (35 suites) and `nest build` is green. The teacher
grading UI previously omitted adab; its selector now renders All plus all
eight branches from `apps/web/app/lib/sanad-branches.ts`, and a Vitest
spec pins the nine entries (web suite 147/147, 10 files; `next build`
green).

Not exercised in this live run: `POST /evaluate/submission` / the LMS
`evaluate-ai` essay-grading path. The 1024 benchmark collection is flat
`arabic`; essay grading uses hierarchical retrieval and an approved LLM,
which need their own live collection/key. The extractive path recorded
here is the one SANAD serves to students.

Reproduce locally (use a real key; the dev key is not recorded here):

```bash
# SANAD
EMBEDDING_MODEL=bge-m3 QDRANT_URL=http://localhost:6333 \
  python -m uvicorn src.api.main:app --port 8000
# LMS (separate repo)
PORT=3102 SANAD_BASE_URL=http://localhost:8000 SANAD_API_KEY=... \
  pnpm --filter api build && pnpm --filter api start:prod
```

The LMS scope commit is `5ac122d`; the UI branch-selector commit is
`cd03fb0`; the SANAD benchmark commit is `33cc8e0`.
