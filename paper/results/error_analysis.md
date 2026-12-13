# Zero-hit audit (manual reading)

This file lists every zero-hit question in the frozen run. The category is
a manual reading of the gold evidence and the retrieved top-5; it is not a
new label and it is not used to change the benchmark.

Categories: `competing_definition` (another chunk defines the same term),
`lexical_distractor` (a generated bank entry outranks the curated source),
`chunk_boundary_or_list` (the answer is a list or spans a boundary),
`multi_chunk_or_list` (a valid answer is spread over more than one chunk),
`label_granularity` (a valid example chunk is not the labeled rule chunk).

## Canonical RRF 1:1 (16 zero-hit)

| ID | Branch | Gold chunk | Retrieved top-5 | Category | Question |
|---|---|---|---|---|---|
| `irab3` | nahw | `gen_fixed_irab_v1::2` | `irab_quran_hadith_v1::0`, `exam_bank_nahw_v1::6`, `exam_bank_nahw_v1::13`, `gen_fixed_irab_v1::0`, `exam_bank_nahw_v1::10` | label_granularity | ما إعراب الضمير المنفصل إياك؟ |
| `examnahw4` | nahw | `exam_bank_nahw_v1::10` | `exam_bank_nahw_v1::18`, `exam_bank_nahw_v1::16`, `gen_sarf_tables_p1_v1::132`, `alfiyya_study_v1::6`, `gen_sarf_tables_p1_v1::90` | competing_definition | ما الفرق بين الحال والتمييز؟ |
| `arood_b15` | arood | `arood_qawafi_v1::3` | `arood_qawafi_v1::4`, `quran_vocab_v1::4`, `exam_bank_nahw_v1::18`, `juzamma_tafsir_v1::6`, `exam_bank_nahw_v1::8` | competing_definition | ما الزحاف وما الفرق بينه وبين العلة؟ |
| `balagha_b07` | balagha | `balagha_deep_v1::2` | `balagha_deep_v1::1`, `exam_bank_balagha_v1::10`, `gen_vocab_bank_v1::80`, `exam_bank_nahw_v1::17`, `gen_vocab_bank_v1::178` | competing_definition | ما أدوات التمني؟ |
| `balagha_b08` | balagha | `balagha_deep_v1::2` | `diwan_selections_v1::1`, `exam_bank_nahw_v1::17`, `exam_bank_balagha_v1::11`, `gen_vocab_bank_v1::187`, `balagha_deep_v1::1` | competing_definition | ما أدوات النداء؟ |
| `balagha_b11` | balagha | `balagha_deep_v1::4` | `balagha_v1::0`, `balagha_deep_v1::5`, `exam_bank_balagha_v1::9`, `exam_bank_balagha_v1::8`, `balagha_deep_v1::6` | competing_definition | ما التشبيه البليغ؟ |
| `balagha_b12` | balagha | `balagha_deep_v1::4` | `balagha_deep_v1::5`, `balagha_v1::0`, `exam_bank_balagha_v1::10`, `exam_bank_balagha_v1::9`, `exam_bank_balagha_v1::0` | competing_definition | ما التشبيه التمثيلي؟ |
| `balagha_b14` | balagha | `balagha_deep_v1::5` | `exam_bank_balagha_v1::0`, `exam_bank_balagha_v1::10`, `balagha_v1::1`, `taabeer_v1::2`, `balagha_v1::0` | multi_chunk_or_list | اذكر أنواع الاستعارة الواردة في النص مع مثال لكل نوع. |
| `balagha_b18` | balagha | `balagha_deep_v1::7` | `balagha_v1::2`, `fiqh_lugha_v1::11`, `exam_bank_balagha_v1::9`, `gen_vocab_bank_v1::114`, `exam_bank_balagha_v1::8` | competing_definition | ما نوعا الطباق؟ |
| `balagha_b25` | balagha | `balagha_deep_v1::13` | `fiqh_lugha_v1::11`, `balagha_v1::2`, `gen_vocab_bank_v1::76`, `exam_bank_balagha_v1::8`, `gen_vocab_bank_v1::114` | competing_definition | ما الفرق بين الطباق والمقابلة؟ |
| `quran_b10` | lugha | `quran_vocab_v1::1` | `exam_bank_nahw_v1::21`, `quran_vocab_v1::2`, `juzamma_tafsir_v1::4`, `exam_bank_nahw_v1::18`, `exam_bank_balagha_v1::10` | competing_definition | ما الفرق بين الهمزة واللمزة؟ |
| `quran_b13` | lugha | `quran_vocab_v1::2` | `gen_vocab_bank_v1::90`, `exam_bank_nahw_v1::18`, `juzamma_tafsir_v1::5`, `gen_fixed_irab_v1::25`, `gen_vocab_bank_v1::164` | competing_definition | ما الفرق بين علم اليقين وعين اليقين؟ |
| `hadith_b03` | nahw | `irab_quran_hadith_v1::6` | `juzamma_tafsir_v1::16`, `gen_vocab_bank_v1::183`, `gen_vocab_bank_v1::110`, `duaa_quran_bank_v1::5`, `duaa_quran_bank_v1::1` | competing_definition | أعرب: الحمد لله تملأ الميزان. |
| `lugha_b10` | lugha | `gen_vocab_bank_v1::1` | `gen_vocab_bank_v1::79`, `gen_vocab_bank_v1::180`, `gen_vocab_bank_v1::2`, `gen_vocab_bank_v1::9`, `gen_vocab_bank_v1::127` | competing_definition | ما معنى كلمة الشجاعة؟ |
| `lugha_b19` | lugha | `fiqh_lugha_v1::0` | `gen_vocab_bank_v1::39`, `balagha_deep_v1::6`, `exam_bank_balagha_v1::3`, `gen_vocab_bank_v1::23`, `exam_bank_balagha_v1::7` | lexical_distractor | ما النحت؟ |
| `balagha_b48` | balagha | `balagha_v1::0` | `balagha_deep_v1::5`, `balagha_v1::1`, `exam_bank_balagha_v1::9`, `balagha_deep_v1::6`, `exam_bank_balagha_v1::10` | competing_definition | ما الاستعارة؟ |

## BM25-only (11 zero-hit)

| ID | Branch | Gold chunk | Retrieved top-5 | Category | Question |
|---|---|---|---|---|---|
| `irab1` | nahw | `gen_fixed_irab_v1::0` | `exam_bank_nahw_v1::13`, `alfiyya_study_v1::4`, `gen_fixed_irab_v1::25`, `gen_vocab_bank_v1::32`, `gen_fixed_irab_v1::24` | competing_definition | ما هو إعراب الضمير المنفصل أنا؟ |
| `vocab1` | lugha | `gen_vocab_bank_v1::0` | `exam_bank_nahw_v1::22`, `juzamma_tafsir_v1::14`, `taabeer_v1::3`, `diwan_selections_v1::3`, `juzamma_tafsir_v1::13` | lexical_distractor | ما هو مضاد كلمة العلم وما هو جمعها؟ |
| `irab3` | nahw | `gen_fixed_irab_v1::2` | `exam_bank_nahw_v1::13`, `exam_bank_nahw_v1::10`, `exam_bank_nahw_v1::20`, `gen_fixed_irab_v1::25`, `exam_bank_nahw_v1::6` | label_granularity | ما إعراب الضمير المنفصل إياك؟ |
| `adab_b05` | adab | `taabeer_v1::2` | `exam_bank_balagha_v1::6`, `alfiyya_study_v1::4`, `juzamma_tafsir_v1::13`, `juzamma_tafsir_v1::14`, `juzamma_tafsir_v1::9` | competing_definition | ما عناصر التقرير وما الذي يميزه؟ |
| `arood_b04` | arood | `arood_qawafi_v1::0` | `gen_fixed_irab_v1::19`, `arood_qawafi_v1::8`, `gen_fixed_irab_v1::20`, `exam_bank_nahw_v1::13`, `exam_bank_nahw_v1::17` | chunk_boundary_or_list | كم عدد التفعيلات العروضية؟ اذكرها. |
| `arood_b15` | arood | `arood_qawafi_v1::3` | `exam_bank_nahw_v1::18`, `exam_bank_nahw_v1::8`, `exam_bank_nahw_v1::22`, `exam_bank_nahw_v1::12`, `arood_qawafi_v1::5` | competing_definition | ما الزحاف وما الفرق بينه وبين العلة؟ |
| `arood_b22` | arood | `arood_qawafi_v1::5` | `exam_bank_balagha_v1::3`, `exam_bank_balagha_v1::7`, `fiqh_lugha_v1::10`, `muallaqat_study_v1::5`, `exam_bank_balagha_v1::6` | competing_definition | ما الإكفاء؟ |
| `adab_b16` | arood | `muallaqat_study_v1::3` | `muallaqat_study_v1::1`, `exam_bank_nahw_v1::19`, `muallaqat_study_v1::0`, `balagha_v1::6`, `exam_bank_balagha_v1::13` | chunk_boundary_or_list | ما بناء القصيدة الجاهلية في الغالب؟ |
| `balagha_b09` | balagha | `balagha_deep_v1::3` | `exam_bank_balagha_v1::4`, `balagha_v1::4`, `exam_bank_balagha_v1::9`, `balagha_v1::5`, `balagha_deep_v1::7` | competing_definition | ما نوعا الإيجاز؟ |
| `quran_b10` | lugha | `quran_vocab_v1::1` | `exam_bank_nahw_v1::18`, `exam_bank_balagha_v1::10`, `exam_bank_nahw_v1::22`, `gen_fixed_irab_v1::16`, `exam_bank_nahw_v1::21` | competing_definition | ما الفرق بين الهمزة واللمزة؟ |
| `lugha_b19` | lugha | `fiqh_lugha_v1::0` | `gen_vocab_bank_v1::39`, `exam_bank_balagha_v1::3`, `exam_bank_balagha_v1::7`, `fiqh_lugha_v1::10`, `muallaqat_study_v1::5` | lexical_distractor | ما النحت؟ |

## Reading

- Most misses are **competing definitions**: the same term appears in a generated
  exam bank or a neighboring chunk, and the retriever ranks that chunk instead of
  the labeled curated one.
- `irab3` is a **label-granularity** case: the retrieved Quranic example contains
  the pronoun and is educationally valid, but the label points to the general rule.
- `arood_b04` and `adab_b16` are **list/boundary** cases: the answer is a list or
  a long chunk, and the exact evidence is not ranked.
- The distribution shifts between arms: RRF 1:1 misses mostly rhetoric (8), while
  BM25-only misses mostly prosody (4). Fixing one branch can break another.

The full per-question output is in `paper/results/benchmark_v1_analysis.json`.
