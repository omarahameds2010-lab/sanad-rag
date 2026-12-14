# Semantic retrieval verification

Model: `BAAI/bge-m3` (1024-d), 544 chunks, 319 questions.

| Check | Result |
|---|---:|
| Chunk vector norm range | 1.000000--1.000000 |
| Query vector norm range | 1.000000--1.000000 |
| Max norm error | 0.00000012 |
| `embed` vs `embed_query` min cosine | 1.00000000 |
| Exact top-5 order matches | 319/319 |
| Exact top-5 set matches | 319/319 |
| Mean top-5 overlap | 1.0000 |

| Metric | Brute force | Stored Qdrant | Delta |
|---|---:|---:|---:|
| precision_at_5 | 0.1580 | 0.1580 | +0.0000 |
| recall_at_5 | 0.7743 | 0.7743 | +0.0000 |
| mrr_at_5 | 0.6065 | 0.6065 | +0.0000 |
