# Question-term coverage analysis

Coverage is the fraction of content tokens in the normalized question
that occur in the labeled chunk. Groups are equal-sized and sorted by
coverage (ties by question ID).

| Arm | Group | N | P@5 | R@5 | MRR@5 |
|---|---|---:|---:|---:|---:|
| bm25_only | Q1 low coverage | 79 | 0.1797 | 0.8734 | 0.6553 |
| bm25_only | Q2 | 80 | 0.2025 | 0.9875 | 0.8385 |
| bm25_only | Q3 | 80 | 0.2025 | 1.0000 | 0.9098 |
| bm25_only | Q4 high coverage | 80 | 0.2000 | 1.0000 | 0.9400 |
| semantic_only | Q1 low coverage | 79 | 0.1392 | 0.6709 | 0.4846 |
| semantic_only | Q2 | 80 | 0.1625 | 0.7875 | 0.6221 |
| semantic_only | Q3 | 80 | 0.1575 | 0.7750 | 0.6065 |
| semantic_only | Q4 high coverage | 80 | 0.1725 | 0.8625 | 0.7112 |
| rrf_1_1 | Q1 low coverage | 79 | 0.1797 | 0.8734 | 0.6730 |
| rrf_1_1 | Q2 | 80 | 0.2000 | 0.9750 | 0.7856 |
| rrf_1_1 | Q3 | 80 | 0.1950 | 0.9625 | 0.7873 |
| rrf_1_1 | Q4 high coverage | 80 | 0.1975 | 0.9875 | 0.8723 |
| rrf_1_2 | Q1 low coverage | 79 | 0.1797 | 0.8734 | 0.6633 |
| rrf_1_2 | Q2 | 80 | 0.2025 | 0.9875 | 0.8004 |
| rrf_1_2 | Q3 | 80 | 0.1950 | 0.9625 | 0.8483 |
| rrf_1_2 | Q4 high coverage | 80 | 0.2000 | 1.0000 | 0.9129 |

Low-coverage tail (<= 0.25, n=13):

| Arm | R@5 | MRR@5 |
|---|---:|---:|
| bm25_only | 0.3846 | 0.2179 |
| semantic_only | 0.6923 | 0.4551 |
| rrf_1_1 | 0.6923 | 0.4936 |
| rrf_1_2 | 0.5385 | 0.2910 |

## Jaccard reference (legacy diagnostic)

| Arm | Group | N | R@5 | MRR@5 |
|---|---|---:|---:|---:|
| bm25_only | Q1 low overlap | 79 | 0.8734 | 0.6314 |
| bm25_only | Q2 | 80 | 1.0000 | 0.8271 |
| bm25_only | Q3 | 80 | 0.9875 | 0.9223 |
| bm25_only | Q4 high overlap | 80 | 1.0000 | 0.9625 |
| semantic_only | Q1 low overlap | 79 | 0.6203 | 0.4175 |
| semantic_only | Q2 | 80 | 0.7625 | 0.6119 |
| semantic_only | Q3 | 80 | 0.8250 | 0.6504 |
| semantic_only | Q4 high overlap | 80 | 0.8875 | 0.7437 |
| rrf_1_1 | Q1 low overlap | 79 | 0.8608 | 0.6224 |
| rrf_1_1 | Q2 | 80 | 0.9500 | 0.7769 |
| rrf_1_1 | Q3 | 80 | 1.0000 | 0.8173 |
| rrf_1_1 | Q4 high overlap | 80 | 0.9875 | 0.9010 |
| rrf_1_2 | Q1 low overlap | 79 | 0.8354 | 0.6365 |
| rrf_1_2 | Q2 | 80 | 1.0000 | 0.7800 |
| rrf_1_2 | Q3 | 80 | 0.9875 | 0.8644 |
| rrf_1_2 | Q4 high overlap | 80 | 1.0000 | 0.9437 |
