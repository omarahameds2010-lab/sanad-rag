# SANAD-Bench: Measuring Arabic Retrieval Before Claiming RAG Quality

**An evidence-annotated educational benchmark, a reproducible harness, and the limits of lexical overlap**

**Authors:** Omar Ahmed Samir¹; Maha Gaber Ahmed Mahmoud²  
**Affiliations:** ¹SANAD (independent project), Giza, Egypt; ²Department of Electronic Engineering and Communication Technology, Modern Academy for Engineering and Technology, Mokattam, Cairo, Egypt  
**Contact:** freeayten81@gmail.com (M. G. A. Mahmoud)  
**Repository:** https://github.com/omarahameds2010-lab/sanad-rag  
**Version:** 1.0 draft — 2026-12-13  
**Status:** pre-submission draft. Field-study numbers are not collected and are marked `[TODO]`. Every retrieval number below is traceable to a stored result file; no claim should be read as peer-reviewed.

---

## Abstract

Retrieval-augmented generation (RAG) for Arabic is often evaluated with English-centric assumptions, small ad-hoc question sets, or generation outputs that hide retrieval failures. We present **SANAD-Bench v1**, an evidence-annotated Arabic retrieval benchmark built from an audited educational corpus: 319 questions over 18 ingested source documents (544 chunks at the frozen configuration), with reference answers, verbatim evidence passages, exact chunk labels, deterministic label verification, and a public evaluation script. We also report a controlled empirical study on this frozen collection. The canonical hybrid run (`bge-m3` embeddings + BM25, reciprocal rank fusion with equal weights, top-5) obtains **Precision@5 0.1931, Recall@5 0.9498, MRR@5 0.7799** on all 319 questions, and **Recall@5 0.9457, MRR@5 0.7654** on a 258-question held-out split. Three findings complicate the usual RAG narrative. First, **BM25 alone is stronger than the hybrid and semantic-only retrievers** on this benchmark (Recall@5 0.9655, MRR@5 0.8365); the MRR gain over equal-weight RRF is +5.7 points (95% bootstrap CI +2.3 to +9.0), while the recall gain is not distinguishable from zero. Second, a cross-encoder reranker **hurts** every metric (Recall@5 −4.2 points, 95% CI −7.8 to −0.8). Third, fixed-size chunking destroys the labeled evidence for **52/319 questions (16.3%)**, whereas the Arabic sentence-aware chunker preserves all 319 labels. A lexical-overlap analysis shows that BM25 is strongest or tied in all four overlap quartiles, which we interpret as a property of this question set, not as evidence that semantic retrieval is useless for Arabic. We release the benchmark, baseline predictions, validator, evaluator, and reproduction scripts, and we state the limitations of the current labels and the not-yet-run classroom study.

**Keywords:** Arabic NLP, retrieval-augmented generation, retrieval evaluation, benchmark, evidence attribution, educational technology.

---

## 1. Introduction

Arabic RAG systems are usually demonstrated with a handful of questions and a fluent answer. That demonstration cannot tell us whether the retriever found the passage that supports the answer, whether a different passage would have been equally valid, or whether the system would survive a change in chunk size. The gap matters for education: a teacher needs a traceable passage, not only a plausible sentence.

This paper starts from a simple position: **measure the retriever before claiming the system**. We build a frozen benchmark from an Arabic educational corpus, make every label executable, and then use the benchmark to test design choices that are often asserted rather than measured: hybrid fusion, reranking, chunk size, and Arabic-aware chunking.

The paper makes four contributions:

1. **SANAD-Bench v1.** 319 Arabic questions with reference answers, verbatim evidence, exact chunk IDs, and a deterministic label-verification path. The public package adds provenance fields, a methodological `dev`/`test` split (61/258), a JSON schema, a validator, a standalone evaluator, and baseline predictions.
2. **A controlled retrieval study.** On one frozen 544-chunk collection we compare BM25-only, semantic-only, four RRF weightings, and a cross-encoder reranker. We report negative results, including a reranker that reduces every metric.
3. **A chunking and evidence-preservation analysis.** We remap labels from the stored evidence under a fixed-size baseline and a 1000-character Arabic configuration, and we report both retrieval quality and how many questions lose their evidence entirely.
4. **A reproducible system and a field-study protocol.** The repository contains the end-to-end service, the evaluation harness, a one-command reproduction script, and a pre-specified classroom protocol with consent and analysis templates. The field study has **not** been run; we do not report classroom effects.

The headline is deliberately modest. SANAD-Bench v1 is small, single-domain, and model-assisted. Its value is that it makes failure visible: label ceilings, lexical shortcuts, chunk-boundary losses, and reranker harm are all measurable on the same frozen set.

---

## 2. Related work

**RAG and retrieval.** Retrieval-augmented generation combines a retriever with a generator (Lewis et al., 2020). Dense retrieval (Karpukhin et al., 2020) and sentence embeddings (Reimers & Gurevych, 2019) are common choices, while BM25 remains a strong sparse baseline (Robertson & Zaragoza, 2009). Hybrid systems often fuse rankings with reciprocal rank fusion (Cormack et al., 2009) or rerank with a cross-encoder (Nogueira & Cho, 2019). Our results are a reminder that these components are not universally additive: on a lexical educational benchmark, the dense half and the reranker can lower measured quality.

**Retrieval evaluation.** BEIR (Thakur et al., 2021), MTEB (Muennighoff et al., 2023), KILT (Petroni et al., 2021), and TyDi QA (Clark et al., 2020) established broad, multilingual evaluation. RAGAS (Es et al., 2023) and ARES (Saad-Falcon et al., 2024) evaluate generation pipelines, but they do not replace a retrieval benchmark with exact labels. Our benchmark is smaller and narrower than these resources; it is designed for reproducible, evidence-level Arabic retrieval in one educational domain, not for leaderboard coverage.

**Arabic resources.** Arabic has a rich NLP toolkit tradition (Habash, 2010), including AraBERT (Antoun et al., 2020), CAMeL Tools (Obeid et al., 2020), and Farasa (Abdelali et al., 2016). ArabicMMLU (Koto et al., 2024) measures knowledge-heavy multiple-choice understanding. ArabicMTEB (Bhatia et al., 2025) covers eight embedding tasks over 94 datasets. Recent Arabic RAG studies compare embedding and generation models (Mahboub et al., 2024; Al-Rasheed et al., 2025) and analyze pipeline components (Alsubhi et al., 2025). SANAD-Bench differs in unit of evaluation: each question has a verbatim evidence passage and an exact chunk label, and the labels can be recomputed after re-chunking. That makes chunk-boundary loss measurable rather than hidden in an aggregate.

**Why a new benchmark if ArabicMTEB exists?** ArabicMTEB is broader, but broad coverage is not the same as a reproducible classroom-level evidence set. Our questions are drawn from the actual curriculum sources SANAD serves; the labels are tied to the ingestion configuration; and the package includes the exact baseline predictions. The contribution is traceability and negative findings, not coverage.

---

## 3. The SANAD system

SANAD is a FastAPI service with a React evidence-first frontend, Qdrant vector search, BM25 keyword search, a SQLite learned-memory layer, and a citation guard. The retrieval path studied here is deliberately simple:

```
Arabic normalization
  -> sentence-aware chunking (benchmark: 800 chars, 1-sentence overlap)
  -> bge-m3 embeddings (1024-d, normalized) + BM25
  -> weighted reciprocal rank fusion (RRF, k=60)
  -> optional cross-encoder reranking
  -> top-5 passages with source metadata
  -> generation with a citation guard
```

**Normalization.** Diacritics and tatweel are stripped for retrieval; alef/ya/ta-marbuta variants are unified in a copy used for matching, while the display text is preserved for citation. The same normalization is applied to documents and queries. This is an Arabic-specific design choice, and Section 6.4 shows why chunking and normalization must be evaluated together rather than assumed.

**Chunking.** The Arabic chunker splits on sentence boundaries and packs sentences up to a character budget. The fixed-size baseline cuts at a character count without sentence awareness. Both produce chunk IDs of the form `{source_id}::{index}`; the index therefore changes meaning when the chunker changes, which is why labels must be remapped from evidence.

**Retrieval.** Semantic search uses cosine similarity in Qdrant. BM25 is rebuilt from the collection payloads and cached per collection. RRF fuses the top-10 candidates from each retriever; the code default is semantic:keyword = 1:1, while one earlier 61-question evaluation adopted 1:2 for that run. The benchmark in this paper is the **1:1 canonical run**; the 1:2 result is reported as an ablation, not silently substituted.

**Generation and citation.** The generator receives retrieved passages and is instructed to cite them. A citation guard checks whether cited source IDs and quoted spans occur in the retrieved context. Generation quality is out of scope for this paper; we measure retrieval only, because a fluent answer cannot repair a missing passage.

**Learned memory.** SANAD also stores teacher-approved facts and corrections in SQLite and recalls them with a lexical/semantic matcher. The memory evaluation is separate from this benchmark (147 question→memory pairs; MRR 0.828, Recall@5 0.932 on the memory set). We do not mix memory hits with corpus retrieval in the numbers below.

![Figure 1: SANAD retrieval path](../paper/figures/fig_pipeline.svg)

*Figure 1. The retrieval path evaluated in this paper. Generation, learned memory, and the frontend are out of scope for the benchmark numbers.*

---

## 4. SANAD-Bench v1

### 4.1 Corpus

The benchmark uses 18 source documents from the SANAD educational corpus. At the frozen Arabic chunker configuration (800 characters, one-sentence overlap) they produce **544 chunks** and **409,142 characters**. Fifteen sources are referenced by at least one question; three sources (`alfiyya_study_v1`, `diwan_selections_v1`, `duaa_quran_bank_v1`) are ingested as distractors but have no labeled question. This is intentional: the retriever must choose among all 544 chunks.

| Property | Value |
|---|---:|
| Questions | 319 |
| Ingested source documents | 18 |
| Sources with ≥1 labeled question | 15 |
| Characters | 409,142 |
| Chunks at Arabic 800 / 1-sentence overlap | 544 |
| Questions with >1 labeled chunk | 5 |
| `dev` questions (pre-v1, used for earlier tuning) | 61 |
| `test` questions (v1 additions, held out from those choices) | 258 |

The corpus is educational Arabic: grammar, morphology, rhetoric, prosody, literature, Quranic vocabulary, hadith, and prophetic biography. It is not a general web corpus. That is a feature for the classroom use case and a limitation for claims about Arabic retrieval in general.

### 4.2 Questions and labels

Each row contains:

- `question`: the Arabic question;
- `reference_answer`: a short reference answer;
- `evidence`: one or more verbatim passages quoted from the source;
- `relevant_chunk_ids`: exact `{source_id}::{index}` labels;
- provenance fields added for the public package: `source_question_id`, `source_id`, `branch`, `question_type`, `source_type`, `split`.

The v1 additions were built from a curated specification that stores a source locator and evidence sentence range. A deterministic builder re-chunks the sources, slices the evidence verbatim, and locates every chunk that contains it. If the evidence occurs in several chunks (sentence overlap), all are recorded. The build refuses to guess: a question whose evidence cannot be located is an error, not a silent label.

The public package is validated by re-chunking the 18 sources and checking that every evidence passage is a verbatim substring of a referenced chunk. The current package passes 319/319 rows with zero evidence failures. The validator also warns about one exact duplicate question text, discussed in Section 8.

### 4.3 Splits

The 61 pre-v1 questions were used in earlier chunking and RRF experiments (Runs 4–5 in the project log). The 258 Benchmark v1 additions were created after those choices and were not used to select the embedding model, the chunk size, or the fusion weights. We therefore publish a **methodological split**:

- `dev` = 61 pre-v1 questions (tuning history; report separately);
- `test` = 258 v1 additions (held out from those choices);
- `all` = 319, the canonical benchmark number.

This is not a random split and not a guarantee of unseen-topic generalization. It is a traceable boundary between the questions that influenced earlier design and the questions that did not.

### 4.4 Label granularity and the Precision@5 ceiling

For 314 of 319 questions, the label is a single chunk. With top-5 retrieval, the maximum possible Precision@5 is therefore bounded near **0.2031**, even for a perfect retriever. The canonical run's P@5 0.1931 is close to that ceiling. We report P@5 because it is familiar, but we treat **Recall@5, MRR@5, and Hit@5** as the informative metrics. A high P@5 is not evidence of a precise retriever when there is only one relevant chunk per question.

---

## 5. Experimental setup

| Item | Setting |
|---|---|
| Embedding | `BAAI/bge-m3`, 1024-d, normalized, no query/passage prefix |
| Vector store | Qdrant 1.20.0, isolated embedded directory per arm |
| Keyword | BM25 rebuilt from the collection payloads |
| Fusion | Weighted RRF, k=60, top-10 candidates per retriever, cut to top-5 |
| Reranker | `BAAI/bge-reranker-base` cross-encoder, top-10 → top-5 |
| Metrics | Precision@5, Recall@5, MRR@5, Hit@5, evidence-containment@5 |
| Hardware | Windows 11 Pro (10.0.26300), AMD Ryzen 7 5700 (8C/16T), 15.8 GB RAM, CPU-only |
| Isolation | Every arm gets a fresh temporary Qdrant directory; the live Docker collection is never touched |
| Warm-up | One query before timing |

**Arms.** (i) BM25-only; (ii) semantic-only; (iii) RRF 1:1 (canonical); (iv) RRF 1:2; (v) RRF 2:1; (vi) RRF 1:3; (vii) RRF 1:1 + reranker. All arms use the same 544 chunks, the same stored labels, and the same 319 questions. RRF 1:2 and 1:3 are reported because the project had previously adopted 1:2 on a 61-question set; the paper does not retroactively change the canonical 1:1 run.

**Chunking arms.** (i) Arabic 800 (canonical, stored labels, 544 chunks); (ii) fixed-size baseline 800 (592 chunks, labels remapped from evidence); (iii) Arabic 1000 (429 chunks, labels remapped). Remapping failures are reported rather than silently dropped. For quality comparisons we use the **matched subset** where both arms have labels.

**Statistics.** We report descriptive metrics and paired bootstrap 95% percentile intervals over questions (10,000 resamples, seed 20261213) for selected differences. These intervals describe stability on this fixed question set; they are not a claim about new corpora.

---

## 6. Results

### 6.1 Canonical benchmark

The canonical run reproduces the stored Benchmark v1 result exactly: **P@5 0.1931, R@5 0.9498, MRR@5 0.7799, Hit@5 0.9498** over 319 questions. The stored run reports p50 23.8 ms and p95 25.2 ms for retrieval-only latency. A later rerun on the same machine, with background load, measured p50 26.9 ms and p95 31.2 ms while producing identical quality; we report the canonical latency and note the rerun in the reproduction log.

| Split | N | P@5 | R@5 | MRR@5 | Hit@5 | Zero-hit |
|---|---:|---:|---:|---:|---:|---:|
| All | 319 | 0.1931 | 0.9498 | 0.7799 | 0.9498 | 16 |
| Dev (pre-v1) | 61 | 0.2098 | 0.9672 | 0.8413 | 0.9672 | 2 |
| Test (v1 held out) | 258 | 0.1891 | 0.9457 | 0.7654 | 0.9457 | 14 |

The held-out split is 2.2 recall points lower than the dev split and 7.6 points lower in MRR. The gap is small but in the expected direction: the dev questions had influenced earlier design. We report the held-out numbers alongside the canonical all-319 number rather than choosing the more flattering one.

### 6.2 Retrieval ablations: BM25 is the strongest single retriever

| Arm | P@5 | R@5 | MRR@5 | Hit@5 | Zero-hit |
|---|---:|---:|---:|---:|---:|
| BM25-only | **0.1962** | **0.9655** | **0.8365** | **0.9655** | **11** |
| RRF 1:3 | 0.1944 | 0.9561 | 0.8102 | 0.9561 | 14 |
| RRF 1:2 | 0.1944 | 0.9561 | 0.8067 | 0.9561 | 14 |
| RRF 1:1 (canonical) | 0.1931 | 0.9498 | 0.7799 | 0.9498 | 16 |
| RRF 1:1 + reranker | 0.1843 | 0.9075 | 0.7328 | 0.9091 | 29 |
| RRF 2:1 | 0.1699 | 0.8339 | 0.7167 | 0.8339 | 53 |
| Semantic-only | 0.1580 | 0.7743 | 0.6065 | 0.7743 | 72 |

Three observations:

1. **BM25-only is best on every metric.** The MRR gain over RRF 1:1 is +5.7 points (95% CI +2.3 to +9.0); the Recall@5 gain is +1.6 points but the CI crosses zero (−0.9 to +4.4). We therefore say BM25 improves early ranking on this benchmark, not that it universally improves recall.
2. **Semantic-only is much weaker.** It misses 72/319 questions at top-5. Adding the semantic ranking to BM25 with equal weights lowers Recall@5 from 0.9655 to 0.9498. This is not because `bge-m3` is a weak model in general; it is because this question set rewards exact term matching, and the semantic ranker can displace the exact match.
3. **The reranker is harmful.** It reduces Recall@5 by 4.2 points (95% CI −7.8 to −0.8), MRR by 4.7 points, and P@5 by 0.9 points. A cross-encoder trained for general relevance does not automatically improve a narrow educational retrieval task.

RRF 1:2 and 1:3 recover most of the hybrid loss: Recall@5 0.9561, MRR 0.8067–0.8102. RRF 1:2 improves MRR over 1:1 by +2.7 points (95% CI +0.4 to +5.0), but still trails BM25-only. If a semantic component is required for other queries, 1:2 is a better default than 1:1 on this set; it is not evidence that fusion beats BM25.

![Figure 2: Retrieval ablations](../paper/figures/fig_ablations.svg)

*Figure 2. Retrieval ablations. BM25-only leads on Recall@5 and MRR@5; the cross-encoder reranker (right of the canonical bar) reduces every metric.*

### 6.3 Lexical overlap explains the ranking, and exposes a benchmark limit

We compute the token Jaccard overlap between each normalized question and its labeled chunk, split the 319 questions into quartiles, and evaluate each arm per quartile.

| Arm | Q1 low overlap (n=81) | Q2 (n=88) | Q3 (n=71) | Q4 high overlap (n=79) |
|---|---:|---:|---:|---:|
| BM25-only R@5 | 0.8765 | 1.0000 | 0.9859 | 1.0000 |
| RRF 1:1 R@5 | 0.8642 | 0.9659 | 0.9718 | 1.0000 |
| Semantic-only R@5 | 0.6667 | 0.7614 | 0.8028 | 0.8734 |

BM25 leads in the lower three quartiles and ties at 1.0000 in the highest; it is never worse than the hybrid. That is a strong signal that the benchmark itself is lexical: the questions often reuse the terms of the answer. It would be wrong to conclude "Arabic retrieval does not need semantics." The correct conclusion is narrower and more useful: **on this benchmark, a semantic component is not justified by the measured numbers, and the benchmark needs paraphrase, dialect, and low-overlap questions before semantics can be evaluated fairly.**

This is the main validity issue in the current dataset. We keep the result visible instead of hiding it behind a hybrid-only report.

![Figure 3: Recall by lexical overlap](../paper/figures/fig_lexical_overlap.svg)

*Figure 3. Recall@5 by question–chunk lexical-overlap quartile. BM25 is strongest or tied in every quartile; the gap is not a simple high-overlap artifact.*

### 6.4 Chunking and evidence preservation

Chunk IDs are tied to a chunking configuration, so changing the chunker requires re-deriving labels from the stored evidence. The remap is strict: if the evidence is not contained in any new chunk, the question is a failure, not a guess.

| Arm | Chunks | Questions with remapped labels | Remap failures | Evidence preserved |
|---|---:|---:|---:|---:|
| Arabic 800 (canonical) | 544 | 319 | 0 | 100% |
| Fixed-size baseline 800 | 592 | 267 | 52 | 83.7% |
| Arabic 1000 | 429 | 314 | 5 | 98.4% |

Fixed-size chunking destroys the labeled evidence for **52/319 questions (16.3%)**. The failure is not a retrieval score; it is a data-processing failure. A system that uses fixed-size chunks cannot retrieve a passage that no longer exists as a chunk. This is the strongest argument in the paper for Arabic sentence-aware chunking, and it is independent of the embedding model.

On the matched 267 questions, the comparison is mixed:

| Arm (matched 267) | P@5 | R@5 | MRR@5 | Zero-hit |
|---|---:|---:|---:|---:|
| Arabic 800 | 0.1955 | **0.9700** | **0.8055** | 8 |
| Fixed-size 800 | **0.1993** | 0.9625 | 0.7514 | 10 |

Arabic chunking improves Recall@5 by 0.75 points (95% CI −1.87 to +3.37) and MRR by 5.4 points (95% CI +1.82 to +9.07); precision is slightly lower (−0.37 points, CI −1.05 to +0.30). The MRR gain is the clearest retrieval benefit; the recall gain is not distinguishable from zero on 267 questions. The larger, non-statistical benefit is that Arabic chunking preserves 52 more questions.

For 1000-character Arabic chunks, on the matched 314 questions:

| Arm (matched 314) | P@5 | R@5 | MRR@5 | Zero-hit |
|---|---:|---:|---:|---:|
| Arabic 800 | 0.1930 | 0.9490 | **0.7804** | 16 |
| Arabic 1000 | **0.2013** | **0.9602** | 0.7530 | 12 |

Larger chunks improve P@5 (+0.83 points, 95% CI +0.19 to +1.53) and R@5 (+1.11 points, CI −1.27 to +3.50) but reduce MRR (−2.73 points, CI −6.35 to +0.84). The effect is a trade-off, not a free win. We keep 800 as the frozen default because the benchmark labels are defined there and because MRR (early rank) matters for a citation-first interface. A production system could choose 1000 if recall is more important than early rank, but it must re-label and re-evaluate.

![Figure 4: Chunking comparison](../paper/figures/fig_chunking.svg)

*Figure 4. Chunking and evidence preservation. Fixed-size 800 loses the evidence for 52/319 questions before retrieval; on the matched subset, Arabic 800 has higher recall and MRR.*

### 6.5 Where the errors are

The canonical RRF 1:1 run has 16 zero-hit questions (5.0%); BM25-only has 11 (3.4%). The distribution is not uniform:

| Branch | N | R@5 (RRF 1:1) | Zero-hit |
|---|---:|---:|---:|
| Balagha (rhetoric) | 64 | 0.8750 | 8 |
| Lugha (lexicology) | 61 | 0.9344 | 4 |
| Nahw (grammar) | 55 | 0.9455 | 3 |
| Arood (prosody) | 43 | 0.9767 | 1 |
| Sarf (morphology) | 44 | 1.0000 | 0 |
| Quran | 19 | 1.0000 | 0 |
| Sira | 20 | 1.0000 | 0 |
| Adab (literature) | 13 | 1.0000 | 0 |

Rhetoric is the weakest branch. Its questions ask for definitions and distinctions (`ما التشبيه البليغ؟`, `ما الفرق بين الطباق والمقابلة؟`) that recur across several chunks and sources; the retriever returns a related definition from a generated exam bank instead of the labeled curated chunk. BM25-only fixes most of the rhetoric misses (8 → 1) but has four prosody misses overall, three of which RRF 1:1 did not have. The failure modes are therefore **branch-dependent**, not a single "Arabic is hard" story.

Question-type breakdown is also skewed: 240/319 questions (75.2%) are classified as factual `ما/ماذا/من/كم/...` questions. Factual R@5 is 0.9375 with 15 of the 16 zero-hit questions; i'rab is 0.9444 with the remaining miss, and every other type is 1.0. The largest non-factual group is only 23 questions. The benchmark is dominated by short factual prompts, another reason not to generalize to open-ended Arabic QA.

![Figure 5: Recall by branch](../paper/figures/fig_branch.svg)

*Figure 5. Recall@5 by branch for the canonical RRF 1:1 run. Rhetoric is the weakest branch; morphology and Quran vocabulary are at ceiling.*

Source type matters descriptively: generated sources (`gen_*` and `exam_bank_*`) account for 127 questions and 407/544 chunks (74.8%), and their questions have R@5 0.9764 and MRR 0.8322, versus R@5 0.9323 and MRR 0.7453 for curated sources (192 questions). Generated exam material is easier to retrieve; a plausible explanation is that the question and answer share surface terms. It also acts as a distractor for curated questions. We report the split rather than pooling it away.

### 6.6 Error examples

| Question | Gold evidence (abridged) | What the retriever returned | Reading |
|---|---|---|---|
| `ما نوعا الإيجاز؟` | `الإيجاز نوعان: إيجاز قصر ... وإيجاز حذف ...` (`balagha_deep_v1::3`) | Other balagha/exam chunks with the same terms | Competing definitions; exact answer chunk is not ranked top-5 |
| `كم عدد التفعيلات العروضية؟ اذكرها.` | A ten-item list (`arood_qawafi_v1::0`) | A neighboring prosody chunk and unrelated chunks | List answer in a long chunk; BM25 fails to rank the list chunk |
| `ما النحت؟` | `والنحت أخذ كلمة من كلمتين ...` (`fiqh_lugha_v1::0`) | Generated vocabulary-bank entries | Lexical distractor competition |
| `ما إعراب الضمير المنفصل إياك؟` | General pronoun rule (`gen_fixed_irab_v1::2`) | A Quranic example chunk containing `إياك` | Correct-looking example, wrong label granularity |

These examples motivate two future fixes: (i) allow **evidence-equivalent** labels when the same answer appears in multiple chunks, and (ii) add a **paraphrase/dialect** subset so semantic retrieval has a fair test. We do not retroactively change v1 labels; changing labels after seeing results would invalidate the benchmark.

### 6.7 Label audit and known defects

We ran an explicit audit before packaging:

- **One exact duplicate question text** appears at `q042` and `q141` (`ما سر جمال الكناية؟`). The two rows point to different source chunks with near-identical answers. Both are kept, and the validator warns about them. A retriever that returns the other valid chunk is penalized by the current label. This affects 2/319 rows (0.6%) and is a label-granularity issue, not a retrieval failure.
- **Evidence-containment@5 equals Hit@5 in every arm.** In this run, no top-5 result contained the stored evidence without also being the labeled chunk. That is reassuring for label completeness on this set, but it does not prove that every valid answer chunk is labeled.
- **Five questions have more than one labeled chunk.** The other 314 have a single label, which bounds Precision@5 and makes recall the more meaningful metric.
- **The corpus contains three unreferenced distractor sources** and five generated sources. The public package reports both counts; we do not describe the benchmark as "18 sources of questions."

---

## 7. Discussion

### 7.1 What the numbers support

The canonical system is a strong **recall-oriented** retriever on this benchmark: 94.98% of questions have a labeled chunk in the top 5, and 90.9% even after a reranker that was not helpful. The held-out split is close to the dev split (94.57% vs 96.72%), which is a modest but real sign that the result is not entirely a tuning artifact.

The numbers do **not** support three common claims:

- **"Hybrid always beats BM25."** On this set, BM25-only is stronger. Fusion helps only when the semantic ranking contributes useful candidates; here it often displaces exact matches.
- **"A reranker improves RAG."** The cross-encoder reduced every metric. Rerankers are not free; they need in-domain validation.
- **"Larger chunks improve retrieval."** 1000-character chunks improved recall and precision but reduced MRR. The right choice depends on whether the interface prioritizes finding any supporting passage or ranking the best one first.

### 7.2 Why the benchmark is lexical, and why that is useful

The lexical-overlap analysis is the most important diagnostic in the paper. It shows that the benchmark's questions often share terms with the answer, so a sparse retriever has an advantage. That is not a bug in the retriever; it is a property of the data. Educational exam questions frequently reuse the term being defined. A benchmark built from such questions will reward exact matching.

The honest response is not to remove BM25 or to hide the result. It is to **add the missing conditions**: paraphrased questions, dialectal questions, questions whose answer uses a synonym, and questions that require combining two passages. Until those exist, semantic retrieval's value on Arabic educational content is unmeasured, not disproven. We state this as a limitation and a concrete next step.

### 7.3 Chunking is a data-integrity issue

The 16.3% evidence loss under fixed-size chunking is larger than most retrieval improvements reported in RAG papers. It is also invisible if one only measures end-to-end answer fluency. This is the strongest practical lesson: **evaluate the chunker with the same rigor as the retriever**. A chunk boundary that cuts a definition in half can make a question unanswerable regardless of the embedding model.

### 7.4 Implications for the classroom

For a teacher, the useful unit is not "the model answered" but "the model showed a passage that supports the answer." SANAD's citation guard makes that check explicit. The benchmark's branch breakdown suggests where to be careful: rhetoric and lexicology questions are more likely to retrieve a related but not labeled passage; morphology and Quran vocabulary are easier. The field study (Section 9) is designed to test whether teachers and students actually use the citation, not just whether they like the interface. That study has not been run.

---

## 8. Limitations and validity

1. **Small, single-domain benchmark.** 319 questions, 18 sources, 544 chunks, one educational corpus. No claim about Arabic retrieval in general.
2. **Model-assisted construction.** The v1 questions were built from a curated specification and verified deterministically against the corpus, but they were not independently authored and reviewed by a panel of Arabic teachers. A human expert review is `[TODO: obtain before submission]`.
3. **Lexical bias.** 75.2% factual questions and strong question–answer term overlap favor BM25. The lexical-overlap analysis makes this visible; it does not remove it.
4. **Label granularity.** 314/319 questions have one labeled chunk; P@5 is bounded near 0.2031. One duplicate question points to two different valid chunks. Evidence-equivalent answers are not fully enumerated.
5. **Generated sources.** 127 questions and 74.8% of chunks come from generated exam/vocabulary material. Generated questions are easier (R@5 0.9764 vs 0.9323), and generated chunks can distract curated questions. The benchmark is not a pure human-authored corpus.
6. **No generation evaluation.** We measure retrieval, not answer correctness, faithfulness, or hallucination. A retrieved passage is necessary but not sufficient for a good answer.
7. **Latency scope.** The 23.8/25.2 ms numbers are retrieval-only on a 544-chunk isolated collection. They are not comparable to the live 71k-point index or to end-to-end generation latency.
8. **No significance claims for most comparisons.** The bootstrap intervals are reported for selected differences; the study is underpowered for small effects, and multiple comparisons are not corrected.
9. **Field study not run.** No teacher or student data. The classroom effect is unknown. The protocol is a template, not a result.
10. **Licensing.** The benchmark annotations are released under CC BY 4.0; source texts are not redistributed. Some source provenance is documented in the repository `NOTICE`; a legal review for commercial use is `[TODO]`.

---

## 9. Ethics and data governance

The benchmark contains educational questions and short evidence passages. It contains **no personal data**: the validator rejects emails, phone-like sequences, and URLs, and the task sheets in the field-study protocol use participant codes rather than names. The corpus includes Quranic verses, classical Arabic poetry, and prophetic biography; these are sensitive in context, and the system should not generate religious rulings. The current benchmark evaluates retrieval of educational passages, not fatwa-style generation.

The field study involves minors. The protocol requires school approval, guardian consent, student assent, data minimisation, encrypted storage, a withdrawal window, a named adult supervisor, and a named safeguarding contact. It forbids collecting grades, national IDs, phone numbers, addresses, or private social-media handles. The study has not been approved or run; every approval field is a `[TODO]`.

The repository's heritage texts derived from OpenITI are **CC BY-NC-SA 4.0**, not public domain. They are not part of the 18-source benchmark, but they are part of the live corpus. The `NOTICE` file records the license and the attribution. Commercial use requires separate permission or replacement with public-domain editions.

---

## 10. Reproducibility

The public package contains:

- `benchmark/sanad_benchmark_v1.jsonl` — 319 rows with provenance fields;
- `benchmark/schema.json` — JSON schema;
- `benchmark/stats.json` — counts, branches, question types, source types;
- `benchmark/source_manifest.json` — 18 sources with SHA-256, branch, and whether they have labeled questions;
- `benchmark/baseline_predictions.jsonl` — the canonical top-5 predictions;
- `benchmark/validate.py` — schema, statistics, PII, and optional corpus verification;
- `benchmark/evaluate.py` — standalone P@5/R@5/MRR/Hit, overall and by split/branch/type;
- `benchmark/results/baseline.{json,md}` — the reference evaluation;
- `scripts/run_benchmark_v1.py` — isolated canonical run;
- `scripts/run_benchmark_v1_analysis.py` — ablations and chunking arms;
- `scripts/analyze_benchmark_results.py` — paper tables;
- `scripts/analyze_lexical_overlap.py` — quartile analysis;
- `scripts/bootstrap_benchmark.py` — paired bootstrap intervals;
- `scripts/write_error_analysis.py` — manual zero-hit audit;
- `scripts/reproduce_v1.py` — one-command orchestration (tests, benchmark, tables).

The canonical run is:
```bash
HF_HUB_OFFLINE=1 EMBEDDING_MODEL=bge-m3 \
  .venv/Scripts/python.exe scripts/run_benchmark_v1.py --append-doc
```
The public baseline can be scored without the repository's model stack:
```bash
python benchmark/evaluate.py
```
The expected output is P@5 0.1931, R@5 0.9498, MRR@5 0.7799 on all 319 rows.

**What is not reproduced:** the live 71k-point corpus, the Gemini generation path, the frontend, and the field study. The benchmark is deliberately isolated so that a reader without Docker or an API key can reproduce the retrieval numbers.

---

## 11. Conclusion

SANAD-Bench v1 is a small, traceable Arabic retrieval benchmark and a set of measurements that complicate the standard RAG story. The canonical hybrid system retrieves a labeled passage in the top 5 for 94.98% of questions, but BM25 alone does better on this lexical educational set, a general-purpose reranker makes things worse, and fixed-size chunking silently destroys the evidence for one in six questions. These are not marketing results. They are the kind of results a teacher, a reviewer, and a student can check.

The next step is not a larger claim. It is a better benchmark: paraphrase and dialect questions, evidence-equivalent labels, independent teacher review, and the pre-specified classroom study. Until then, the honest statement is: **SANAD retrieves evidence well on its own educational corpus, and we know several specific ways that claim is limited.**

---

## Appendix A — Error examples and branch counts

The 16 canonical zero-hit questions are concentrated in rhetoric (8), lexicology (4), grammar (3), and prosody (1). BM25-only reduces the total to 11 but shifts the distribution: prosody (4), lexicology (3), grammar (2), literature (1), rhetoric (1). The shift is a useful warning: a component that fixes one branch can break another. The full per-question list is in `paper/results/benchmark_v1_summary.json`; the manual audit of all 27 arm-level misses (23 unique questions) is in `paper/results/error_analysis.md`.

## Appendix B — Field-study protocol (not run)

The protocol in `field_study/` specifies 5 teachers and 100 students, a within-participant baseline/SANAD comparison on the same topic, a 0–2 correctness rubric, time on task, citation verification, confidence, usefulness/trust, SUS, and teacher interviews. The analysis plan fixes the primary outcome, missing-data rules, paired tests, effect sizes, inter-rater kappa, and a negative-case file **before** data collection. Every result field is a `[TODO]` until the study is approved and run. We do not report estimated classroom effects.

## Appendix C — Data and license statement

The benchmark annotations are released under **CC BY 4.0**. The source texts are not redistributed with the benchmark; they remain in the repository under their own terms. OpenITI-derived heritage texts are **CC BY-NC-SA 4.0** and are not part of the 18-source benchmark. The code is MIT-licensed. See `NOTICE`, `LICENSE`, and `benchmark/source_manifest.json`.

---

## References

References are in `paper/references.bib`. Key sources:

- Lewis et al. (2020), Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks.
- Karpukhin et al. (2020), Dense Passage Retrieval for Open-Domain Question Answering.
- Robertson & Zaragoza (2009), The Probabilistic Relevance Framework: BM25 and Beyond.
- Cormack et al. (2009), Reciprocal Rank Fusion.
- Thakur et al. (2021), BEIR.
- Muennighoff et al. (2023), MTEB.
- Chen et al. (2024), BGE M3-Embedding.
- Es et al. (2023), RAGAS; Saad-Falcon et al. (2024), ARES.
- Clark et al. (2020), TyDi QA.
- Koto et al. (2024), ArabicMMLU.
- Bhatia et al. (2025), Swan and ArabicMTEB.
- Mahboub et al. (2024), semantic search for Arabic RAG.
- Alsubhi et al. (2025), optimizing Arabic RAG pipelines.
- Al-Rasheed et al. (2025), evaluating Arabic lexical RAG pipelines.
- Habash (2010); Antoun et al. (2020); Obeid et al. (2020); Abdelali et al. (2016).
- Petroni et al. (2021), KILT; Gao et al. (2023), RAG survey; Nogueira & Cho (2019); Reimers & Gurevych (2019); Devlin et al. (2019).
