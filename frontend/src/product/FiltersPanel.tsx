import { useMemo, useState } from 'react';
import { SOURCE_LIST } from '../data/sourceCatalog';
import type { Copy, Lang } from '../i18n';
import { branchLabel, formatNumber } from '../i18n';
import { SearchIcon, XIcon } from './Icons';

interface FiltersPanelProps {
  lang: Lang;
  copy: Copy;
  branch: string;
  selectedSources: string[];
  onBranchChange: (branch: string) => void;
  onSourcesChange: (sources: string[]) => void;
  onClear: () => void;
  onClose: () => void;
}

export default function FiltersPanel({
  lang,
  copy,
  branch,
  selectedSources,
  onBranchChange,
  onSourcesChange,
  onClear,
  onClose,
}: FiltersPanelProps) {
  const [sourceQuery, setSourceQuery] = useState('');

  const branchCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const source of SOURCE_LIST) {
      counts.set(source.branch, (counts.get(source.branch) ?? 0) + 1);
    }
    return counts;
  }, []);

  const branches = useMemo(
    () => Array.from(branchCounts.entries()).sort((a, b) => b[1] - a[1]),
    [branchCounts],
  );

  const visibleSources = useMemo(() => {
    const needle = sourceQuery.trim().toLowerCase();
    return SOURCE_LIST.filter((source) => {
      if (branch && source.branch !== branch) return false;
      if (!needle) return true;
      return (
        source.title.toLowerCase().includes(needle) ||
        source.id.toLowerCase().includes(needle) ||
        branchLabel(source.branch, lang).toLowerCase().includes(needle)
      );
    });
  }, [branch, lang, sourceQuery]);

  function toggleSource(id: string) {
    onSourcesChange(
      selectedSources.includes(id)
        ? selectedSources.filter((sourceId) => sourceId !== id)
        : [...selectedSources, id],
    );
  }

  return (
    <div className="filter-panel" role="dialog" aria-label={copy.filters}>
      <div className="filter-panel__head">
        <div>
          <p className="eyebrow">{copy.filters}</p>
          <h3>{copy.sourceFilter}</h3>
        </div>
        <button type="button" className="icon-button" onClick={onClose} aria-label={copy.close}>
          <XIcon size={18} />
        </button>
      </div>

      <div className="filter-panel__section">
        <div className="filter-label-row">
          <span>{copy.branch}</span>
          <span className="filter-count">{formatNumber(branches.length, lang)}</span>
        </div>
        <div className="chip-row">
          <button
            type="button"
            className={`filter-chip ${!branch ? 'is-active' : ''}`}
            onClick={() => onBranchChange('')}
          >
            {copy.allBranches}
          </button>
          {branches.map(([id, count]) => (
            <button
              key={id}
              type="button"
              className={`filter-chip ${branch === id ? 'is-active' : ''}`}
              onClick={() => onBranchChange(branch === id ? '' : id)}
            >
              {branchLabel(id, lang)}
              <span className="filter-chip__count">{formatNumber(count, lang)}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="filter-panel__section filter-panel__section--sources">
        <div className="filter-label-row">
          <span>{copy.sources}</span>
          <span className="filter-count">{formatNumber(visibleSources.length, lang)}</span>
        </div>
        <label className="search-field search-field--small">
          <SearchIcon size={16} />
          <input
            type="search"
            value={sourceQuery}
            onChange={(event) => setSourceQuery(event.target.value)}
            placeholder={copy.searchSources}
            aria-label={copy.searchSources}
          />
        </label>
        <div className="source-checklist">
          {visibleSources.map((source) => (
            <label key={source.id} className={`source-check ${selectedSources.includes(source.id) ? 'is-selected' : ''}`}>
              <input
                type="checkbox"
                checked={selectedSources.includes(source.id)}
                onChange={() => toggleSource(source.id)}
              />
              <span className="source-check__body">
                <span className="source-check__title">{source.title}</span>
                <span className="source-check__meta">
                  <span className="mono" dir="ltr">
                    {source.id}
                  </span>
                  <span>{branchLabel(source.branch, lang)}</span>
                </span>
              </span>
            </label>
          ))}
          {!visibleSources.length && <p className="muted small">{copy.libraryEmpty}</p>}
        </div>
      </div>

      <div className="filter-panel__foot">
        <span className="muted small">
          {selectedSources.length ? copy.selectedSources(selectedSources.length) : copy.allSources}
        </span>
        <div className="filter-panel__actions">
          <button type="button" className="text-button" onClick={onClear}>
            {copy.clearFilters}
          </button>
          <button type="button" className="button button--dark" onClick={onClose}>
            {copy.close}
          </button>
        </div>
      </div>
    </div>
  );
}
