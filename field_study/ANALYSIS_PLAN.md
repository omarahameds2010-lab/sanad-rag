# Field study analysis plan (pre-registered before data collection)

This file exists so the analysis cannot be chosen after seeing the results.
It is a template: fill the bracketed choices before recruitment and do not
change them mid-study without documenting the change and the reason.

## 1. Hypotheses

- **H1:** Students score higher on the 0–2 rubric with SANAD than with their
  usual method, on the same topic and difficulty.
- **H2:** Students spend less time on the SANAD task than on the baseline task.
- **H3:** A higher proportion of SANAD answers include a citation that supports
  the claim.
- **H4:** Teachers rate usefulness ≥ 4/5 and trust ≥ 4/5 on average.
- **H5 (exploratory):** Errors cluster by question type (especially open
  interpretation in balagha) rather than uniformly across the benchmark.

H2 is directional, but a null or negative result is reportable. The study is
underpowered for small effects; report confidence intervals and effect sizes,
not only p-values.

## 2. Primary and secondary outcomes

| Role | Outcome | Metric |
|---|---|---|
| Primary | Answer correctness | Mean rubric score (0–2) and % fully correct |
| Secondary | Time on task | Minutes from start to submission |
| Secondary | Citation verification | % opened; % supporting |
| Secondary | Confidence | Mean 1–5 |
| Secondary | Teacher usefulness/trust | Mean scale score |
| Exploratory | Usability | SUS 0–100 |
| Exploratory | Workload | Mean 1–5 on 3 items |
| Exploratory | Failure modes | Thematic categories |

## 3. Sample and missing data

- Planned: 5 teachers, 100 students, 2 tasks each.
- Report the flow: approached → consented → assented → completed → analysed.
- Do not impute the primary outcome. Report the number of missing tasks and
  run a complete-case analysis. If >10% is missing, report a sensitivity
  analysis with the worst-case assignment and label it as such.
- Exclude a task only if the student did not consent, the system failed, or the
  answer sheet is blank. Document every exclusion.

## 4. Statistical analysis

- Describe distributions (median, IQR) before choosing a test.
- Paired comparison: Wilcoxon signed-rank test (primary) and paired t-test as
  a sensitivity check. Report the median difference, 95% CI (bootstrap,
  10,000 resamples) and rank-biserial or Cohen's *d* effect size.
- Binary outcomes (citation opened/supporting): McNemar's test; report
  discordant pairs.
- Survey scales: mean, SD, Cronbach's alpha. With n=5 teachers, do not run
  inferential tests on teacher-level scales; report descriptives and quotes.
- Inter-rater reliability: Cohen's kappa on the 20% double-scored sample.
  Interpret <0.40 as poor, 0.40–0.59 fair, 0.60–0.74 good, ≥0.75 excellent.
- Subgroups: grade, teacher, question type, source type. Label n<10 as
  exploratory; do not claim significance.
- Multiple comparisons: the primary outcome is one test. For secondary
  outcomes, report unadjusted p-values with a clear "exploratory" label, or
  apply Holm correction and say so.

## 5. Qualitative analysis

- Transcribe interviews verbatim; remove names, schools and identifying
  details.
- Two coders independently code 20% of transcripts, then meet.
- Use reflexive thematic analysis: familiarisation → codes → candidate themes
  → review → define → report.
- Keep a negative-case file: answers that were wrong, unsafe, or over-trusted.
- Member-check the themes with teachers before publication.

## 6. Reporting template

Every field result must include:

1. N analysed and N missing.
2. The exact task and condition order.
3. The statistic, 95% CI, effect size and test name.
4. A plain-language interpretation that does not exceed the design.
5. At least one negative or ambiguous finding.

## 7. Stop rules

- Stop a session if a student is distressed, if the tool returns unsafe
  content, or if the school contact asks to stop.
- Stop recruitment if consent is incomplete.
- Do not continue a task if the network or device failure prevents a fair
  comparison; record it as a technical failure.

## 8. Analysis code skeleton

The analysis will be a Python script (`field_study/analyze_field_study.py`,
added only after data collection) that reads de-identified CSV files and
writes:

- `results/descriptives.csv`
- `results/paired_tests.csv`
- `results/kappa.txt`
- `results/themes.md`

The script must refuse to run if any column looks like a name, phone number,
email address or national ID. A synthetic example file will be committed so
the code is testable without real data.

## 9. Deviations log

| Date | Planned | Actual | Reason | Approved by |
|---|---|---|---|---|
| | | | | |
