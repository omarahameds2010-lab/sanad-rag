import { useState } from 'react';
import type { Copy, Lang } from '../i18n';
import { branchLabel } from '../i18n';
import { ArrowUpIcon, ChevronDownIcon, SearchIcon, SlidersIcon } from './Icons';
import FiltersPanel from './FiltersPanel';

interface ComposerProps {
  lang: Lang;
  copy: Copy;
  question: string;
  onQuestionChange: (value: string) => void;
  onSubmit: () => void;
  loading: boolean;
  compact?: boolean;
  branch: string;
  onBranchChange: (value: string) => void;
  selectedSources: string[];
  onSourcesChange: (value: string[]) => void;
  topK: number;
  onTopKChange: (value: number) => void;
  rerank: boolean;
  onRerankChange: (value: boolean) => void;
  expansion: boolean;
  onExpansionChange: (value: boolean) => void;
}

export default function Composer({
  lang,
  copy,
  question,
  onQuestionChange,
  onSubmit,
  loading,
  compact = false,
  branch,
  onBranchChange,
  selectedSources,
  onSourcesChange,
  topK,
  onTopKChange,
  rerank,
  onRerankChange,
  expansion,
  onExpansionChange,
}: ComposerProps) {
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);

  const filterCount = (branch ? 1 : 0) + (selectedSources.length ? 1 : 0);

  function clearFilters() {
    onBranchChange('');
    onSourcesChange([]);
  }

  return (
    <form
      className={`composer ${loading ? 'composer--loading' : ''} ${compact ? 'composer--compact' : ''}`}
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <div className="composer__topline">
        <span className="composer__prompt-label">
          <SearchIcon size={15} />
          {copy.ask}
        </span>
        <span className="composer__hint">Enter ↵</span>
      </div>
      <textarea
        className="composer__input"
        value={question}
        onChange={(event) => onQuestionChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            onSubmit();
          }
        }}
        placeholder={copy.composerPlaceholder}
        rows={compact ? 2 : 3}
        maxLength={2000}
        aria-label={copy.composerPlaceholder}
      />
      <div className="composer__toolbar">
        <div className="composer__toolbar-left">
          <button
            type="button"
            className={`tool-button ${filterCount ? 'tool-button--active' : ''}`}
            onClick={() => setFiltersOpen((open) => !open)}
            aria-expanded={filtersOpen}
          >
            <SlidersIcon size={16} />
            {copy.filters}
            {filterCount > 0 && <span className="tool-button__count">{filterCount}</span>}
          </button>
          {branch && (
            <span className="active-filter">
              {branchLabel(branch, lang)}
              <button
                type="button"
                className="active-filter__clear"
                onClick={() => onBranchChange('')}
                aria-label={copy.clearFilters}
              >
                ×
              </button>
            </span>
          )}
          {selectedSources.length > 0 && (
            <span className="active-filter">
              {copy.selectedSources(selectedSources.length)}
              <button
                type="button"
                className="active-filter__clear"
                onClick={() => onSourcesChange([])}
                aria-label={copy.clearFilters}
              >
                ×
              </button>
            </span>
          )}
          <button
            type="button"
            className="tool-button tool-button--ghost"
            onClick={() => setAdvancedOpen((open) => !open)}
            aria-expanded={advancedOpen}
          >
            {copy.advanced}
            <ChevronDownIcon size={14} className={advancedOpen ? 'rotate-180' : ''} />
          </button>
        </div>
        <button type="submit" className="button button--accent composer__submit" disabled={loading || !question.trim()}>
          <span>{loading ? copy.asking : copy.ask}</span>
          <ArrowUpIcon size={17} />
        </button>
      </div>

      {advancedOpen && (
        <div className="advanced-panel">
          <label className="advanced-field">
            <span>{copy.topK}</span>
            <select value={topK} onChange={(event) => onTopKChange(Number(event.target.value))}>
              {[3, 5, 8, 10, 15].map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>
          <label className="switch-field">
            <input type="checkbox" checked={rerank} onChange={(event) => onRerankChange(event.target.checked)} />
            <span>
              <strong>{copy.rerank}</strong>
              <small>{copy.rerankHint}</small>
            </span>
          </label>
          <label className="switch-field">
            <input
              type="checkbox"
              checked={expansion}
              onChange={(event) => onExpansionChange(event.target.checked)}
            />
            <span>
              <strong>{copy.expansion}</strong>
              <small>{copy.expansionHint}</small>
            </span>
          </label>
        </div>
      )}

      {filtersOpen && (
        <FiltersPanel
          lang={lang}
          copy={copy}
          branch={branch}
          selectedSources={selectedSources}
          onBranchChange={onBranchChange}
          onSourcesChange={onSourcesChange}
          onClear={clearFilters}
          onClose={() => setFiltersOpen(false)}
        />
      )}
    </form>
  );
}
