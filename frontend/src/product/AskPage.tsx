import { useEffect, useMemo, useState } from 'react';
import { api, formatApiError, type SanadSettings } from '../api';
import { SOURCE_LIST, sourceMeta } from '../data/sourceCatalog';
import type { Copy, Lang } from '../i18n';
import { branchLabel, formatNumber } from '../i18n';
import type { ExtractiveResponse, HealthResponse } from '../types';
import Composer from './Composer';
import EvidenceCard from './EvidenceCard';
import { BookIcon, CompassIcon, LayersIcon, SearchIcon, SparkIcon } from './Icons';
import { BranchBadge, CopyButton } from './ui';

interface AskPageProps {
  settings: SanadSettings;
  lang: Lang;
  copy: Copy;
  health: HealthResponse | null;
  initialSource: { id: string; nonce: number } | null;
}

interface SourceGroup {
  id: string;
  title: string;
  branch: string;
  count: number;
}

export default function AskPage({ settings, lang, copy, health, initialSource }: AskPageProps) {
  const [question, setQuestion] = useState('');
  const [branch, setBranch] = useState('');
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [topK, setTopK] = useState(5);
  const [rerank, setRerank] = useState(false);
  const [expansion, setExpansion] = useState(false);
  const [result, setResult] = useState<ExtractiveResponse | null>(null);
  const [lastQuery, setLastQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!initialSource?.id) return;
    setSelectedSources([initialSource.id]);
    setQuestion('');
    setResult(null);
    setError('');
    setLastQuery('');
  }, [initialSource?.nonce, initialSource?.id]);

  const sourceCount = SOURCE_LIST.length;
  const branchCount = useMemo(() => new Set(SOURCE_LIST.map((source) => source.branch)).size, []);
  const hasTurn = Boolean(lastQuery);
  const activeFilterCount = (branch ? 1 : 0) + (selectedSources.length ? 1 : 0);
  const showIndexNotice = health !== null && !health.qdrant_ok;

  // Learned memories are evidence too, but they come from SANAD's own
  // taught memory rather than the document index, so they are shown first
  // and labelled distinctly.
  const displayPassages = useMemo(
    () => [...(result?.learned_passages ?? []), ...(result?.passages ?? [])],
    [result],
  );
  const passageTitle = (sourceId: string) =>
    sourceMeta(sourceId)?.title ??
    (sourceId === 'learned-memory' ? (lang === 'ar' ? 'ذاكرة سند' : 'SANAD memory') : sourceId);

  const sourceGroups = useMemo<SourceGroup[]>(() => {
    const groups = new Map<string, SourceGroup>();
    for (const passage of displayPassages) {
      const existing = groups.get(passage.source_id);
      if (existing) {
        existing.count += 1;
        continue;
      }
      groups.set(passage.source_id, {
        id: passage.source_id,
        title: passageTitle(passage.source_id),
        branch: passage.branch,
        count: 1,
      });
    }
    return Array.from(groups.values()).sort((a, b) => b.count - a.count);
  }, [displayPassages]);

  const branchCountInResult = useMemo(
    () => new Set(displayPassages.map((passage) => passage.branch)).size,
    [displayPassages],
  );

  const citationText = useMemo(
    () => displayPassages.map((passage) => `${passageTitle(passage.source_id)} — ${passage.chunk_id}`).join('\n'),
    [displayPassages],
  );

  async function run(query?: string) {
    const clean = (query ?? question).trim();
    if (!clean || loading) return;

    setQuestion(clean);
    setLastQuery(clean);
    setResult(null);
    setError('');
    setLoading(true);
    try {
      const response = await api.queryExtractive(settings, {
        question: clean,
        top_k: topK,
        chunker_type: 'structured',
        enable_reranking: rerank,
        enable_query_expansion: expansion,
        branch: branch || undefined,
        source_ids: selectedSources.length ? selectedSources : undefined,
      });
      setResult(response);
    } catch (requestError) {
      setError(formatApiError(requestError));
    } finally {
      setLoading(false);
    }
  }

  function clearFilters() {
    setBranch('');
    setSelectedSources([]);
  }

  return (
    <div className={`ask-page ${hasTurn ? 'ask-page--thread' : ''}`}>
      {!hasTurn && (
        <section className="hero">
          <div className="hero__copy">
            <span className="hero__eyebrow">
              <SparkIcon size={16} />
              {copy.heroEyebrow}
            </span>
            <h1>{copy.heroTitle}</h1>
            <p className="hero__lead">{copy.heroLead}</p>
            <div className="hero__stats">
              <span>
                <strong>{formatNumber(sourceCount, lang)}</strong>
                {copy.heroSourcesUnit}
              </span>
              <span>
                <strong>{formatNumber(branchCount, lang)}</strong>
                {copy.heroBranchesUnit}
              </span>
              <span className="hero__stat-note">{copy.methodNoLlm}</span>
            </div>
            <div className="suggestions">
              <span className="suggestions__label">{copy.suggestionLabel}</span>
              <div className="suggestions__row">
                {copy.suggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    className="suggestion-chip"
                    onClick={() => run(suggestion)}
                    disabled={loading}
                  >
                    <SearchIcon size={14} />
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          </div>
          <div className="hero__folio" aria-hidden="true">
            <div className="folio__top">
              <span>SANAD / INDEX</span>
              <span>{formatNumber(sourceCount, lang)}</span>
            </div>
            <div className="folio__mark">س</div>
            <div className="folio__bottom">
              <span>{copy.heroSources(sourceCount)}</span>
              <span>{copy.heroBranches(branchCount)}</span>
            </div>
            <div className="folio__lines">
              <span />
              <span />
              <span />
              <span />
            </div>
          </div>
        </section>
      )}

      <Composer
        lang={lang}
        copy={copy}
        question={question}
        onQuestionChange={setQuestion}
        onSubmit={() => run()}
        loading={loading}
        compact={hasTurn}
        branch={branch}
        onBranchChange={setBranch}
        selectedSources={selectedSources}
        onSourcesChange={setSelectedSources}
        topK={topK}
        onTopKChange={setTopK}
        rerank={rerank}
        onRerankChange={setRerank}
        expansion={expansion}
        onExpansionChange={setExpansion}
      />

      {showIndexNotice && (
        <div className="inline-notice" role="status">
          <span className="status-dot status-dot--warn" />
          {copy.indexNotice}
        </div>
      )}

      {!hasTurn && (
        <section className="principles" aria-label={copy.methodology}>
          <article className="principle-card">
            <span className="principle-card__number">01</span>
            <CompassIcon size={20} />
            <h2>{copy.aboutEvidenceTitle}</h2>
            <p>{copy.aboutEvidenceText}</p>
          </article>
          <article className="principle-card">
            <span className="principle-card__number">02</span>
            <LayersIcon size={20} />
            <h2>{copy.methodStructured}</h2>
            <p>{copy.whyText}</p>
          </article>
          <article className="principle-card">
            <span className="principle-card__number">03</span>
            <BookIcon size={20} />
            <h2>{copy.aboutLimitsTitle}</h2>
            <p>{copy.aboutLimitsText}</p>
          </article>
        </section>
      )}

      {hasTurn && (
        <section className="thread" aria-live="polite">
          <div className="turn turn--user">
            <div className="turn__label">{copy.you}</div>
            <p>{lastQuery}</p>
          </div>

          <div className="turn turn--assistant">
            <div className="assistant-head">
              <span className="assistant-avatar">س</span>
              <div className="assistant-head__text">
                <strong>{copy.assistant}</strong>
                <span>{copy.retrievalResult}</span>
              </div>
              {result && <span className="assistant-head__time">{copy.retrievalTime(result.retrieval_ms)}</span>}
            </div>

            {loading && <LoadingEvidence copy={copy} />}

            {!loading && error && (
              <div className="result-error" role="alert">
                <CompassIcon size={22} />
                <div>
                  <h2>{copy.errorTitle}</h2>
                  <p>{error}</p>
                  <button type="button" className="button button--dark" onClick={() => run(lastQuery)}>
                    {copy.retry}
                  </button>
                </div>
              </div>
            )}

            {!loading && !error && result && displayPassages.length === 0 && (
              <div className="empty-result">
                <BookIcon size={28} />
                <h2>{copy.noResults}</h2>
                <p>{copy.noResultsHint}</p>
                {activeFilterCount > 0 && (
                  <button type="button" className="text-button" onClick={clearFilters}>
                    {copy.clearFilters}
                  </button>
                )}
              </div>
            )}

            {!loading && !error && result && displayPassages.length > 0 && (
              <div className="result">
                <div className="result__toolbar">
                  <div>
                    <span className="eyebrow">{copy.retrievalResult}</span>
                    <h2>{copy.evidenceCount(displayPassages.length)}</h2>
                    <p className="result__meta">
                      {copy.retrievalTime(result.retrieval_ms)}
                      <span>·</span>
                      {copy.uniqueSources(sourceGroups.length)}
                      <span>·</span>
                      {copy.branches(branchCountInResult)}
                    </p>
                    {(branch || selectedSources.length > 0) && (
                      <div className="result__scope">
                        {branch && <BranchBadge branch={branch} lang={lang} />}
                        {selectedSources.length > 0 && (
                          <span className="scope-chip">{copy.selectedSources(selectedSources.length)}</span>
                        )}
                      </div>
                    )}
                  </div>
                  <CopyButton
                    text={citationText}
                    label={copy.copyAllCitations}
                    copiedLabel={copy.copied}
                    className="copy-button--outline"
                  />
                </div>

                <div className="result__grid">
                  <div className="evidence-list">
                    {displayPassages.map((passage, index) => (
                      <EvidenceCard
                        key={`${passage.chunk_id}-${index}`}
                        passage={passage}
                        index={index}
                        isTop={index === 0}
                        lang={lang}
                        copy={copy}
                      />
                    ))}
                    <p className="fine-print">{copy.rankScoreHint}</p>
                    <details className="why-box">
                      <summary>{copy.why}</summary>
                      <p>{copy.whyText}</p>
                    </details>
                  </div>

                  <aside className="result-aside">
                    <section className="side-card">
                      <h3>{copy.summary}</h3>
                      <dl className="summary-list">
                        <div>
                          <dt>{copy.evidenceLabel}</dt>
                          <dd>{formatNumber(displayPassages.length, lang)}</dd>
                        </div>
                        <div>
                          <dt>{copy.sources}</dt>
                          <dd>{formatNumber(sourceGroups.length, lang)}</dd>
                        </div>
                        <div>
                          <dt>{copy.branch}</dt>
                          <dd>{formatNumber(branchCountInResult, lang)}</dd>
                        </div>
                        <div>
                          <dt>{copy.latency}</dt>
                          <dd>{copy.retrievalTime(result.retrieval_ms)}</dd>
                        </div>
                      </dl>
                    </section>

                    <section className="side-card">
                      <h3>{copy.sourcesInResult}</h3>
                      <ul className="result-sources">
                        {sourceGroups.map((source) => (
                          <li key={source.id}>
                            <div>
                              <span>{source.title}</span>
                              <span className="mono" dir="ltr">
                                {source.id}
                              </span>
                            </div>
                            <span className="result-source-count">{formatNumber(source.count, lang)}</span>
                          </li>
                        ))}
                      </ul>
                    </section>

                    <section className="side-card side-card--method">
                      <h3>{copy.methodology}</h3>
                      <p>{copy.methodologyText}</p>
                      <ul className="method-list">
                        <li>{copy.methodHybrid}</li>
                        <li>{copy.methodStructured}</li>
                        <li>{copy.methodNoLlm}</li>
                      </ul>
                    </section>
                  </aside>
                </div>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

function LoadingEvidence({ copy }: { copy: Copy }) {
  return (
    <div className="loading-evidence" role="status">
      <div className="loading-evidence__head">
        <span className="loading-dots" aria-hidden="true">
          <span />
          <span />
          <span />
        </span>
        <span>{copy.asking}</span>
      </div>
      <div className="skeleton-card">
        <span className="skeleton skeleton--title" />
        <span className="skeleton skeleton--line" />
        <span className="skeleton skeleton--line" />
        <span className="skeleton skeleton--line skeleton--short" />
      </div>
      <div className="skeleton-card skeleton-card--muted">
        <span className="skeleton skeleton--title" />
        <span className="skeleton skeleton--line" />
        <span className="skeleton skeleton--line skeleton--short" />
      </div>
    </div>
  );
}
