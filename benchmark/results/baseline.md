# SANAD-Bench v1 evaluation (benchmark/baseline_predictions.jsonl)

Predictions: `benchmark/baseline_predictions.jsonl`  
Benchmark: `benchmark/sanad_benchmark_v1.jsonl`  
k = 5

## Overall

| Split | N | Precision@k | Recall@k | Hit@k | MRR@k |
|---|---:|---:|---:|---:|---:|
| all | 319 | 0.1931 | 0.9498 | 0.9498 | 0.7799 |
| dev | 61 | 0.2098 | 0.9672 | 0.9672 | 0.8413 |
| test | 258 | 0.1891 | 0.9457 | 0.9457 | 0.7654 |

## Branch

| Group | N | Precision@k | Recall@k | Hit@k | MRR@k |
|---|---:|---:|---:|---:|---:|
| adab | 13 | 0.2000 | 1.0000 | 1.0000 | 0.8077 |
| arood | 43 | 0.1953 | 0.9767 | 0.9767 | 0.7310 |
| balagha | 64 | 0.1781 | 0.8750 | 0.8750 | 0.7107 |
| lugha | 61 | 0.2000 | 0.9344 | 0.9344 | 0.7934 |
| nahw | 55 | 0.1891 | 0.9455 | 0.9455 | 0.7376 |
| quran | 19 | 0.2000 | 1.0000 | 1.0000 | 0.8018 |
| sarf | 44 | 0.2000 | 1.0000 | 1.0000 | 0.8712 |
| sira | 20 | 0.2000 | 1.0000 | 1.0000 | 0.9417 |

## Question type

| Group | N | Precision@k | Recall@k | Hit@k | MRR@k |
|---|---:|---:|---:|---:|---:|
| classification | 4 | 0.2000 | 1.0000 | 1.0000 | 1.0000 |
| comparison | 3 | 0.2000 | 1.0000 | 1.0000 | 0.8333 |
| correction | 4 | 0.2000 | 1.0000 | 1.0000 | 0.6875 |
| extraction | 6 | 0.2000 | 1.0000 | 1.0000 | 0.9167 |
| factual | 240 | 0.1917 | 0.9375 | 0.9375 | 0.7662 |
| i'rab | 18 | 0.1889 | 0.9444 | 0.9444 | 0.6269 |
| other | 23 | 0.2000 | 1.0000 | 1.0000 | 0.8986 |
| reasoning | 15 | 0.2000 | 1.0000 | 1.0000 | 0.8467 |
| transformation | 6 | 0.2000 | 1.0000 | 1.0000 | 0.9167 |

## Source type

| Group | N | Precision@k | Recall@k | Hit@k | MRR@k |
|---|---:|---:|---:|---:|---:|
| curated | 192 | 0.1885 | 0.9323 | 0.9323 | 0.7453 |
| generated | 127 | 0.2000 | 0.9764 | 0.9764 | 0.8322 |
