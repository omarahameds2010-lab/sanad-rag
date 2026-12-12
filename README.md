# SANAD (Ø³Ù†Ø¯) â€” Arabic-First RAG Evaluation Platform

> **Ø³Ù†Ø¯**: Ø§Ù„Ø£Ø³Ø§Ø³ Ø§Ù„Ù„ÙŠ Ø¨ØªØ±ØªÙƒØ² Ø¹Ù„ÙŠÙ‡ â€” Ø¨Ø§Ù„Ø¸Ø¨Ø· Ø²ÙŠ Ù…Ø§ Ø§Ù„Ù…Ø´Ø±ÙˆØ¹ Ø¯Ù‡ Ø¨ÙŠØ¨Ù†ÙŠ Ø£Ø³Ø§Ø³ retrieval Ø³Ù„ÙŠÙ… Ù„Ù„Ù…Ø­ØªÙˆÙ‰ Ø§Ù„Ø¹Ø±Ø¨ÙŠ Ù‚Ø¨Ù„ Ù…Ø§ Ù†Ø¯ÙŠÙ‡ Ù„Ø£ÙŠ LLM.

**Status:** Phase 12 - learning memory live: SANAD can be taught facts, rules, corrections and feedback, recalled at query time (15,898-entry learned memory (lexical + semantic recall) across 11 branches incl. an always-on `style` layer, `docs/learning.md`). Real retrieval-only benchmarks are recorded on the audited corpus (`BAAI/bge-m3`, 23 sources / 722 chunks, 35 sources / 891 chunks, and 39 sources / 71,124 Qdrant points: Precision@5 0.2, Recall@5 1.0, p50 0.2664 s, p95 0.4707 s on CPU for the 39-source run; see `docs/benchmark_results.md`). SANAD Benchmark v1 (323-question golden set, 319-question benchmark) measures Precision@5 0.1931 and Recall@5 0.9498 over 544 chunks in an isolated Qdrant directory (p50 0.0238 s, p95 0.0252 s - isolated 544-chunk collection, not the live 71k index; see `docs/BENCHMARK_V1.md`). The corpus is SHA-256-pinned in `data/knowledge/corpus_manifest.json`; **225 tests pass**. The standalone evidence-first frontend is in `frontend/`: Ask (`/query/extractive`), Memory (`/learned`, `/feedback`) and Chat (`/chat`). The live LMS -> SANAD extractive E2E is verified on the 35-source scope (teacher login -> assignment -> `ask-sanad`; see `docs/DEV_BENCHMARKS.md` section 6); the 39-source LMS scope update is in place, and essay-grading E2E still needs the hierarchical collection and an approved LLM.
[![Tests](https://github.com/omarahameds2010-lab/sanad-rag/actions/workflows/tests.yml/badge.svg)](https://github.com/omarahameds2010-lab/sanad-rag/actions/workflows/tests.yml)
**Author:** Omar Ahmed ([GitHub](https://github.com/omarahameds2010-lab) · [LinkedIn](https://www.linkedin.com/in/omar-ase))

---

## 1. The Problem

Every mainstream embedding and retrieval stack (OpenAI `text-embedding-3`, Cohere, most open-source rerankers) is benchmarked and tuned primarily on **English** text. When you build a RAG system over Arabic content â€” educational material, legal documents, government publications â€” you run into three concrete failures:

1. **Chunking breaks words and sentence boundaries** because most chunkers assume Latin-script tokenization and don't account for Arabic diacritics (ØªØ´ÙƒÙŠÙ„) or right-to-left sentence structure.
2. **Retrieval precision drops** because embedding models trained mostly on English don't capture Arabic morphology (root-pattern system) well.
3. **Hallucination rate increases** because weak retrieval means the LLM gets poor context and starts filling gaps with invented facts.

This is a real, unsolved, and under-measured problem in the Arabic AI tooling space â€” most people building Arabic AI products right now are not measuring any of this, they're just shipping and hoping.

## 2. What This Project Actually Does

SANAD is **not** a "upload PDF â†’ chatbot" demo. It is an evaluation-first RAG system that:

- Ingests Arabic (and mixed Arabic/English) documents through a purpose-built pipeline
- Compares multiple embedding strategies head-to-head on the same Arabic corpus
- Implements Arabic-aware chunking (sentence/paragraph boundary detection that respects Arabic punctuation and diacritics)
- Builds a **golden evaluation dataset** (manually verified Arabic question/answer pairs with known source passages)
- Measures retrieval precision, recall, groundedness, hallucination rate, latency, and cost â€” **before and after** each optimization
- Reports real numbers, not claims

## 3. Architecture (MVP)

```
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚   Data Sources    â”‚  (Arabic educational / public legal text)
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Ingestion Layer          â”‚  parsing â†’ normalization (ØªØ´ÙƒÙŠÙ„ handling)
â”‚  src/ingestion/           â”‚  â†’ metadata extraction
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Arabic-Aware Chunking    â”‚  sentence-boundary aware, configurable
â”‚  src/chunking/            â”‚  overlap, size limits
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Embedding Layer          â”‚  pluggable: multilingual-e5, AraBERT-based,
â”‚  src/embeddings/          â”‚  OpenAI text-embedding-3 (comparison mode)
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Vector Store             â”‚  Qdrant (self-hosted, free) / pgvector
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Retrieval + Reranking    â”‚  hybrid search (BM25 + semantic) + reranker
â”‚  src/retrieval/           â”‚
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Generation Layer         â”‚  LLM call + structured grounding check +
â”‚                            â”‚  fallback model on failure
â””â”€â”€â”€â”€â”€â”€â”€â”€â”¬â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
         â–¼
â”Œâ”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”
â”‚  Evaluation Layer          â”‚  golden dataset â†’ precision/recall/
â”‚  src/evaluation/           â”‚  groundedness/hallucination/latency/cost
â””â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”˜
```

## 4. Evaluation Methodology

No invented benchmark numbers. Every metric below is computed against `data/golden_dataset/` and logged to `docs/benchmark_results.md`:

| Metric | What it measures | 23-source run | 39-source run | Benchmark v1 (isolated, 319 q) |
|---|---|---|---|---|
| Retrieval Precision@5 | % of retrieved chunks that are labeled relevant | 0.1875 | 0.2 | 0.1931 |
| Retrieval Recall@5 | % of labeled relevant chunks successfully retrieved | 0.9375 | 1.0 | 0.9498 |
| Groundedness | % of generated answers fully supported by retrieved context | Not measured â€” no generation in the extractive path | Not measured â€” no generation | Not measured â€” retrieval-only |
| Hallucination Rate | % of answers containing unsupported claims | N/A â€” no generated answer | N/A â€” no generated answer | N/A â€” retrieval-only |
| p50 / p95 Latency | Query embedding + retrieval time | 0.3156 / 0.6182 s | 0.2664 / 0.4707 s | 0.0238 / 0.0252 s |
| Cost per query | Tokens + embedding + infra cost | CPU-only; not measured | CPU-only; not measured | CPU-only; not measured |

The 16-question golden set has roughly one labeled relevant chunk per question, so precision@5 is bounded by the label design and recall@5 is the more informative metric. Benchmark v1 (319 questions over 18 sources) keeps that label design - the arithmetic Precision@5 ceiling is 0.2031 - and its latency is measured on the isolated 544-chunk collection, so it is not comparable to the live 71k-point latencies. Dev-only HashEmbedding numbers are kept separately in `docs/DEV_BENCHMARKS.md`; they are not retrieval-quality claims. Experiments compared **hash-dev vs bge-m3**, **baseline vs Arabic-aware vs structured chunking**, and **reranking/query-expansion on vs off**.

## 5. Tech Stack

- **Backend:** Python (FastAPI)
- **Vector DB:** Qdrant (self-hosted, Docker)
- **Embeddings:** pluggable â€” starts with open-source multilingual models to keep cost at $0 during development
- **Frontend:** React + TypeScript + Vite evidence-first product UI (`frontend/`), Arabic RTL / English LTR, same-origin `/api` proxy; the original lab views remain under Developer tools
- **Deployment:** Docker Compose locally â†’ Docker/nginx production stack; no browser-side API key

## 6. Project Status / Roadmap

- [x] Phase 1 â€” Problem discovery & project scaffolding
- [x] Phase 2 â€” Research (see `docs/research.md`): confirmed the Arabic retrieval gap in public benchmarks, added `bge-m3` to the embedding shortlist, confirmed no existing system ships a reusable evaluation harness
- [x] Phase 3 â€” Architecture finalization (see `docs/architecture.md`): locked API contract (`/health`, `/ingest`, `/query`, `/evaluate/run`, `/evaluate/report`), SQLite + Qdrant dual-store design, per-component failure strategy â€” FastAPI skeleton implemented and tested (10/10 tests passing)
- [x] Phase 4 â€” Ingestion pipeline (see `src/ingestion/pipeline.py`): `/ingest` fully wired â€” normalize â†’ Arabic-aware chunk â†’ embed â†’ Qdrant (local embedded mode for dev, Docker for production) â†’ SQLite bookkeeping. Tested end-to-end with real Arabic text (13/13 tests passing at that stage). Tests use a deterministic `HashEmbedding`; the real benchmark switches to `BAAI/bge-m3` via `EMBEDDING_MODEL`
- [x] Phase 5 â€” Retrieval + generation (see `src/retrieval/hybrid.py`, `src/generation/llm_client.py`): `/query` fully wired â€” hybrid retrieval (semantic Qdrant + BM25 keyword search, fused via Reciprocal Rank Fusion) â†’ LLM generation with a structured grounding prompt â†’ automatic fallback on primary LLM failure (tested by simulating an outage). Uses `FakeLLM` in this dev environment (no `ANTHROPIC_API_KEY`/network access) â€” switches to real `AnthropicLLM` generation automatically once the key is set. 16/16 tests passing, including a real bug found and fixed: the embedded Qdrant client needs to be a per-process singleton or concurrent calls raise a file-lock error
- [x] Phase 6 â€” Golden dataset + evaluation harness (see `data/golden_dataset/sample_golden.json`, `src/evaluation/harness.py`, `scripts/run_evaluation.py`): `/evaluate/run` fully wired â€” ingests golden source documents idempotently, scores real retrieval (not generation citations) against golden `relevant_chunk_ids`, persists every run to SQLite, and a CLI script (`scripts/run_evaluation.py`) appends real rows to `docs/benchmark_results.md` â€” **run this on your own machine with real network access for trustworthy numbers.** A dev-only smoke test in this sandbox (documented, not counted as a real result) confirmed the harness itself works: 4/4 questions, 100% recall@5. Two real bugs found and fixed during this phase: (1) evaluation was originally scoring the LLM's *cited* chunks instead of the *retrieved* chunks â€” that would have measured generation behavior, not retrieval quality; (2) SQLite tables only existed if the FastAPI app had started first â€” fixed by making the storage layer self-initializing. 19/19 tests passing (since grown to 70/70 with Phases 7â€“9). Later extended with rubric-aware single-submission evaluation (`POST /evaluate/submission`, see `src/evaluation/runtime_evaluator.py`, `src/evaluation/schemas.py`, `src/api/evaluation_runtime.py`) â€” criterion-level scoring with quoted evidence, deterministic validation/aggregation, and provenance tracking
- [x] Phase 7 â€” Optimization pass (see `src/ingestion/pipeline.py`, `src/retrieval/query_pipeline.py`, `src/retrieval/reranker.py`, `src/retrieval/query_expansion.py`, `scripts/run_evaluation.py`): pluggable chunker selection (baseline vs Arabic-aware vs hierarchical parent-child), optional cross-encoder reranking, Arabic query expansion â€” every arm selectable per-request (`chunker_type`, `enable_reranking`, `enable_query_expansion`) and comparable via `config_name` runs
- [x] Phase 8 â€” User-facing frontend (see `frontend/`): Arabic RTL / English LTR evidence-first product UI over `/query/extractive` â€” real source and branch filters, citation copy, expandable passages, source library generated from the 39-source manifest, About/limitations, and responsive states; the original ingestion/evaluation lab remains under Developer tools. Dockerized with a runtime Nginx BFF that injects the API key server-side
- [x] Phase 9 â€” Security review (see `src/security/__init__.py`, `tests/test_security.py`): API-key auth (`X-API-Key`), per-IP rate limiting, security headers, CORS, input sanitization/injection detection
- [x] Phase 10 â€” Deployment (see `Dockerfile`, `docker-compose.prod.yml`, `nginx/`, `.github/workflows/ci-cd.yml`): multi-service prod compose (nginx + api + qdrant + frontend + redis), TLS reverse proxy routing UI vs API, CI pipeline (lint â†’ security scan â†’ tests â†’ Docker build â†’ deploy)
- [x] Phase 11a â€” LMS integration surface: pure extractive retrieval (`POST /query/extractive`, no LLM, merged with scope filters, citations by construction), library branch taxonomy (`src/ingestion/branches.py`: nahw/sarf/balagha/arood/adab/lugha/quran/hadith/sira/misc) with `branch`/`source_ids` scoping on both query paths, graded-judgement fallback + forced teacher review on validation failure, SHA-256 corpus manifest (`data/knowledge/corpus_manifest.json`, `scripts/audit_corpus.py`), dev benchmarks log (`docs/DEV_BENCHMARKS.md`), and a working LMS client (`sanad-edtech: assignments/sanad.client.ts`)
- [x] Phase 11b â€” 39-source release cleanup: real benchmark row and methodology in `docs/benchmark_results.md`; Windows/Linux/macOS setup in `docs/setup.md`; frontend and licensing docs in `frontend/README.md`; live LMS extractive E2E verified on the 35-source scope, with the 39-source LMS scope update in place. Essay-grading E2E remains pending the hierarchical collection + an approved LLM.
- [x] Phase 12 â€” Learning memory (see `docs/learning.md`, `src/learning/`, `src/api/learning_runtime.py`, `scripts/teach_sanad.py`): durable SQLite memory of taught facts/rules/corrections, Arabic-aware IDF recall (normalization, stopwords, Egyptian-colloquial mapping, light stemming), feedback-driven learning, the `/learn`, `/learn/bulk`, `/learned`, `/feedback`, `/recall` and `/learning/stats` endpoints, and 1876 verified Arabic knowledge entries in `data/learning/*.json`. Learned memories feed `/query` generation context and appear in `/query/extractive` as a separate `learned_passages` field â€” they are deliberately excluded from `retrieved_chunk_ids`, so retrieval evaluation keeps measuring the document index only. Style rules taught under the reserved `style` branch are always appended to the generation context (as instructions after the evidence, never as citations), which is how SANAD's tone and behaviour are taught and edited.

## 7. Limitations (Honest, as of this stage)

- Golden dataset is currently small (student-scale) â€” statistical confidence is limited until it grows.
- Learned-memory recall fuses lexical matching with optional embedding-based semantic matching (defaults measured on a 147-pair paraphrase set: MRR 0.828, Recall@5 0.932; warm recall ~0.22 s). Distant paraphrases can still be missed, and words sharing consonants can over-match. `docs/learning.md` documents the guards and the limit.
- No fine-tuning of embedding models is planned for MVP â€” out of scope for a student budget with no GPU cluster.
- The real 39-source bge-m3 benchmark runs on CPU: p50 0.2664 s and p95 0.4707 s for query embedding + vector search on a warm index. The first BM25 query over 71k points can take roughly 10â€“13 s while the full-collection index warms. This is not millisecond-scale; a strict ms SLO needs a GPU or a smaller embedding model.
- This is not a production-scale system; see `docs/architecture_tiers.md` for MVP vs Production vs Hyperscale distinctions.

## 8. Setup

See `docs/setup.md` for full Windows/Linux/macOS instructions: Python venv, Qdrant, the audited 39-source ingest, API startup, frontend `/api` proxy, tests, benchmark reproduction, and production Docker.

The frontend has its own quick start, architecture, security, and troubleshooting notes in `frontend/README.md`.

## 9. Licensing

- **SANAD code:** MIT; see `LICENSE`.
- **OpenITI heritage texts:** CC BY-NC-SA 4.0, not public domain. Commercial use requires separate permission. The exact OpenITI commit, editions, hashes, and attribution are recorded in `docs/HERITAGE_SOURCES.md`.

Keep this distinction when redistributing the repository, the cleaned corpus, or screenshots containing retrieved heritage text.

---

*This project documents a real engineering journey: from full-stack development into AI engineering, with actual measurement, not just a demo.*
