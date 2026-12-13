# SANAD Field Study Protocol (v1.0, template)

**Status:** protocol and instruments only. No teacher or student data has been
collected yet. Every result field below is a placeholder until the study is
run with approved consent.

**Investigator:** Omar Ahmed Samir (SANAD, independent; secondary-school
student).
**Supervising adult:** `[TODO: name, role, affiliation, contact]` — required for
every school session and for all consent communication.
**Study title:** Evidence-first Arabic retrieval in lower-secondary language
education: a mixed-methods field study of SANAD.
**Version:** 1.0 — 2026-12-13
**Ethics review:** `[TODO: insert school approval / local ethics committee
reference before recruitment]`

> This is a template for school and ethics review. It is not a claim that the
> study has been approved or completed. Do not recruit participants until the
> school, guardians, and (where required) a local ethics committee approve the
> final version.

## 1. Research questions

- **RQ1 (effectiveness):** Does using SANAD change the correctness of
  students' answers to Arabic language questions compared with their usual
  method (textbook/search/teacher answer key)?
- **RQ2 (efficiency):** Does SANAD reduce time on task and increase the rate at
  which students verify a citation against the source?
- **RQ3 (trust and workload):** Do teachers and students report that answers
  are useful, traceable and trustworthy, and what workload does preparing a
  SANAD-backed lesson add?
- **RQ4 (failure modes):** Which question types, sources and user behaviours
  produce unhelpful or wrong answers in real classroom use?

The study is deliberately small. It is designed to produce an honest
classroom-level signal and a list of failure modes, not a population-level
effect estimate.

## 2. Design

A mixed-methods, within-participant pre/post design with a concurrent
qualitative component.

| Element | Plan |
|---|---|
| Duration | 2 school weeks (pilot), 4 weeks if the school prefers |
| Teachers | 5 (Arabic language / literature) |
| Students | 100 (lower-secondary, ages 12–15, subject to school approval) |
| Conditions | Baseline task, then SANAD-assisted task, same topic and difficulty |
| Counterbalancing | Half the classes do the baseline first, half do the SANAD task first, to reduce order effects |
| Data | Task answers, timings, citation checks, surveys, short interviews |
| Analysis | Paired comparisons + descriptive statistics + thematic analysis |

### Inclusion and exclusion

- Teachers: currently teaching Arabic language or literature to at least one
  participating class; willing to attend a 60-minute onboarding session.
- Students: enrolled in a participating class; guardian consent and student
  assent on file; able to read Arabic at grade level.
- Excluded: students without consent; any task that would reveal a real
  student's grade, national ID, phone number or home address.

## 3. Procedure

### Week 0 — Setup and consent

1. School approval and, if required, ethics approval.
2. Guardian consent forms and student assent forms distributed; no data
   collected before all forms are returned.
3. Teachers attend a 60-minute onboarding session: study goals, tasks, how to
   verify a citation, how to report a wrong answer, and how to withdraw.
4. Baseline survey (teachers) and a 5-minute practice task (students).

### Week 1 — Baseline and SANAD sessions

Each class completes two tasks on the same topic:

- **Baseline:** usual method (textbook, class notes, search, or asking the
  teacher). No SANAD.
- **SANAD:** the same task with access to the SANAD interface. Students are
  told that every answer must be checked against the cited passage.

For each task we record: start/end time, answer text, whether the student
opened a cited passage, whether the quoted passage supports the answer, and
the student's confidence (1–5).

### Week 2 — Surveys, interviews and teacher review

- Student post-task survey (5 minutes).
- Teacher post-study survey (10 minutes) and a 20-minute semi-structured
  interview.
- Two independent raters score a random 20% sample of answers with the rubric
  in Appendix A; disagreements are resolved by discussion.

## 4. Measures

| Construct | Instrument | Unit |
|---|---|---|
| Answer correctness | 0–2 rubric (Appendix A), two raters | mean score, % fully correct |
| Citation verification | Did the student open a citation? Does the cited passage support the claim? | % of answers |
| Time on task | Start/end timestamp per task | minutes |
| Confidence | Single item, 1–5 | mean |
| Perceived usefulness | 6 Likert items (1–5) | mean |
| Trust | 5 Likert items (1–5) | mean |
| Workload | 3 items adapted from NASA-TLX (mental demand, effort, frustration) | mean |
| Usability | System Usability Scale (SUS, 10 items) | 0–100 |
| Failure modes | Open text + observed errors | thematic categories |

All Likert instruments are in `questionnaires.md` (teacher sections A/B,
student section C, observation section D, scoring section E).

## 5. Data management and privacy

- Collect the **minimum** data: a random participant code, not a name, on all
  task sheets. The linking key is stored separately by the investigator.
- No national ID, phone number, home address, email, gradebook export or
  private social-media handle is collected.
- Audio is not recorded by default. If an interview is recorded, separate
  verbal consent is required and the file is deleted after transcription.
- Raw data live in an encrypted folder on the investigator's machine; only the
  investigator and the named school contact can access them.
- Quotes used in papers, slides or GitHub are anonymised and used only with
  the signed permission in `TESTIMONIAL_TEMPLATE.md`.
- Data are retained for `[TODO: retention period, e.g. 12 months]` and then
  deleted. Participants can withdraw up to `[TODO: withdrawal deadline]`;
  after that, aggregated results cannot be separated.

## 6. Analysis plan

- **Correctness:** paired comparison (Wilcoxon signed-rank if not normal;
  paired t-test if normal), report median/mean difference, 95% CI and effect
  size. Report the number of missing tasks.
- **Time and citation checks:** same paired approach; report distributions,
  not only means.
- **Surveys:** descriptive statistics and Cronbach's alpha for multi-item
  scales; no over-interpretation with n=5 teachers.
- **Inter-rater reliability:** Cohen's kappa on the 20% double-scored sample.
- **Qualitative:** reflexive thematic analysis; two coders; disagreements
  discussed; report negative cases, not only positive quotes.
- **Subgroups:** by grade, teacher and question type. Label any subgroup with
  n < 10 as exploratory.

All analysis code and de-identified data will be published only if the school
and guardians permit it. Otherwise, the paper reports aggregate statistics and
the code is published with synthetic example data.

## 7. Ethics and safeguarding

- Participation is voluntary; neither students nor teachers lose any grade,
  service or benefit by declining.
- A student who is uncomfortable can stop at any time without explanation.
- The study does not collect real exam answers, grades or behavioural data.
- Questions about family, religion or politics are out of scope.
- The investigator does not contact minors outside the school channel.
- A named teacher/school contact is present for every session.
- Because the investigator is a secondary-school student, a named adult
  supervisor approved by the school must also be present, receive consent
  questions, and handle any safeguarding disclosure.
- If a student discloses harm, the school's safeguarding procedure applies;
  the investigator does not investigate.

## 8. Limitations to state in advance

- Small convenience sample, one school and one country; no population claim.
- Novelty and attention effects cannot be fully separated from SANAD's effect.
- The baseline condition is heterogeneous (textbook/search/teacher).
- Tasks are researcher-designed; they may not match every classroom goal.
- The study measures short-term performance, not learning over a term.
- The system's retrieval benchmark is separate; a good retrieval score does
  not guarantee a good classroom outcome.

## 9. Timeline

| Week | Activity | Output |
|---|---|---|
| -4 | School approval, ethics review, instrument translation review | signed approvals |
| -2 | Guardian consent + student assent | consent log |
| 0 | Teacher onboarding | training notes |
| 1 | Baseline and SANAD tasks | task sheets, timings |
| 2 | Surveys and interviews | survey + interview notes |
| 3 | Scoring, kappa, analysis | analysis notebook |
| 4 | Member check with teachers | corrections |
| 5 | Write-up | field-study section |

## 10. Results placeholders

| Measure | Baseline | SANAD | Difference | N | Status |
|---|---|---|---|---|---|
| Mean correctness (0–2) | `[TODO]` | `[TODO]` | `[TODO]` | `[TODO]` | not collected |
| % fully correct | `[TODO]` | `[TODO]` | `[TODO]` | `[TODO]` | not collected |
| Median time on task (min) | `[TODO]` | `[TODO]` | `[TODO]` | `[TODO]` | not collected |
| Citation opened (%) | `[TODO]` | `[TODO]` | `[TODO]` | `[TODO]` | not collected |
| Citation supported claim (%) | `[TODO]` | `[TODO]` | `[TODO]` | `[TODO]` | not collected |
| Confidence (1–5) | `[TODO]` | `[TODO]` | `[TODO]` | `[TODO]` | not collected |
| Teacher SUS (0–100) | — | `[TODO]` | — | `[TODO]` | not collected |
| Inter-rater kappa | — | `[TODO]` | — | `[TODO]` | not collected |

**Do not fill these with estimates.** A missing number is more credible than a
number that was not measured.

## Appendix A — Answer rubric (0–2)

| Score | Criterion |
|---|---|
| 0 | Wrong, unsupported, or answers a different question. |
| 1 | Partly correct: right idea but missing a condition, example or citation; or correct claim with no usable evidence. |
| 2 | Correct and complete for the grade level, with a cited passage that supports the claim. |

For grammar (`إعراب`) items, correctness of the case/role is required before
the citation score is applied.

## Appendix B — Materials checklist

- [ ] School approval letter
- [ ] Ethics approval (if required)
- [ ] Guardian consent forms
- [ ] Student assent forms
- [ ] Teacher consent forms
- [ ] Task sheets (baseline and SANAD, same topic)
- [ ] Rubric and scoring sheet
- [ ] Anonymised participant codes
- [ ] Secure data folder
- [ ] Testimonial permission forms
