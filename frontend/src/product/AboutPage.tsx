import { SOURCE_LIST } from '../data/sourceCatalog';
import type { Copy, Lang } from '../i18n';
import { formatNumber } from '../i18n';
import { ExternalIcon, SparkIcon } from './Icons';

interface AboutPageProps {
  lang: Lang;
  copy: Copy;
}

const REPO_URL = 'https://github.com/omarahameds2010-lab/sanad-rag';

export default function AboutPage({ lang, copy }: AboutPageProps) {
  return (
    <div className="about-page">
      <header className="page-head">
        <div>
          <span className="eyebrow">SANAD / METHOD</span>
          <h1>{copy.aboutTitle}</h1>
          <p>{copy.aboutLead}</p>
        </div>
        <div className="page-head__stat">
          <strong>{formatNumber(SOURCE_LIST.length, lang)}</strong>
          <span>{copy.heroSourcesUnit}</span>
        </div>
      </header>

      <section className="about-hero">
        <div className="about-hero__mark">
          <SparkIcon size={22} />
        </div>
        <div>
          <span className="eyebrow">{copy.aboutEvidenceTitle}</span>
          <h2>{copy.aboutEvidenceText}</h2>
        </div>
      </section>

      <div className="about-grid">
        <section className="about-card about-card--wide">
          <span className="about-card__number">01</span>
          <h2>{copy.aboutLicenseTitle}</h2>
          <div className="license-split">
            <div>
              <span className="license-label">CODE</span>
              <p>{copy.aboutCodeLicense}</p>
              <a className="text-link" href={`${REPO_URL}/blob/main/LICENSE`} target="_blank" rel="noreferrer">
                LICENSE
                <ExternalIcon size={14} />
              </a>
            </div>
            <div>
              <span className="license-label">CORPUS</span>
              <p>{copy.aboutCorpusLicense}</p>
              <a
                className="text-link"
                href="https://creativecommons.org/licenses/by-nc-sa/4.0/"
                target="_blank"
                rel="noreferrer"
              >
                CC BY-NC-SA 4.0
                <ExternalIcon size={14} />
              </a>
            </div>
          </div>
        </section>

        <section className="about-card">
          <span className="about-card__number">02</span>
          <h2>{copy.aboutLimitsTitle}</h2>
          <p>{copy.aboutLimitsText}</p>
        </section>

        <section className="about-card">
          <span className="about-card__number">03</span>
          <h2>{copy.methodology}</h2>
          <p>{copy.methodologyText}</p>
          <ul className="method-list">
            <li>{copy.methodHybrid}</li>
            <li>{copy.methodStructured}</li>
            <li>{copy.methodNoLlm}</li>
          </ul>
        </section>

        <section className="about-card about-card--links">
          <span className="about-card__number">04</span>
          <h2>{copy.aboutLinksTitle}</h2>
          <div className="about-links">
            <a className="text-link" href="/api/docs" target="_blank" rel="noreferrer">
              {copy.apiDocs}
              <ExternalIcon size={14} />
            </a>
            <a className="text-link" href={REPO_URL} target="_blank" rel="noreferrer">
              {copy.github}
              <ExternalIcon size={14} />
            </a>
          </div>
        </section>
      </div>
    </div>
  );
}
