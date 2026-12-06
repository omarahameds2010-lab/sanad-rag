import { useMemo, useState } from 'react';
import { SOURCE_LIST } from '../data/sourceCatalog';
import type { Copy, Lang } from '../i18n';
import { branchLabel, formatNumber } from '../i18n';
import { ArrowUpIcon, SearchIcon } from './Icons';
import { BranchBadge } from './ui';

interface LibraryPageProps {
  lang: Lang;
  copy: Copy;
  onAskSource: (sourceId: string) => void;
}

export default function LibraryPage({ lang, copy, onAskSource }: LibraryPageProps) {
  const [query, setQuery] = useState('');
  const [branch, setBranch] = useState('');

  const branchCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const source of SOURCE_LIST) {
      counts.set(source.branch, (counts.get(source.branch) ?? 0) + 1);
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, []);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return SOURCE_LIST.filter((source) => {
      if (branch && source.branch !== branch) return false;
      if (!needle) return true;
      return (
        source.title.toLowerCase().includes(needle) ||
        source.id.toLowerCase().includes(needle) ||
        branchLabel(source.branch, lang).toLowerCase().includes(needle)
      );
    });
  }, [branch, lang, query]);

  const grouped = useMemo(() => {
    const groups = new Map<string, typeof filtered>();
    for (const source of filtered) {
      const current = groups.get(source.branch) ?? [];
      current.push(source);
      groups.set(source.branch, current);
    }
    return Array.from(groups.entries()).sort((a, b) => b[1].length - a[1].length);
  }, [filtered]);

  return (
    <div className="library-page">
      <header className="page-head">
        <div>
          <span className="eyebrow">SANAD / LIBRARY</span>
          <h1>{copy.libraryTitle}</h1>
          <p>{copy.libraryLead}</p>
        </div>
        <div className="page-head__stat">
          <strong>{formatNumber(SOURCE_LIST.length, lang)}</strong>
          <span>{copy.libraryCountLabel}</span>
        </div>
      </header>

      <div className="library-controls">
        <label className="search-field">
          <SearchIcon size={18} />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={copy.librarySearch}
            aria-label={copy.librarySearch}
          />
        </label>
        <div className="chip-row chip-row--scroll">
          <button
            type="button"
            className={`filter-chip ${!branch ? 'is-active' : ''}`}
            onClick={() => setBranch('')}
          >
            {copy.allBranches}
          </button>
          {branchCounts.map(([id, count]) => (
            <button
              key={id}
              type="button"
              className={`filter-chip ${branch === id ? 'is-active' : ''}`}
              onClick={() => setBranch(branch === id ? '' : id)}
            >
              {branchLabel(id, lang)}
              <span className="filter-chip__count">{formatNumber(count, lang)}</span>
            </button>
          ))}
        </div>
      </div>

      {!filtered.length && (
        <div className="empty-result empty-result--page">
          <SearchIcon size={28} />
          <h2>{copy.libraryEmpty}</h2>
          <p>{copy.librarySearch}</p>
        </div>
      )}

      <div className="library-groups">
        {grouped.map(([branchId, sources]) => (
          <section key={branchId} className="library-group">
            <div className="library-group__head">
              <h2>{branchLabel(branchId, lang)}</h2>
              <span>{formatNumber(sources.length, lang)}</span>
            </div>
            <div className="library-grid">
              {sources.map((source) => (
                <article key={source.id} className="library-card">
                  <div className="library-card__top">
                    <span className="mono" dir="ltr">
                      {source.id}
                    </span>
                    <BranchBadge branch={source.branch} lang={lang} />
                  </div>
                  <h3>{source.title}</h3>
                  <div className="library-card__meta">
                    <span>
                      {formatNumber(source.chars, lang)} {copy.chars}
                    </span>
                  </div>
                  <button
                    type="button"
                    className="text-button library-card__ask"
                    onClick={() => onAskSource(source.id)}
                  >
                    {copy.ask}
                    <ArrowUpIcon size={15} />
                  </button>
                </article>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
