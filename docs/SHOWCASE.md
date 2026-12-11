# SANAD — Showcase

> Arabic-first retrieval that answers with evidence, measured before it is claimed.

## The problem
Mainstream RAG stacks are benchmarked on English. Over Arabic content they break in three documented ways: chunking cuts words and Arabic sentence boundaries, retrieval precision drops on Arabic morphology, and weak context increases hallucination. SANAD exists to measure and fix exactly that.

## What SANAD is
A FastAPI RAG service over an audited Arabic corpus (39 sources, 71k+ vector points, `bge-m3` 1024d) with:
- Arabic-aware chunking (sentence, hierarchical parent-child, structured heritage),
- hybrid retrieval (semantic + BM25 fused with RRF), optional reranking and Arabic query expansion,
- a durable learned memory (SQLite) with Arabic lexical + optional semantic recall,
- extractive, grounded and rubric-based answer paths, multi-tenant scoped,
- an evidence-first React frontend and a full Docker deployment.

## Numbers that are real
All measured on this repository's golden set; method recorded next to each result in `docs/benchmark_results.md`.

| Measurement | Result |
|---|---|
| Golden evaluation set | 323 questions with verbatim evidence per question (319 in the Benchmark v1 set + 4 harness smoke questions) |
| Benchmark v1 (isolated, 319 q) | Precision@5 0.1931 · Recall@5 0.9498 · p50 0.0238s · p95 0.0252s |
| Live 71k-point collection (61 q) | Precision@5 0.1902 · Recall@5 0.8689 · p50 0.234s · p95 0.382s |
| RRF weighting 1:2 vs 1:1 | Precision@5 0.1902 → 0.1934 · Recall@5 0.8689 → 0.8852 |
| Chunk size 1000 vs 800 (isolated) | Precision@5 0.2131 → 0.2164 · Recall@5 0.9836 → 0.9754 |
| Automated tests | 198 passing |
| Learned memory | 15,898+ entries embedded for semantic recall |

Small gains are reported as measured effects on a single set, not as broad evidence. Benchmark v1 details and reproduction steps: `docs/BENCHMARK_V1.md`.

## Engineering decisions worth reading
- **Evaluation-first**: the harness scores real retrieval against golden `relevant_chunk_ids`; no invented benchmark numbers.
- **Two stores on purpose**: Qdrant for vectors, SQLite for bookkeeping and learned memory.
- **No silent model substitution**: the model name is stored with every run.
- **Honest failure strategy**: primary LLM falls back; learning recall falls back to lexical; missing evidence is stated.
- **Tenant isolation**: memory and feedback are scoped, never shared across tenants.

## Known limits
- The golden set (323) is larger but still one Arabic-language corpus; strong statistical claims need more domains.
- Precision@5 is bounded by single-chunk labels (arithmetic ceiling 0.2031 on Benchmark v1).
- Benchmark v1 latency is measured on an isolated 544-chunk collection, not the live 71k-point index.
- Generated knowledge/exam banks are machine-generated and need human review.
- This is not a production-scale deployment; see `docs/architecture_tiers.md`.

## Links
- GitHub: https://github.com/omarahameds2010-lab/sanad-rag
- LinkedIn: https://www.linkedin.com/in/omar-ase
