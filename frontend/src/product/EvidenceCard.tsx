import { useState } from 'react';
import { sourceMeta } from '../data/sourceCatalog';
import type { Copy, Lang } from '../i18n';
import type { ExtractivePassage } from '../types';
import { BranchBadge, CopyButton, ScoreBadge } from './ui';

interface EvidenceCardProps {
  passage: ExtractivePassage;
  index: number;
  isTop?: boolean;
  lang: Lang;
  copy: Copy;
}

const COLLAPSE_AT = 420;

export default function EvidenceCard({ passage, index, isTop = false, lang, copy }: EvidenceCardProps) {
  const [expanded, setExpanded] = useState(false);
  const meta = sourceMeta(passage.source_id);
  const title = meta?.title ?? passage.source_id ?? copy.noSourceTitle;
  const citation = `${title} — ${passage.chunk_id}`;
  const text = passage.text.trim();
  const canCollapse = text.length > COLLAPSE_AT;

  return (
    <article className={`evidence-card ${isTop ? 'evidence-card--top' : ''}`}>
      <div className="evidence-card__rail" aria-hidden="true">
        <span>{String(index + 1).padStart(2, '0')}</span>
        <span className="evidence-card__rail-line" />
      </div>
      <div className="evidence-card__body">
        <header className="evidence-card__header">
          <div className="evidence-card__title-block">
            <span className="eyebrow">{isTop ? copy.topEvidence : copy.evidence}</span>
            <h3>{title}</h3>
            <div className="evidence-card__meta">
              <BranchBadge branch={passage.branch} lang={lang} />
              <span className="mono evidence-card__source-id" dir="ltr">
                {passage.source_id}
              </span>
            </div>
          </div>
          <div className="evidence-card__score">
            <span className="score-label">{copy.rankScore}</span>
            <ScoreBadge score={passage.score} label={copy.rankScoreHint} />
          </div>
        </header>

        <p className={`evidence-card__text ${canCollapse && !expanded ? 'is-collapsed' : ''}`}>
          {text || '—'}
        </p>

        {canCollapse && (
          <button
            type="button"
            className="text-button evidence-card__expand"
            onClick={() => setExpanded((value) => !value)}
          >
            {expanded ? copy.showLess : copy.showMore}
          </button>
        )}

        <footer className="evidence-card__footer">
          <span className="evidence-card__chunk mono" dir="ltr" title={passage.chunk_id}>
            {passage.chunk_id}
          </span>
          <div className="evidence-card__actions">
            <CopyButton text={text} label={copy.copy} copiedLabel={copy.copied} compact />
            <CopyButton text={citation} label={copy.copyCitation} copiedLabel={copy.copied} />
          </div>
        </footer>
      </div>
    </article>
  );
}
