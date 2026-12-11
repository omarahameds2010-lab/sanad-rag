export type Lang = 'ar' | 'en';

export interface Copy {
  brand: string;
  brandTagline: string;
  navAsk: string;
  navChat: string;
  navLibrary: string;
  navMemory: string;
  navAbout: string;
  navLab: string;
  statusOnline: string;
  statusDegraded: string;
  statusOffline: string;
  statusChecking: string;
  indexNotice: string;
  heroEyebrow: string;
  heroTitle: string;
  heroLead: string;
  heroSources: (n: number) => string;
  heroBranches: (n: number) => string;
  heroSourcesUnit: string;
  heroBranchesUnit: string;
  suggestionLabel: string;
  suggestions: string[];
  composerPlaceholder: string;
  ask: string;
  asking: string;
  clear: string;
  filters: string;
  allBranches: string;
  sources: string;
  allSources: string;
  sourceFilter: string;
  searchSources: string;
  selectedSources: (n: number) => string;
  clearFilters: string;
  apply: string;
  close: string;
  advanced: string;
  topK: string;
  rerank: string;
  rerankHint: string;
  expansion: string;
  expansionHint: string;
  you: string;
  assistant: string;
  retrievalResult: string;
  latency: string;
  evidenceCount: (n: number) => string;
  retrievalTime: (ms: number) => string;
  uniqueSources: (n: number) => string;
  branches: (n: number) => string;
  noResults: string;
  noResultsHint: string;
  errorTitle: string;
  retry: string;
  topEvidence: string;
  evidence: string;
  evidenceLabel: string;
  source: string;
  branch: string;
  rankScore: string;
  rankScoreHint: string;
  copy: string;
  copied: string;
  copyCitation: string;
  copyAllCitations: string;
  showMore: string;
  showLess: string;
  summary: string;
  sourcesInResult: string;
  methodology: string;
  methodologyText: string;
  methodHybrid: string;
  methodStructured: string;
  methodNoLlm: string;
  why: string;
  whyText: string;
  libraryTitle: string;
  libraryLead: string;
  librarySearch: string;
  libraryEmpty: string;
  libraryCount: (n: number) => string;
  libraryCountLabel: string;
  chars: string;
  sourceId: string;
  aboutTitle: string;
  aboutLead: string;
  aboutEvidenceTitle: string;
  aboutEvidenceText: string;
  aboutLicenseTitle: string;
  aboutCodeLicense: string;
  aboutCorpusLicense: string;
  aboutLimitsTitle: string;
  aboutLimitsText: string;
  aboutLinksTitle: string;
  labTitle: string;
  labLead: string;
  footerNote: string;
  footerLicense: string;
  apiDocs: string;
  github: string;
  language: string;
  currentQuery: string;
  newQuery: string;
  noSourceTitle: string;
  memoryTitle: string;
  memoryLead: string;
  memoryCountLabel: string;
  memorySearchPlaceholder: string;
  memoryTeachTitle: string;
  memoryTeachHint: string;
  memoryContentLabel: string;
  memoryQuestionLabel: string;
  memoryKindLabel: string;
  memoryBranchLabel: string;
  memorySave: string;
  memorySaving: string;
  memorySaved: string;
  memoryAlreadyKnown: string;
  memoryDelete: string;
  memoryConfirmDelete: string;
  memoryDeleted: string;
  memoryEmpty: string;
  memoryAllBranches: string;
  memoryAllKinds: string;
  memoryFeedbackLabel: string;
  memoryRecallsLabel: string;
  memoryUses: (n: number) => string;
  memoryOptional: string;
  chatTitle: string;
  chatLead: string;
  chatPlaceholder: string;
  chatSend: string;
  chatSending: string;
  chatRoleLabel: string;
  chatStudent: string;
  chatTeacher: string;
  chatNewChat: string;
  chatEmptyTitle: string;
  chatEmptyHint: string;
  chatMemoryTitle: string;
  chatNoSources: string;
  chatNoMemory: string;
  chatCitationsRepaired: string;
  chatUnknownCitations: (n: number) => string;
  chatRetrievalLabel: string;
  chatGenerationLabel: string;
  chatModelLabel: string;
}

const ar: Copy = {
  brand: 'سند',
  brandTagline: 'محرك استرجاع عربي موثّق',
  navAsk: 'مساحة البحث',
  navChat: 'المحادثة',
  navLibrary: 'المكتبة',
  navMemory: 'ذاكرة سند',
  navAbout: 'عن سند',
  navLab: 'أدوات المطوّر',
  statusOnline: 'متصل',
  statusDegraded: 'الفهرس غير متاح',
  statusOffline: 'غير متصل',
  statusChecking: 'جارٍ التحقق',
  indexNotice: 'تعذّر الاتصال بفهرس Qdrant. قد يفشل البحث حتى يعود الفهرس.',
  heroEyebrow: 'استرجاع موثّق من التراث العربي',
  heroTitle: 'اسأل سند، ثم تحقّق من الدليل.',
  heroLead:
    'لا نولّد إجابة من الخيال. نعيد المقاطع الأقرب من المصادر، ونعرض لك مصدرها ودرجة ترتيبها حتى تحكم بنفسك.',
  heroSources: (n) => `${n} مصدرًا`,
  heroBranches: (n) => `${n} فرعًا معرفيًا`,
  heroSourcesUnit: 'مصدرًا',
  heroBranchesUnit: 'فرعًا معرفيًا',
  suggestionLabel: 'جرّب سؤالًا',
  suggestions: ['ما معنى كلمة «كتب»؟', 'ماذا قال سيبويه عن الفاعل؟', 'ما الفرق بين العلم والمعرفة؟'],
  composerPlaceholder: 'اكتب سؤالك عن اللغة أو النحو أو الأدب…',
  ask: 'ابحث في المصادر',
  asking: 'جارٍ الاسترجاع…',
  clear: 'مسح',
  filters: 'الفلاتر',
  allBranches: 'كل الفروع',
  sources: 'المصادر',
  allSources: 'كل المصادر',
  sourceFilter: 'تحديد مصادر',
  searchSources: 'ابحث باسم المصدر أو المعرّف…',
  selectedSources: (n) => (n === 1 ? 'مصدر محدد' : `${n} مصادر محددة`),
  clearFilters: 'مسح الفلاتر',
  apply: 'تطبيق',
  close: 'إغلاق',
  advanced: 'خيارات الاسترجاع',
  topK: 'عدد الأدلة',
  rerank: 'إعادة الترتيب',
  rerankHint: 'يعيد ترتيب المقاطع بنموذج أدق، وقد يزيد زمن الاستجابة.',
  expansion: 'توسيع الاستعلام',
  expansionHint: 'يضيف صيغًا عربية مساعدة لتحسين الاستدعاء.',
  you: 'أنت',
  assistant: 'سند',
  retrievalResult: 'نتيجة استرجاع',
  latency: 'زمن الاسترجاع',
  evidenceCount: (n) => `${n} ${n === 1 ? 'دليل' : 'أدلة'}`,
  retrievalTime: (ms) => `${ms.toFixed(0)} مللي ثانية`,
  uniqueSources: (n) => `${n} ${n === 1 ? 'مصدر' : 'مصادر'}`,
  branches: (n) => `${n} ${n === 1 ? 'فرع' : 'فروع'}`,
  noResults: 'لم نجد مقاطع مطابقة في هذا النطاق.',
  noResultsHint: 'جرّب صياغة أخرى، أو أزل فلتر المصدر أو الفرع.',
  errorTitle: 'تعذّر إكمال البحث',
  retry: 'إعادة المحاولة',
  topEvidence: 'الدليل الأول',
  evidence: 'دليل',
  evidenceLabel: 'الأدلة',
  source: 'المصدر',
  branch: 'الفرع',
  rankScore: 'درجة الترتيب',
  rankScoreHint: 'درجة من محرك الترتيب الهجين، وليست احتمالًا لصحة المعلومة.',
  copy: 'نسخ',
  copied: 'تم النسخ',
  copyCitation: 'نسخ المرجع',
  copyAllCitations: 'نسخ كل المراجع',
  showMore: 'عرض المزيد',
  showLess: 'عرض أقل',
  summary: 'ملخص الاسترجاع',
  sourcesInResult: 'المصادر في هذه النتيجة',
  methodology: 'كيف تعمل النتيجة؟',
  methodologyText:
    'نبحث دلاليًا ونصيًا في المقاطع المهيكلة، ثم ندمج الترتيبين. لا نضيف نصًا من عندنا.',
  methodHybrid: 'بحث هجين: تشابه دلالي + BM25',
  methodStructured: 'مقاطع تحافظ على عنوان المادة والسياق',
  methodNoLlm: 'بدون توليد LLM في هذه النسخة',
  why: 'لماذا هذه النتائج؟',
  whyText:
    'النتائج مرتبة حسب الصلة بالسؤال. المصدر والفرع والمقتطف كما وردت في الفهرس؛ درجة الترتيب ليست تقييمًا للصحة.',
  libraryTitle: 'المكتبة',
  libraryLead: 'كل مصدر في الفهرس، بمعرّفه وفرعه وحجم نصه. لا عناوين مُختلقة ولا بيانات وصفية غير مسجلة.',
  librarySearch: 'ابحث في المكتبة…',
  libraryEmpty: 'لا يوجد مصدر مطابق.',
  libraryCount: (n) => `${n} مصدرًا في الفهرس`,
  libraryCountLabel: 'مصدرًا في الفهرس',
  chars: 'حرفًا',
  sourceId: 'معرّف المصدر',
  aboutTitle: 'عن سند',
  aboutLead:
    'سند طبقة استرجاع عربية أولًا: تحافظ على النص كما ورد، وتجعل الدليل جزءًا من الإجابة لا حاشية بعدها.',
  aboutEvidenceTitle: 'الدليل أولًا',
  aboutEvidenceText:
    'هذه الواجهة تعمل على مسار /query/extractive: نفس ترتيب الاسترجاع الهجين، لكن دون توليد لغوي. كل مقتطف يعود من الفهرس ومعه معرّفه ومصدره.',
  aboutLicenseTitle: 'الترخيص: كود ونصوص',
  aboutCodeLicense:
    'كود SANAD مرخّص تحت MIT. راجع ملف LICENSE في المستودع قبل إعادة الاستخدام.',
  aboutCorpusLicense:
    'نصوص الكتب التراثية تأتي من OpenITI بترخيص CC BY-NC-SA 4.0، وليست ملكًا عامًا. الاستخدام التجاري يحتاج إذنًا منفصلًا.',
  aboutLimitsTitle: 'حدود واضحة',
  aboutLimitsText:
    'لا توجد محادثة محفوظة، ولا بثّ وهمي، ولا إجابة مُركّبة. درجة الترتيب ليست درجة ثقة. إذا لم يجد الفهرس دليلًا، ستقول الواجهة ذلك.',
  aboutLinksTitle: 'روابط',
  labTitle: 'أدوات المطوّر',
  labLead: 'أدوات الإدخال والتقييم والمختبر. هذه أدوات تشغيلية وليست واجهة المنتج.',
  footerNote: 'سند — استرجاع عربي موثّق. النتائج من الفهرس، والمراجعة النهائية للإنسان.',
  footerLicense: 'الكود MIT · نصوص OpenITI بترخيص CC BY-NC-SA 4.0',
  apiDocs: 'توثيق الـ API',
  github: 'GitHub',
  language: 'English',
  currentQuery: 'الاستعلام الحالي',
  newQuery: 'سؤال جديد',
  noSourceTitle: 'مصدر غير مدرج في الكتالوج',
  memoryTitle: 'ذاكرة سند',
  memoryLead:
    'كل ما تعلّمه سند يُحفظ هنا: معلومات، قواعد، تصحيحات وتقييمات. التعليم يُطابق السؤال والنص بعد التطبيع، فلا تتكرر المعلومة الواحدة.',
  memoryCountLabel: 'معلومة في الذاكرة',
  memorySearchPlaceholder: 'ابحث في الذاكرة…',
  memoryTeachTitle: 'علّم سند شيئًا',
  memoryTeachHint: 'اكتب المعلومة كما تريد أن يستخدمها في الإجابة. سؤال التفعيل اختياري لكنه يحسّن الاستدعاء.',
  memoryContentLabel: 'المعلومة',
  memoryQuestionLabel: 'سؤال التفعيل',
  memoryKindLabel: 'النوع',
  memoryBranchLabel: 'الفرع',
  memorySave: 'تعلّم واحفظ',
  memorySaving: 'جارٍ الحفظ…',
  memorySaved: 'تم الحفظ في ذاكرة سند.',
  memoryAlreadyKnown: 'سند يعرف هذه المعلومة بالفعل — لم يتكرر الحفظ.',
  memoryDelete: 'حذف',
  memoryConfirmDelete: 'تأكيد الحذف؟',
  memoryDeleted: 'تم الحذف من الذاكرة.',
  memoryEmpty: 'لا توجد معلومات مطابقة في الذاكرة.',
  memoryAllBranches: 'كل الفروع',
  memoryAllKinds: 'كل الأنواع',
  memoryFeedbackLabel: 'تقييم',
  memoryRecallsLabel: 'مرات الاستدعاء',
  memoryUses: (n) => (n === 1 ? 'استُدعيت مرة' : `استُدعيت ${n} مرات`),
  memoryOptional: 'اختياري',
  chatTitle: 'محادثة سند',
  chatLead:
    'اسأل سند في محادثة متصلة. كل إجابة تُبنى على مقاطع من المكتبة أو من الذاكرة، وتظهر مراجعها تحت الرد.',
  chatPlaceholder: 'اكتب رسالتك إلى سند…',
  chatSend: 'إرسال',
  chatSending: 'سند يجيب…',
  chatRoleLabel: 'الدور',
  chatStudent: 'طالب',
  chatTeacher: 'مدرس',
  chatNewChat: 'محادثة جديدة',
  chatEmptyTitle: 'ابدأ محادثة مع سند',
  chatEmptyHint:
    'اطرح سؤالًا عن اللغة أو النحو أو الأدب، وسترى تحت كل إجابة مصادرها من المكتبة وما استُدعي من الذاكرة.',
  chatMemoryTitle: 'من الذاكرة',
  chatNoSources: 'لم تُذكر أي مقاطع وثائقية في هذه الإجابة.',
  chatNoMemory: 'لم تُستدعَ أي معلومة من الذاكرة.',
  chatCitationsRepaired: 'أُصلحت المراجع في هذه الإجابة لأن بعضها لم يكن في الدليل.',
  chatUnknownCitations: (n) => (n === 1 ? 'مرجع واحد غير معروف' : `${n} مراجع غير معروفة`),
  chatRetrievalLabel: 'الاسترجاع',
  chatGenerationLabel: 'التوليد',
  chatModelLabel: 'النموذج',
};

const en: Copy = {
  brand: 'SANAD',
  brandTagline: 'Grounded Arabic retrieval',
  navAsk: 'Search',
  navChat: 'Chat',
  navLibrary: 'Library',
  navMemory: 'SANAD memory',
  navAbout: 'About',
  navLab: 'Developer tools',
  statusOnline: 'Online',
  statusDegraded: 'Index unavailable',
  statusOffline: 'Offline',
  statusChecking: 'Checking',
  indexNotice: 'The Qdrant index is unreachable. Search may fail until it is back.',
  heroEyebrow: 'Grounded retrieval from the Arabic heritage',
  heroTitle: 'Ask SANAD, then inspect the evidence.',
  heroLead:
    'We do not invent an answer. We return the closest passages from the sources, with their provenance and ranking score, so you can judge for yourself.',
  heroSources: (n) => `${n} sources`,
  heroBranches: (n) => `${n} knowledge branches`,
  heroSourcesUnit: 'sources',
  heroBranchesUnit: 'knowledge branches',
  suggestionLabel: 'Try a question',
  suggestions: ['What does “كتب” mean?', 'What did Sibawayh say about the subject?', 'What is the difference between knowledge and knowing?'],
  composerPlaceholder: 'Ask about Arabic language, grammar, or literature…',
  ask: 'Search the sources',
  asking: 'Retrieving…',
  clear: 'Clear',
  filters: 'Filters',
  allBranches: 'All branches',
  sources: 'Sources',
  allSources: 'All sources',
  sourceFilter: 'Choose sources',
  searchSources: 'Search by title or source ID…',
  selectedSources: (n) => `${n} ${n === 1 ? 'source' : 'sources'} selected`,
  clearFilters: 'Clear filters',
  apply: 'Apply',
  close: 'Close',
  advanced: 'Retrieval options',
  topK: 'Evidence count',
  rerank: 'Rerank',
  rerankHint: 'Reorders passages with a heavier model and may add latency.',
  expansion: 'Query expansion',
  expansionHint: 'Adds Arabic query variants to improve recall.',
  you: 'You',
  assistant: 'SANAD',
  retrievalResult: 'Retrieval result',
  latency: 'Retrieval time',
  evidenceCount: (n) => `${n} ${n === 1 ? 'passage' : 'passages'}`,
  retrievalTime: (ms) => `${ms.toFixed(0)} ms`,
  uniqueSources: (n) => `${n} ${n === 1 ? 'source' : 'sources'}`,
  branches: (n) => `${n} ${n === 1 ? 'branch' : 'branches'}`,
  noResults: 'No matching passages in this scope.',
  noResultsHint: 'Try different wording, or remove the source or branch filter.',
  errorTitle: 'The search could not be completed',
  retry: 'Retry',
  topEvidence: 'Top passage',
  evidence: 'Passage',
  evidenceLabel: 'Passages',
  source: 'Source',
  branch: 'Branch',
  rankScore: 'Ranking score',
  rankScoreHint: 'A hybrid retrieval score, not a probability that the statement is true.',
  copy: 'Copy',
  copied: 'Copied',
  copyCitation: 'Copy citation',
  copyAllCitations: 'Copy all citations',
  showMore: 'Show more',
  showLess: 'Show less',
  summary: 'Retrieval summary',
  sourcesInResult: 'Sources in this result',
  methodology: 'How this result works',
  methodologyText:
    'We search structured passages semantically and lexically, then fuse the rankings. No generated text is added.',
  methodHybrid: 'Hybrid search: semantic similarity + BM25',
  methodStructured: 'Chunks retain section titles and context',
  methodNoLlm: 'No LLM generation in this build',
  why: 'Why these results?',
  whyText:
    'Passages are ordered by relevance to the question. Source, branch, and excerpt are returned from the index; the score is not a truth judgement.',
  libraryTitle: 'Library',
  libraryLead: 'Every indexed source with its ID, branch, and text size. No invented titles or metadata.',
  librarySearch: 'Search the library…',
  libraryEmpty: 'No matching source.',
  libraryCount: (n) => `${n} sources in the index`,
  libraryCountLabel: 'sources in the index',
  chars: 'characters',
  sourceId: 'Source ID',
  aboutTitle: 'About SANAD',
  aboutLead:
    'SANAD is an Arabic-first retrieval layer: it keeps the source text intact and makes evidence part of the answer, not a footnote.',
  aboutEvidenceTitle: 'Evidence first',
  aboutEvidenceText:
    'This interface uses /query/extractive: the same hybrid retrieval ranking, without language generation. Every excerpt comes back from the index with its source and chunk ID.',
  aboutLicenseTitle: 'Licensing: code and texts',
  aboutCodeLicense: 'SANAD code is licensed under MIT. See the LICENSE file before reuse.',
  aboutCorpusLicense:
    'The heritage texts come from OpenITI under CC BY-NC-SA 4.0; they are not public domain. Commercial use requires separate permission.',
  aboutLimitsTitle: 'Clear limits',
  aboutLimitsText:
    'No saved conversation, no simulated streaming, no synthesized answer. The ranking score is not a confidence score. If the index finds no evidence, the interface says so.',
  aboutLinksTitle: 'Links',
  labTitle: 'Developer tools',
  labLead: 'Ingestion, evaluation, and benchmark tools. These are operational tools, not the product surface.',
  footerNote: 'SANAD — grounded Arabic retrieval. Results come from the index; a human makes the final call.',
  footerLicense: 'Code MIT · OpenITI texts CC BY-NC-SA 4.0',
  apiDocs: 'API docs',
  github: 'GitHub',
  language: 'العربية',
  currentQuery: 'Current query',
  newQuery: 'New question',
  noSourceTitle: 'Source not listed in the catalog',
  memoryTitle: 'SANAD memory',
  memoryLead:
    'Everything SANAD is taught is stored here: facts, rules, corrections and feedback. Teaching is matched by normalized question and content, so the same memory is never stored twice.',
  memoryCountLabel: 'memories stored',
  memorySearchPlaceholder: 'Search the memory…',
  memoryTeachTitle: 'Teach SANAD',
  memoryTeachHint: 'Write the memory the way you want it used in an answer. A trigger question is optional but improves recall.',
  memoryContentLabel: 'Memory',
  memoryQuestionLabel: 'Trigger question',
  memoryKindLabel: 'Kind',
  memoryBranchLabel: 'Branch',
  memorySave: 'Learn and save',
  memorySaving: 'Saving…',
  memorySaved: 'Saved to SANAD memory.',
  memoryAlreadyKnown: 'SANAD already knows this — nothing was duplicated.',
  memoryDelete: 'Delete',
  memoryConfirmDelete: 'Confirm delete?',
  memoryDeleted: 'Deleted from memory.',
  memoryEmpty: 'No matching memories.',
  memoryAllBranches: 'All branches',
  memoryAllKinds: 'All kinds',
  memoryFeedbackLabel: 'feedback',
  memoryRecallsLabel: 'recalls',
  memoryUses: (n) => (n === 1 ? 'used once' : `used ${n} times`),
  memoryOptional: 'optional',
  chatTitle: 'Chat with SANAD',
  chatLead:
    'Ask SANAD in a running conversation. Every answer is built from library passages or learned memory, and its citations appear under the reply.',
  chatPlaceholder: 'Message SANAD…',
  chatSend: 'Send',
  chatSending: 'SANAD is answering…',
  chatRoleLabel: 'Role',
  chatStudent: 'Student',
  chatTeacher: 'Teacher',
  chatNewChat: 'New chat',
  chatEmptyTitle: 'Start a conversation with SANAD',
  chatEmptyHint:
    'Ask about Arabic language, grammar, or literature. Under each answer you will find its library sources and the memory it recalled.',
  chatMemoryTitle: 'From memory',
  chatNoSources: 'No document passages were cited in this answer.',
  chatNoMemory: 'No learned memory was recalled.',
  chatCitationsRepaired: 'Citations were repaired because some were not in the evidence.',
  chatUnknownCitations: (n) => `${n} unknown citation${n === 1 ? '' : 's'}`,
  chatRetrievalLabel: 'Retrieval',
  chatGenerationLabel: 'Generation',
  chatModelLabel: 'Model',
};

export const COPY: Record<Lang, Copy> = { ar, en };

const BRANCH_LABELS: Record<string, { ar: string; en: string }> = {
  nahw: { ar: 'النحو والإعراب', en: 'Grammar' },
  sarf: { ar: 'الصرف والإملاء', en: 'Morphology' },
  balagha: { ar: 'البلاغة والنقد', en: 'Rhetoric' },
  arood: { ar: 'العروض والقوافي', en: 'Prosody' },
  adab: { ar: 'الأدب والنصوص', en: 'Literature' },
  lugha: { ar: 'اللغة والمفردات', en: 'Lexicon' },
  quran: { ar: 'القرآن وعلومه', en: 'Quranic studies' },
  hadith: { ar: 'الحديث وعلومه', en: 'Hadith' },
  sira: { ar: 'السيرة والتاريخ', en: 'History' },
  misc: { ar: 'عام / غير مصنّف', en: 'General' },
  style: { ar: 'الأسلوب والشخصية', en: 'Style & behaviour' },
};

const MEMORY_KIND_LABELS: Record<string, { ar: string; en: string }> = {
  fact: { ar: 'معلومة', en: 'Fact' },
  qa: { ar: 'سؤال وجواب', en: 'Q&A' },
  correction: { ar: 'تصحيح', en: 'Correction' },
  rule: { ar: 'قاعدة', en: 'Rule' },
  definition: { ar: 'تعريف', en: 'Definition' },
};

export function branchLabel(branch: string, lang: Lang): string {
  return BRANCH_LABELS[branch]?.[lang] ?? branch;
}

export function memoryKindLabel(kind: string, lang: Lang): string {
  return MEMORY_KIND_LABELS[kind]?.[lang] ?? kind;
}

export function formatNumber(value: number, lang: Lang): string {
  return new Intl.NumberFormat(lang === 'ar' ? 'ar-EG' : 'en-US').format(value);
}
