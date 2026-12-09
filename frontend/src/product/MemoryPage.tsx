import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, formatApiError, type SanadSettings } from '../api';
import type { Copy, Lang } from '../i18n';
import { branchLabel, formatNumber, memoryKindLabel } from '../i18n';
import type {
  FeedbackEntry,
  FeedbackListResponse,
  LearnedMemory,
  LearningStats,
  MemoryListResponse,
} from '../types';
import { SearchIcon, SparkIcon } from './Icons';
import { BranchBadge } from './ui';

interface MemoryPageProps {
  settings: SanadSettings;
  lang: Lang;
  copy: Copy;
}

const KINDS = ['fact', 'qa', 'rule', 'correction', 'definition'];
const BRANCHES = [
  'nahw',
  'sarf',
  'balagha',
  'arood',
  'adab',
  'lugha',
  'quran',
  'hadith',
  'sira',
  'misc',
  'style',
];
const PAGE_SIZE = 100;

export default function MemoryPage({ settings, lang, copy }: MemoryPageProps) {
  const [items, setItems] = useState<LearnedMemory[]>([]);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState<LearningStats | null>(null);
  const [query, setQuery] = useState('');
  const [branch, setBranch] = useState('');
  const [kind, setKind] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [offset, setOffset] = useState(0);

  // Teach form
  const [content, setContent] = useState('');
  const [question, setQuestion] = useState('');
  const [teachKind, setTeachKind] = useState('fact');
  const [teachBranch, setTeachBranch] = useState('');
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const [formError, setFormError] = useState('');

  // Two-step delete: the id awaiting confirmation (no browser confirm()).
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [correctionFor, setCorrectionFor] = useState<string | null>(null);
  const [correction, setCorrection] = useState('');
  const [feedbackNotice, setFeedbackNotice] = useState('');
  const [feedbackItems, setFeedbackItems] = useState<FeedbackEntry[]>([]);
  const [refreshKey, setRefreshKey] = useState(0);

  const refreshStats = useCallback(async () => {
    try {
      setStats(await api.learningStats(settings));
    } catch {
      setStats(null);
    }
  }, [settings]);

  useEffect(() => {
    refreshStats();
  }, [refreshStats, refreshKey]);

  useEffect(() => {
    let cancelled = false;
    api
      .recentFeedback(settings, 30)
      .then((response) => {
        if (!cancelled) setFeedbackItems(response.items);
      })
      .catch(() => {
        if (!cancelled) setFeedbackItems([]);
      });
    return () => {
      cancelled = true;
    };
  }, [settings, refreshKey]);

  // Debounced, cancellable list fetch: a fast-typed query must not let an
  // older response overwrite a newer one.
  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError('');
      try {
        const response = await api.learnedMemories(settings, {
          query: query.trim() || undefined,
          branch: branch || undefined,
          kind: kind || undefined,
          limit: PAGE_SIZE,
          offset,
        });
        if (!cancelled) {
          setItems(response.items);
          setTotal(response.total);
        }
      } catch (requestError) {
        if (!cancelled) setError(formatApiError(requestError));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [settings, query, branch, kind, offset, refreshKey]);

  const branchCounts = useMemo(() => {
    const entries = Object.entries(stats?.by_branch ?? {});
    return entries.sort((a, b) => b[1] - a[1]);
  }, [stats]);

  async function teach() {
    const clean = content.trim();
    if (!clean || saving) return;
    setSaving(true);
    setFormError('');
    setNotice('');
    try {
      const memory = await api.learn(settings, {
        content: clean,
        question: question.trim() || undefined,
        kind: teachKind,
        branch: teachBranch || undefined,
      });
      setNotice(memory.duplicate ? copy.memoryAlreadyKnown : copy.memorySaved);
      setContent('');
      setQuestion('');
      if (!branch && !kind && !query) setOffset(0);
      setRefreshKey((n) => n + 1);
    } catch (requestError) {
      setFormError(formatApiError(requestError));
    } finally {
      setSaving(false);
    }
  }

  async function sendFeedback(memory: LearnedMemory, rating: number, correctionText?: string) {
    try {
      const result = await api.feedback(settings, {
        question: memory.question ?? memory.content,
        answer: memory.content,
        rating,
        correction: correctionText?.trim() || undefined,
      });
      setFeedbackNotice(
        result.learned
          ? lang === 'ar' ? 'تم التقييم وتعلّم سند منه.' : 'Rated; SANAD learned from it.'
          : lang === 'ar' ? 'تم إرسال التقييم.' : 'Feedback sent.',
      );
      setCorrectionFor(null);
      setCorrection('');
      setRefreshKey((n) => n + 1);
    } catch (requestError) {
      setError(formatApiError(requestError));
    }
  }

  async function remove(memoryId: string) {
    setConfirmingId(null);
    try {
      await api.forgetMemory(settings, memoryId);
      setNotice(copy.memoryDeleted);
      setRefreshKey((n) => n + 1);
    } catch (requestError) {
      setError(formatApiError(requestError));
    }
  }

  return (
    <div className="memory-page">
      <header className="page-head">
        <div>
          <span className="eyebrow">SANAD / MEMORY</span>
          <h1>{copy.memoryTitle}</h1>
          <p>{copy.memoryLead}</p>
        </div>
        <div className="page-head__stat">
          <strong>{formatNumber(stats?.total_memories ?? total, lang)}</strong>
          <span>{copy.memoryCountLabel}</span>
        </div>
      </header>

      <div className="memory-layout">
        <aside className="card memory-teach">
          <h2>{copy.memoryTeachTitle}</h2>
          <p className="desc">{copy.memoryTeachHint}</p>

          <label htmlFor="memory-content">{copy.memoryContentLabel}</label>
          <textarea
            id="memory-content"
            value={content}
            onChange={(event) => setContent(event.target.value)}
            rows={5}
            maxLength={20000}
          />

          <label htmlFor="memory-question">
            {copy.memoryQuestionLabel} <span className="memory-optional">({copy.memoryOptional})</span>
          </label>
          <input
            id="memory-question"
            type="text"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            maxLength={2000}
          />

          <div className="grid two memory-form-grid">
            <div>
              <label htmlFor="memory-kind">{copy.memoryKindLabel}</label>
              <select
                id="memory-kind"
                value={teachKind}
                onChange={(event) => setTeachKind(event.target.value)}
              >
                {KINDS.map((id) => (
                  <option key={id} value={id}>
                    {memoryKindLabel(id, lang)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="memory-branch">{copy.memoryBranchLabel}</label>
              <select
                id="memory-branch"
                value={teachBranch}
                onChange={(event) => setTeachBranch(event.target.value)}
              >
                <option value="">{copy.memoryAllBranches}</option>
                {BRANCHES.map((id) => (
                  <option key={id} value={id}>
                    {branchLabel(id, lang)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="row memory-teach__actions">
            <button
              type="button"
              className="button button--accent"
              onClick={teach}
              disabled={!content.trim() || saving}
            >
              <SparkIcon size={15} />
              {saving ? copy.memorySaving : copy.memorySave}
            </button>
          </div>

          {notice && !formError && <div className="notice">{notice}</div>}
          {formError && <div className="error">{formError}</div>}
        </aside>

        <section className="memory-list">
          <div className="library-controls">
            <label className="search-field">
              <SearchIcon size={18} />
              <input
                type="search"
                value={query}
                onChange={(event) => {
                  setOffset(0);
                  setQuery(event.target.value);
                }}
                placeholder={copy.memorySearchPlaceholder}
                aria-label={copy.memorySearchPlaceholder}
              />
            </label>

            <div className="chip-row chip-row--scroll">
              <button
                type="button"
                className={`filter-chip ${!branch ? 'is-active' : ''}`}
                onClick={() => {
                  setOffset(0);
                  setBranch('');
                }}
              >
                {copy.memoryAllBranches}
              </button>
              {branchCounts.map(([id, count]) => (
                <button
                  key={id}
                  type="button"
                  className={`filter-chip ${branch === id ? 'is-active' : ''}`}
                  onClick={() => {
                    setOffset(0);
                    setBranch(branch === id ? '' : id);
                  }}
                >
                  {branchLabel(id, lang)}
                  <span className="filter-chip__count">{formatNumber(count, lang)}</span>
                </button>
              ))}
            </div>

            <div className="chip-row chip-row--scroll">
              <button
                type="button"
                className={`filter-chip ${!kind ? 'is-active' : ''}`}
                onClick={() => {
                  setOffset(0);
                  setKind('');
                }}
              >
                {copy.memoryAllKinds}
              </button>
              {KINDS.map((id) => (
                <button
                  key={id}
                  type="button"
                  className={`filter-chip ${kind === id ? 'is-active' : ''}`}
                  onClick={() => {
                    setOffset(0);
                    setKind(kind === id ? '' : id);
                  }}
                >
                  {memoryKindLabel(id, lang)}
                  {stats?.by_kind[id] ? (
                    <span className="filter-chip__count">
                      {formatNumber(stats.by_kind[id], lang)}
                    </span>
                  ) : null}
                </button>
              ))}
            </div>
          </div>

          {feedbackNotice && <div className="notice">{feedbackNotice}</div>}

          {error && (
            <div className="error" role="alert">
              {error}
            </div>
          )}

          {!loading && !error && items.length === 0 && (
            <div className="empty-result empty-result--page">
              <SearchIcon size={28} />
              <h2>{copy.memoryEmpty}</h2>
            </div>
          )}

          <div className="memory-items" aria-busy={loading}>
            {items.map((memory) => (
              <article key={memory.memory_id} className="memory-card">
                <div className="memory-card__top">
                  <span className={`memory-kind memory-kind--${memory.kind}`}>
                    {memoryKindLabel(memory.kind, lang)}
                  </span>
                  {memory.branch && <BranchBadge branch={memory.branch} lang={lang} />}
                  <span className="mono memory-card__id" dir="ltr">
                    {memory.memory_id}
                  </span>
                  <span className="memory-card__actions">
                    <button type="button" className="text-button memory-rate" onClick={() => sendFeedback(memory, 1)} title={lang === 'ar' ? 'أفادتني' : 'Helpful'}>
                      👍
                    </button>
                    <button type="button" className="text-button memory-rate" onClick={() => setCorrectionFor(correctionFor === memory.memory_id ? null : memory.memory_id)} title={lang === 'ar' ? 'غير صحيحة' : 'Not correct'}>
                      👎
                    </button>
                    {confirmingId === memory.memory_id ? (
                      <button
                        type="button"
                        className="text-button memory-delete memory-delete--confirm"
                        onClick={() => remove(memory.memory_id)}
                      >
                        {copy.memoryConfirmDelete}
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="text-button memory-delete"
                        onClick={() => setConfirmingId(memory.memory_id)}
                      >
                        {copy.memoryDelete}
                      </button>
                    )}
                  </span>
                </div>

                {memory.question && <h3 className="memory-card__question">{memory.question}</h3>}
                <p className="memory-card__content">{memory.content}</p>

                <div className="memory-card__meta">
                  {memory.source && (
                    <span>
                      {copy.source}: <span className="mono">{memory.source}</span>
                    </span>
                  )}
                  <span>{copy.memoryUses(memory.use_count)}</span>
                  {memory.tags.map((tag) => (
                    <span key={tag} className="memory-tag">
                      {tag}
                    </span>
                  ))}
                </div>
                {correctionFor === memory.memory_id && (
                  <div className="memory-correction">
                    <input
                      type="text"
                      value={correction}
                      onChange={(event) => setCorrection(event.target.value)}
                      placeholder={lang === 'ar' ? 'اكتب التصحيح وسيتعلمه سند…' : 'Write the correction; SANAD will learn it…'}
                    />
                    <button
                      type="button"
                      className="button button--accent"
                      disabled={!correction.trim()}
                      onClick={() => sendFeedback(memory, -1, correction)}
                    >
                      {lang === 'ar' ? 'أرسل' : 'Send'}
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>

          {total > PAGE_SIZE && (
            <div className="memory-pager">
              <button
                type="button"
                className="button button--dark"
                disabled={offset === 0 || loading}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                ‹
              </button>
              <span className="mono">
                {formatNumber(offset + 1, lang)}–{formatNumber(Math.min(offset + PAGE_SIZE, total), lang)} /{' '}
                {formatNumber(total, lang)}
              </span>
              <button
                type="button"
                className="button button--dark"
                disabled={offset + PAGE_SIZE >= total || loading}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                ›
              </button>
            </div>
          )}
        </section>
      </div>

      <section className="card memory-review">
        <h2>{lang === 'ar' ? 'مراجعة التقييمات' : 'Feedback review'}</h2>
        <p className="desc">
          {lang === 'ar'
            ? 'آخر التقييمات والتصحيحات الواردة من الطلبة والمدرسين. التصحيح يدخل الذاكرة فورًا.'
            : 'Latest ratings and corrections. A correction enters memory immediately.'}
        </p>
        {feedbackItems.length === 0 ? (
          <p className="desc">{lang === 'ar' ? 'لا توجد تقييمات بعد.' : 'No feedback yet.'}</p>
        ) : (
          <table className="memory-review__table">
            <thead>
              <tr>
                <th>{lang === 'ar' ? 'التقييم' : 'Rating'}</th>
                <th>{lang === 'ar' ? 'السؤال' : 'Question'}</th>
                <th>{lang === 'ar' ? 'النتيجة' : 'Outcome'}</th>
              </tr>
            </thead>
            <tbody>
              {feedbackItems.map((entry) => (
                <tr key={entry.feedback_id}>
                  <td>{entry.rating > 0 ? '👍' : entry.rating < 0 ? '👎' : '•'}</td>
                  <td>{entry.question}</td>
                  <td>
                    {entry.memory_id ? (
                      <span className="mono" dir="ltr">{entry.memory_id}</span>
                    ) : (
                      entry.correction || '—'
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
