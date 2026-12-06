import { useEffect, useState } from 'react';
import { CopyIcon, CheckIcon } from './Icons';
import type { Lang } from '../i18n';
import { branchLabel } from '../i18n';

export function useCopy() {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 1800);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const area = document.createElement('textarea');
      area.value = text;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      document.execCommand('copy');
      document.body.removeChild(area);
    }
    setCopied(true);
  }

  return { copied, copy };
}

interface CopyButtonProps {
  text: string;
  label: string;
  copiedLabel: string;
  className?: string;
  compact?: boolean;
}

export function CopyButton({ text, label, copiedLabel, className = '', compact = false }: CopyButtonProps) {
  const { copied, copy } = useCopy();
  return (
    <button
      type="button"
      className={`copy-button ${compact ? 'copy-button--compact' : ''} ${className}`}
      onClick={() => copy(text)}
      title={copied ? copiedLabel : label}
      aria-label={copied ? copiedLabel : label}
    >
      {copied ? <CheckIcon size={15} /> : <CopyIcon size={15} />}
      {!compact && <span>{copied ? copiedLabel : label}</span>}
    </button>
  );
}

export function BranchBadge({ branch, lang }: { branch: string; lang: Lang }) {
  return <span className={`branch-badge branch-badge--${branch}`}>{branchLabel(branch, lang)}</span>;
}

export function ScoreBadge({ score, label }: { score: number; label: string }) {
  const safe = Number.isFinite(score) ? score : 0;
  return (
    <span className="score-badge" title={label}>
      <span className="score-badge__dot" aria-hidden="true" />
      <span className="mono">{safe.toFixed(3)}</span>
    </span>
  );
}

export function StatusDot({ state }: { state: 'ok' | 'warn' | 'bad' | 'checking' }) {
  return <span className={`status-dot status-dot--${state}`} aria-hidden="true" />;
}
