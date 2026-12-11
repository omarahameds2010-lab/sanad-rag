import { useCallback, useEffect, useState } from 'react';
import { api, loadSettings, saveSettings, type SanadSettings } from './api';
import { COPY, type Lang } from './i18n';
import type { HealthResponse } from './types';
import AboutPage from './product/AboutPage';
import AskPage from './product/AskPage';
import ChatPage from './product/ChatPage';
import DevPage from './product/DevPage';
import LibraryPage from './product/LibraryPage';
import MemoryPage from './product/MemoryPage';
import { StatusDot } from './product/ui';

type View = 'ask' | 'chat' | 'library' | 'memory' | 'about' | 'lab';

const LANG_KEY = 'sanad-lang';
const REPO_URL = 'https://github.com/omarahameds2010-lab/sanad-rag';

function loadLang(): Lang {
  try {
    const stored = localStorage.getItem(LANG_KEY);
    return stored === 'en' ? 'en' : 'ar';
  } catch {
    return 'ar';
  }
}

export default function App() {
  const [view, setView] = useState<View>('ask');
  const [lang, setLang] = useState<Lang>(loadLang);
  const [settings, setSettings] = useState<SanadSettings>(loadSettings);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [initialSource, setInitialSource] = useState<{ id: string; nonce: number } | null>(null);

  const copy = COPY[lang];

  const refreshHealth = useCallback(async () => {
    try {
      const response = await api.health(settings);
      setHealth(response);
    } catch {
      setHealth(null);
    }
  }, [settings]);

  useEffect(() => {
    refreshHealth();
    const timer = window.setInterval(refreshHealth, 30000);
    return () => window.clearInterval(timer);
  }, [refreshHealth]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    try {
      localStorage.setItem(LANG_KEY, lang);
    } catch {
      // Language persistence is optional.
    }
  }, [lang]);

  function onSaveSettings(next: SanadSettings) {
    setSettings(next);
    saveSettings(next);
    refreshHealth();
  }

  function onAskSource(sourceId: string) {
    setInitialSource({ id: sourceId, nonce: Date.now() });
    setView('ask');
  }

  const statusState = health === null ? 'bad' : health.status === 'ok' ? 'ok' : 'warn';
  const statusLabel =
    health === null
      ? copy.statusOffline
      : health.status === 'ok'
        ? copy.statusOnline
        : copy.statusDegraded;

  const navItems: { id: View; label: string }[] = [
    { id: 'ask', label: copy.navAsk },
    { id: 'chat', label: copy.navChat },
    { id: 'library', label: copy.navLibrary },
    { id: 'memory', label: copy.navMemory },
    { id: 'about', label: copy.navAbout },
    { id: 'lab', label: copy.navLab },
  ];

  return (
    <div className="app" dir={lang === 'ar' ? 'rtl' : 'ltr'}>
      <a className="skip-link" href="#main-content">
        {copy.navAsk}
      </a>

      <header className="site-header">
        <div className="site-header__inner">
          <button type="button" className="brand" onClick={() => setView('ask')} aria-label={copy.brand}>
            <span className="brand-mark" aria-hidden="true">
              س
            </span>
            <span className="brand-copy">
              <strong>{copy.brand}</strong>
              <span>{copy.brandTagline}</span>
            </span>
          </button>

          <nav className="site-nav" aria-label={copy.brand}>
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                className={view === item.id ? 'is-active' : ''}
                onClick={() => setView(item.id)}
                aria-current={view === item.id ? 'page' : undefined}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <div className="site-actions">
            <span className={`status-pill status-pill--${statusState}`} role="status" aria-live="polite">
              <StatusDot state={statusState} />
              <span>{statusLabel}</span>
            </span>
            <button
              type="button"
              className="language-toggle"
              onClick={() => setLang(lang === 'ar' ? 'en' : 'ar')}
              aria-label={copy.language}
            >
              {copy.language}
            </button>
          </div>
        </div>
      </header>

      <main id="main-content" className="site-main">
        {view === 'ask' && (
          <AskPage
            settings={settings}
            lang={lang}
            copy={copy}
            health={health}
            initialSource={initialSource}
          />
        )}
        {view === 'chat' && <ChatPage settings={settings} lang={lang} copy={copy} />}
        {view === 'library' && <LibraryPage lang={lang} copy={copy} onAskSource={onAskSource} />}
        {view === 'memory' && <MemoryPage settings={settings} lang={lang} copy={copy} />}
        {view === 'about' && <AboutPage lang={lang} copy={copy} />}
        {view === 'lab' && (
          <DevPage
            settings={settings}
            copy={copy}
            onSave={onSaveSettings}
            healthText={statusLabel}
          />
        )}
      </main>

      <footer className="site-footer">
        <div className="site-footer__inner">
          <p>{copy.footerNote}</p>
          <div className="site-footer__meta">
            <span>{copy.footerLicense}</span>
            <a href="/api/docs" target="_blank" rel="noreferrer">
              {copy.apiDocs}
            </a>
            <a href={REPO_URL} target="_blank" rel="noreferrer">
              {copy.github}
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
