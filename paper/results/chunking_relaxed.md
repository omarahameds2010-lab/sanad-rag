# Chunking preservation: strict vs relaxed

The strict criterion requires the full evidence string in one chunk.
The relaxed criterion accepts an answer-bearing sentence or at least
80% of the evidence's normalized token occurrences. See the JSON file for the exact definitions.

| Arm | Chunks | Strict preserved | Answer sentence | 80% evidence | Relaxed |
|---|---:|---:|---:|---:|---:|
| arabic_800 | 544 | 319/319 | 319/319 | 319/319 | 319/319 |
| baseline_800 | 592 | 267/319 | 319/319 | 319/319 | 319/319 |
| arabic_1000 | 429 | 314/319 | 319/319 | 318/319 | 319/319 |
