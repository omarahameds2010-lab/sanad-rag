# Lexical overlap analysis

Question-to-gold-chunk token Jaccard quartiles.

| Arm | Quartile | N | P@5 | R@5 | MRR@5 |
|---|---|---:|---:|---:|---:|
| bm25_only | Q1 low overlap | 81 | 0.1753 | 0.8765 | 0.6374 |
| bm25_only | Q2 | 88 | 0.2023 | 1.0000 | 0.8583 |
| bm25_only | Q3 | 71 | 0.2085 | 0.9859 | 0.8756 |
| bm25_only | Q4 high overlap | 79 | 0.2000 | 1.0000 | 0.9810 |
| semantic_only | Q1 low overlap | 81 | 0.1333 | 0.6667 | 0.4344 |
| semantic_only | Q2 | 88 | 0.1545 | 0.7614 | 0.6140 |
| semantic_only | Q3 | 71 | 0.1718 | 0.8028 | 0.6556 |
| semantic_only | Q4 high overlap | 79 | 0.1747 | 0.8734 | 0.7304 |
| rrf_1_1 | Q1 low overlap | 81 | 0.1728 | 0.8642 | 0.6442 |
| rrf_1_1 | Q2 | 88 | 0.1955 | 0.9659 | 0.7746 |
| rrf_1_1 | Q3 | 71 | 0.2056 | 0.9718 | 0.8171 |
| rrf_1_1 | Q4 high overlap | 79 | 0.2000 | 1.0000 | 0.8913 |
| rrf_1_2 | Q1 low overlap | 81 | 0.1679 | 0.8395 | 0.6502 |
| rrf_1_2 | Q2 | 88 | 0.2023 | 1.0000 | 0.8064 |
| rrf_1_2 | Q3 | 71 | 0.2085 | 0.9859 | 0.8397 |
| rrf_1_2 | Q4 high overlap | 79 | 0.2000 | 1.0000 | 0.9378 |
