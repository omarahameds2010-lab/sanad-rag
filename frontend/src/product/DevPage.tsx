import { useState } from 'react';
import type { SanadSettings } from '../api';
import type { Copy } from '../i18n';
import SettingsBar from '../components/SettingsBar';
import EvaluatePage from '../pages/EvaluatePage';
import IngestPage from '../pages/IngestPage';
import LabPage from '../pages/LabPage';
import QueryPage from '../pages/QueryPage';

type DevTab = 'query' | 'ingest' | 'evaluate' | 'lab';

const TABS: { id: DevTab; label: string }[] = [
  { id: 'query', label: 'استعلام RAG' },
  { id: 'ingest', label: 'إدخال مادة' },
  { id: 'evaluate', label: 'تقييم إجابة' },
  { id: 'lab', label: 'مختبر Benchmark' },
];

interface DevPageProps {
  settings: SanadSettings;
  copy: Copy;
  onSave: (settings: SanadSettings) => void;
  healthText: string;
}

export default function DevPage({ settings, copy, onSave, healthText }: DevPageProps) {
  const [tab, setTab] = useState<DevTab>('query');

  return (
    <div className="dev-page">
      <header className="page-head">
        <div>
          <span className="eyebrow">SANAD / DEVELOPER</span>
          <h1>{copy.labTitle}</h1>
          <p>{copy.labLead}</p>
        </div>
      </header>

      <SettingsBar settings={settings} onSave={onSave} healthText={healthText} />

      <nav className="dev-tabs" aria-label={copy.labTitle}>
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={tab === item.id ? 'is-active' : ''}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      <div className="dev-content">
        {tab === 'query' && <QueryPage settings={settings} />}
        {tab === 'ingest' && <IngestPage settings={settings} />}
        {tab === 'evaluate' && <EvaluatePage settings={settings} />}
        {tab === 'lab' && <LabPage settings={settings} />}
      </div>
    </div>
  );
}
