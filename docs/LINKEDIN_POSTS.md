# LinkedIn posts (drafts)

One strong post every 1–2 weeks beats daily noise. These three are ready to edit and post.
Profile: https://www.linkedin.com/in/omar-ase · Repo: https://github.com/omarahameds2010-lab/sanad-rag

## 1. Before/after with real numbers (post first)
> Arabic RAG is usually benchmarked in English. I measured mine.
>
> Over 61 golden questions with verbatim evidence, `bge-m3`, retrieval-only:
> • Re-weighting BM25 vs semantic fusion (RRF 1:2): Recall@5 0.8689 → 0.8852
> • Chunk size 800 → 1000 chars (isolated store): Precision@5 0.2131 → 0.2164
>
> No magic, no invented numbers: every result is recorded with its method in docs/benchmark_results.md, and 193 automated tests pass.
>
> Repo: https://github.com/omarahameds2010-lab/sanad-rag
> #ArabicNLP #RAG #Retrieval #AI

## 2. Engineering lesson: measuring honestly
> كيف تمنع الهلوسة في نظام تعليمي؟ مش بإخفاء الموديل، لكن بجعل كل إجابة مربوطة بدليل.
>
> في سند:
> • مسار استخراجي (Extractive) بدون LLM أصلًا: المقطع نفسه هو الإجابة.
> • كل مقطع طالع من فهرس موثّق بـ source_id ومعرّف المقطع.
> • ذاكرة متعلّمة معزولة لكل مستأجر: الطالب لا يرى ذاكرة غيره.
> • وأهم مكسب: مجموعة تقييم ذهبية 65 سؤالًا، لكل سؤال نص الدليل المحفوظ، وأداة تعيد رسم المعرّفات عند تغيير التقطيع.
>
> القاعدة اللي تعلمتها: الرقم اللي مش متسجل بطريقته مش رقم. 193 اختبارًا + قياسات قبل/بعد في المستودع.
>
> #RAG #Evaluation #ArabicNLP #MachineLearning

## 3. Announcement: SANAD
> بنيت سند (SANAD): طبقة استرجاع عربية أولًا، موثقة ومقاسة.
> • 39 مصدرًا مدققًا بـ SHA-256 · 71 ألف نقطة متجهات · bge-m3
> • استرجاع هجين (دلالي + BM25) مع دمج RRF، reranking وتوسيع استعلام عربي
> • ذاكرة متعلّمة 15,898+ معلومة (لفظي + دلالي)
> • بنوك معرفة وأسئلة امتحان محققة آليًا
> • تصحيح آلي بالمقياس (Rubric) مع تتبع الأدلة
> • 193 اختبارًا آليًا، وواجهة عربية/إنجليزية
> • كل الأرقام في docs/benchmark_results.md، والحدود مكتوبة بصراحة
>
> الكود: https://github.com/omarahameds2010-lab/sanad-rag
> #AI #RAG #ArabicNLP #OpenSource

## Weekly routine (15 minutes)
1. تابع 10–15 مهندسًا/باحثًا في AI وRAG.
2. علّق تعليقًا تقنيًا قصيرًا ومفيدًا على بوست واحد أو اثنين أسبوعيًا (لا مجاملة عامة).
3. بوست واحد قوي كل أسبوع أو أسبوعين — من الأرقام أو الدروس.
4. حدّث README في المستودع بنفس الأرقام قبل النشر.
