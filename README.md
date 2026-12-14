# SANAD (سند) · Arabic-First RAG Evaluation Platform

> **سند**: الأساس اللي بترتكز عليه — بالظبط زي ما المشروع ده بيبني أساس retrieval سليم للمحتوى العربي قبل ما نديه لأي LLM.

**Evaluation-first retrieval for Arabic** — hybrid search over a SHA-256-pinned Arabic corpus, with measured precision/recall/latency instead of claims.

[![Tests](https://img.shields.io/badge/tests-225%20passing-brightgreen)](https://github.com/omarahameds2010-lab/sanad-rag)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white)](Dockerfile)

**Author:** Omar Ahmed ([GitHub](https://github.com/omarahameds2010-lab) · [LinkedIn](https://www.linkedin.com/in/omar-ase))

---

## Why

Every mainstream embedding and retrieval stack (OpenAI `text-embedding-3`, Cohere, most open-source rerankers) is benchmarked and tuned primarily on **English**. Building RAG over Arabic content hits three concrete failures:

1. **Chunking breaks words and sentence boundaries** — most chunkers assume Latin-script tokenization and ignore Arabic diacritics (تشكيل) and right-to-left structure.
2. **Retrieval precision drops** — models trained mostly on English capture Arabic morphology (root-pattern system) poorly.
3. **Hallucination rises** — weak retrieval gives the LLM poor context, and it fills the gaps with invented facts.

This is real, unsolved and under-measured in the Arabic AI tooling space. SANAD doesn't just ship a chatbot — it measures the retrieval layer underneath it.

## Architecture

```mermaid
flowchart LR
    S["Arabic sources<br/>39 sources · SHA-256 pinned"] --> I["Ingestion<br/>normalization · diacritics · metadata"]
    I --> C["Arabic-aware chunking<br/>sentence boundaries · overlap"]
    C --> E["Embeddings<br/>BAAI/bge-m3 · 1024 dims"]
    E --> Q["Qdrant<br/>71,124 points"]
    U["User query"] --> R["Hybrid retrieval<br/>semantic + BM25 · RRF"]
    Q --> R
    R --> X["Extractive answer<br/>citations by construction"]
    R --> G["Generation / Chat<br/>LLM + grounding check"]
    M["Learned memory<br/>SQLite · 15,898 entries"] --> G
    R --> V["Evaluation<br/>P@5 · R@5 · latency"]
    G --> V
```

| Component | What it does | Where |
|---|---|---|
| Ingestion | Manifest-gated parsing, Arabic normalization, metadata extraction | `src/ingestion/` |
| Chunking | Sentence-boundary aware, configurable size and overlap | `src/chunking/` |
| Embeddings | Pluggable: `BAAI/bge-m3` for benchmarks, deterministic `hash-dev` stub for tests | `src/embeddings/` |
| Vector store | Qdrant (Docker server in production, embedded mode for dev) | `docker-compose.prod.yml` |
| Retrieval | Hybrid semantic + BM25 fused with RRF, optional reranker and query expansion | `src/retrieval/` |
| Generation | LLM client with a structured grounding prompt and fallback on failure | `src/generation/` |
| Evaluation | Golden-set harness: precision, recall, latency; Benchmark v1 runner | `src/evaluation/` |
| Learning memory | Durable SQLite memory with Arabic lexical + semantic recall | `src/learning/` |
| API | FastAPI service with API-key auth, rate limiting, security headers | `src/api/` |
| Frontend | Arabic RTL / English LTR evidence-first UI (React + TypeScript + Vite) | `frontend/` |

## Measured Results

All retrieval rows are real `BAAI/bge-m3` runs against Qdrant, retrieval-only, top-k=5. Full methodology and run IDs: [`docs/benchmark_results.md`](docs/benchmark_results.md).

| Run | Corpus | N | Precision@5 | Recall@5 | p50 (s) | p95 (s) |
|---|---|---|---|---|---|---|
| 23-source audited corpus | 722 chunks | 16 | 0.1875 | 0.9375 | 0.3156 | 0.6182 |
| 39-source heritage wave | 71,124 points | 16 | 0.2 | 1.0 | 0.2664 | 0.4707 |
| Benchmark v1 | 544 chunks (isolated) | 319 | 0.1931 | 0.9498 | 0.0238 | 0.0252 |

The golden set labels roughly one relevant chunk per question, so Precision@5 is bounded by the label design and Recall@5 is the more informative metric. Benchmark v1 runs on an isolated 544-chunk collection, so its latency is not comparable to the live 71k-point index. Dev-only `HashEmbedding` numbers live in [`docs/DEV_BENCHMARKS.md`](docs/DEV_BENCHMARKS.md) and are not retrieval-quality claims.

### SANAD-Bench v1.0

A public, evidence-annotated Arabic retrieval benchmark: **319 questions**, **18 ingested sources** (15 with labeled questions), **544 chunks**, verbatim evidence, exact chunk labels, a validator, a dependency-free evaluator, and baseline predictions.

| Split | N | P@5 | R@5 | MRR@5 |
|---|---:|---:|---:|---:|
| all | 319 | 0.1931 | 0.9498 | 0.7799 |
| dev (pre-v1) | 61 | 0.2098 | 0.9672 | 0.8413 |
| test (held out) | 258 | 0.1891 | 0.9457 | 0.7654 |

The honest result is not "hybrid wins." On this lexical educational set, **BM25-only is stronger** (R@5 0.9655, MRR 0.8365), **the `BAAI/bge-reranker-base` reranker hurts** (R@5 0.9075), and **fixed-size chunking breaks strict full-evidence remapping for 52/319 questions (16.3%)**. That strict count is a label-integrity cost, not proof that answers are unavailable: a relaxed answer-preservation criterion (answer sentence or 80% of evidence-token occurrences) keeps an answer-bearing chunk for all 319 questions in every arm. The paper reports these negative findings, the question-term coverage analysis, bootstrap intervals, and the known label defects.

- Dataset card and quick start: [`benchmark/README.md`](benchmark/README.md)
- Paper draft: [`docs/PAPER_DRAFT.md`](docs/PAPER_DRAFT.md)
- LaTeX source: [`paper/main.tex`](paper/main.tex)
- Release notes: [`docs/RELEASE_v1.0.md`](docs/RELEASE_v1.0.md)
- Field-study protocol (not run): [`field_study/README.md`](field_study/README.md)

### Learned Memory

| Property | Value |
|---|---|
| Memory bank | 15,898 entries |
| Branches | 11 (incl. an always-on `style` layer) |
| Semantic recall | on (`bge-m3`) |
| Recall@5 | 0.932 |
| MRR | 0.828 |
| Warm semantic recall | 0.22 s |
| Test suite | 225 tests passing |

Recall is measured on 147 paraphrase pairs; details and the full arm table are in [`docs/learning.md`](docs/learning.md).

## Quick Start

```bash
git clone https://github.com/omarahameds2010-lab/sanad-rag.git
cd sanad-rag
docker compose up -d qdrant
```

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

Set `QDRANT_URL=http://localhost:6333`, `EMBEDDING_MODEL=bge-m3` and `SANAD_API_KEYS` in `.env`. API docs: <http://127.0.0.1:8000/docs>. Full ingest, frontend, test and Docker instructions: [`docs/setup.md`](docs/setup.md).

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | API, Qdrant and SQLite health |
| POST | `/ingest` | Ingest and index documents |
| POST | `/query` | Hybrid retrieval + LLM generation |
| POST | `/query/extractive` | Retrieval-only answer with citations (no LLM) |
| POST | `/evaluate/run` | Run the golden-set evaluation |
| GET | `/evaluate/report` | Persisted evaluation report |
| POST | `/evaluate/submission` | Rubric-aware single-submission grading |
| GET | `/evaluate/health` | Evaluation service health |
| POST | `/chat` | Multi-tenant chat |
| POST | `/learn`, `/learn/bulk` | Teach facts, rules and corrections |
| GET/DELETE | `/learned`, `/learned/{id}` | List, read and delete memories |
| POST/GET | `/feedback` | Record and read feedback |
| POST | `/recall` | Recall learned memories |
| GET | `/learning/stats` | Memory statistics |

The first six are defined in `src/api/main.py`; the rest are mounted routers (`src/api/evaluation_runtime.py`, `learning_runtime.py`, `chat_runtime.py`). Protected endpoints require `X-API-Key` when `SANAD_API_KEYS` is set.

## Docs

| Document | Contents |
|---|---|
| [`docs/setup.md`](docs/setup.md) | Windows/Linux/macOS setup, ingest, API, frontend, tests, Docker |
| [`docs/architecture.md`](docs/architecture.md) | Architecture decisions and API contract |
| [`docs/architecture_tiers.md`](docs/architecture_tiers.md) | MVP vs Production vs Hyperscale |
| [`docs/research.md`](docs/research.md) | Arabic embeddings and existing RAG systems research |
| [`benchmark/README.md`](benchmark/README.md) | Public SANAD-Bench v1 dataset card and evaluator |
| [`docs/PAPER_DRAFT.md`](docs/PAPER_DRAFT.md) | English paper draft with measured results |
| [`paper/main.tex`](paper/main.tex) | LaTeX source, generated tables and figures |
| [`docs/RELEASE_v1.0.md`](docs/RELEASE_v1.0.md) | v1.0 release notes and known issues |
| [`CHANGELOG.md`](CHANGELOG.md) | Version history |
| [`field_study/README.md`](field_study/README.md) | Classroom protocol and instruments (no data yet) |
| [`docs/benchmark_results.md`](docs/benchmark_results.md) | Every measured retrieval run with run IDs |
| [`docs/BENCHMARK_V1.md`](docs/BENCHMARK_V1.md) | Benchmark v1 method and reproduction |
| [`docs/DEV_BENCHMARKS.md`](docs/DEV_BENCHMARKS.md) | Dev-only plumbing benchmarks (not quality claims) |
| [`docs/learning.md`](docs/learning.md) | Learned memory, recall defaults and limits |
| [`docs/multi_tenant_chat.md`](docs/multi_tenant_chat.md) | `POST /chat` design |
| [`docs/bulk_ingestion.md`](docs/bulk_ingestion.md) | Bulk ingestion |
| [`docs/HERITAGE_SOURCES.md`](docs/HERITAGE_SOURCES.md) | Heritage editions, hashes and licensing |
| [`docs/SHOWCASE.md`](docs/SHOWCASE.md) | Project showcase |

## Roadmap

<details>
<summary>All phases (1–12) — completed</summary>

- [x] **Phases 1–2** — Problem discovery, scaffolding and research ([`docs/research.md`](docs/research.md))
- [x] **Phase 3** — Architecture and API contract ([`docs/architecture.md`](docs/architecture.md))
- [x] **Phase 4** — Ingestion pipeline: normalize → Arabic-aware chunk → embed → Qdrant → SQLite
- [x] **Phase 5** — Hybrid retrieval (RRF) + LLM generation with fallback
- [x] **Phase 6** — Golden dataset and evaluation harness
- [x] **Phase 7** — Optimization pass: pluggable chunkers, reranker, Arabic query expansion
- [x] **Phase 8** — Evidence-first frontend with a server-side API-key proxy
- [x] **Phase 9** — Security review: auth, rate limiting, headers, input sanitization
- [x] **Phase 10** — Deployment: multi-service Docker stack and CI pipeline
- [x] **Phase 11a/11b** — LMS integration surface and 39-source release cleanup
- [x] **Phase 12** — Learning memory: teachable facts, rules, corrections and feedback

</details>

## Limitations

- Golden sets are small (16-question legacy set, 61-question dev split, 319-question Benchmark v1) — statistical confidence is limited until they grow.
- Benchmark v1 is lexical and factual-heavy: 240/319 questions are factual, and BM25 beats the hybrid and semantic-only retrievers on this set. That is a property of the benchmark, not evidence that semantic retrieval is useless for Arabic.
- The 39-source benchmark runs on CPU: p50 0.2664 s, p95 0.4707 s for query embedding + vector search on a warm index. The first BM25 query over 71k points can take roughly 10–13 s while the index warms; a strict millisecond SLO needs a GPU or a smaller embedding model.
- Learned-memory recall is measured on one run on one machine, with paraphrases authored by the same model that runs the evaluation. Distant paraphrases can still be missed, and words sharing consonants can over-match.
- No fine-tuning of embedding models is planned for the MVP — out of scope for a student budget with no GPU cluster.
- This is not a production-scale system; see [`docs/architecture_tiers.md`](docs/architecture_tiers.md) for the MVP vs Production vs Hyperscale distinctions.

## Licensing

- **SANAD code:** MIT; see [`LICENSE`](LICENSE).
- **SANAD-Bench v1 annotations:** CC BY 4.0; see [`benchmark/README.md`](benchmark/README.md). The JSONL includes short verbatim evidence excerpts for label verification; full source texts are not redistributed and remain under their own terms.
- **OpenITI heritage texts:** CC BY-NC-SA 4.0, not public domain. Commercial use requires separate permission. Editions, commit, hashes and attribution are recorded in [`docs/HERITAGE_SOURCES.md`](docs/HERITAGE_SOURCES.md).

Keep this distinction when redistributing the repository, the cleaned corpus, or screenshots containing retrieved heritage text.

---

*An engineering journey from full-stack development into AI engineering: real measurement, not just a demo.*
