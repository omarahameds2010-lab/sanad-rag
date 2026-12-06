# مصادر الكتب التراثية الأربعة وترخيصها

آخر تحديث: 2026-10-28.

## لماذا هذا الملف موجود

كل مصدر في SANAD يجب أن يكون قابلاً للتتبع: من أين جاء، وأي طبعة، وما SHA-256
للنص النظيف الذي دخل الفهرس. الكتب الأربعة أدناه نصوص كلاسيكية أصلية، لكن
النسخ الرقمية النظيفة التي استُخدمت من **OpenITI** منسوخة من طبعات حديثة
محققة، وترخيص OpenITI هو **CC BY-NC-SA 4.0**. لذلك لا يصح وصفها بأنها ملك
عام، ولا يجوز استخدامها تجارياً دون إذن منفصل.

استخدمت SANAD هذه النسخ **بموافقة صريحة من صاحب المشروع بتاريخ 2026-10-28**،
مع تسجيل الطبعات والترخيص هنا. إذا تحول SANAD/LMS إلى منتج تجاري، يجب الحصول
على ترخيص تجاري من OpenITI أو استبدال هذه الملفات بنسخ ملكية عامة.

## المصدر الرقمي

- المستودع: `https://github.com/OpenITI/RELEASE`
- الالتزام (commit): `cfc4157a3cf2054c0888f133970a4eaa3e22e58c`
- الترخيص: CC BY-NC-SA 4.0 — `https://creativecommons.org/licenses/by-nc-sa/4.0/`
- ملفات OpenITI الخام محفوظة محلياً في `data/raw/heritage/` وليست ضمن Git
  (حجمها نحو 115 MB)؛ النصوص النظيفة هي التي تدخل Git والفهرس.

## الكتب

| source_id | الكتاب | المؤلف | الفرع | الطبعة في OpenITI | حروف النص النظيف | SHA-256 للنص النظيف |
|---|---|---|---|---|---|---|
| `sibawayh_kitab_v1` | الكتاب | سيبويه (ت 180هـ) | `nahw` | تحقيق عبد السلام محمد هارون، مكتبة الخانجي، القاهرة، ط3 1408هـ/1988م، 4 أجزاء | 1,469,250 | `1eab0ba6beb296eab666c58594d0abec76d9b8abcbc8f64f506cf0a7172fa46c` |
| `jahiz_bayan_v1` | البيان والتبيين | الجاحظ (ت 255هـ) | `adab` | دار ومكتبة الهلال، بيروت، 1423هـ، 3 أجزاء | 873,587 | `56e15c80049d6ab8265ceeb0036b0f15951616095f9be1ac05ee85ca9e0bd823` |
| `ibn_manzur_lisan_v1` | لسان العرب | ابن منظور (ت 711هـ) | `lugha` | دار صادر، بيروت، ط3 1414هـ، 15 جزءاً | 16,883,220 | `34264e8048897573fbe41560aeae86539dfd8b84d745d02b08c09a563976ecff` |
| `zabidi_taj_v1` | تاج العروس من جواهر القاموس | مرتضى الزبيدي (ت 1205هـ) | `lugha` | دار الهداية، مجموعة من المحققين، بلا سنة/عدد أجزاء مثبتين في ملف OpenITI | 22,210,140 | `4c8fd3ac224fb92f917bae6e40ab6bebb53b2d4710d21a869b0a28c5ecbfb38a` |

## ملفات OpenITI الخام

| source_id | مسار OpenITI | SHA-256 للخام |
|---|---|---|
| `sibawayh_kitab_v1` | `data/0180Sibawayhi/0180Sibawayhi.KitabSibawayhi/0180Sibawayhi.KitabSibawayhi.Shamela0023018-ara1.mARkdown` | `ad676dffaa6df22a7b2ef4c4dbc4424d1e214e09e3f296a538ce887c89affcad` |
| `jahiz_bayan_v1` | `data/0255Jahiz/0255Jahiz.BayanWaTabyin/0255Jahiz.BayanWaTabyin.Shamela0010614-ara1.completed` | `c0dcb20c30a09648f5ec82ef923d0ba4eff2c53976684e1ad3c14306183e4ea2` |
| `ibn_manzur_lisan_v1` | `data/0711IbnManzurIfriqi/0711IbnManzurIfriqi.LisanCarab/0711IbnManzurIfriqi.LisanCarab.Shamela0001687-ara1.mARkdown` | `34fa56710a5b701532a34cb70f8fe440b261e80ae3c40d9667d18b65be7ed86d` |
| `zabidi_taj_v1` | `data/1205MurtadaZabidi/1205MurtadaZabidi.TajCarus/1205MurtadaZabidi.TajCarus.Shamela0007030-ara1` | `eb756c4c41479451040caedc9aa8fb7fef0f6acd3a4cb47a2a7e8a536a3d6cc7` |

## التنظيف والتقطيع

- `scripts/prepare_heritage.py` يحوّل mARkdown إلى نص UTF-8/LF: يحذف
  `#META#` و`~~` و`PageV...` و`ms...` وعلامات الحواشي، ويحافظ على العناوين
  (`###`) وحدود الفقرات. لا يُولّد نصاً ولا يعيد صياغة.
- التقطيع للكتب الأربعة يستخدم `src/chunking/structured_chunker.py`
  (استراتيجية `structured`): يحافظ على عنوان المادة/الباب مع كل مقطع، ويقسّم
  المادة الطويلة على حدود الجمل/الكلمات. المقاطع تُكتب في نفس مجموعة
  `sanad_chunks_arabic_1024` حتى يجدها مسار `/query/extractive` والـLMS.
- العدد الفعلي بعد الفهرسة (Qdrant، 2026-10-28): سيبويه 2,325؛ البيان
  1,344؛ لسان العرب 29,196؛ تاج العروس 37,368؛ مجموع الكتب الأربعة
  70,233 مقطعاً. المجموعة كلها تضم 39 مصدراً و71,124 نقطة.
- النصوص الخام لم تُدخل الفهرس، ولم تُستخدم نسخ OCR من بولاق لأن جودتها
  غير صالحة لاسترجاع احترافي. سبب اختيار OpenITI موثق أعلاه.

## النسبة المطلوبة

عند عرض هذه الكتب أو توزيع المشروع، يجب نسبة النصوص إلى:

> OpenITI: A Machine-Readable Corpus of Islamicate Texts (2025.1.9),
> https://github.com/OpenITI/RELEASE, CC BY-NC-SA 4.0. الطبعات كما هي
> مسجلة في الجدول أعلاه.

هذا الملف ليس بديلاً عن مراجعة قانونية إذا كان الاستخدام تجارياً.
