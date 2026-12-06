import { useState } from 'react';
import type { SanadSettings } from '../api';

interface Props {
  settings: SanadSettings;
  onSave: (s: SanadSettings) => void;
  healthText: string;
}

/**
 * Developer-only connection panel. It intentionally has no API-key field:
 * the key is injected by the server-side proxy, never stored in the browser.
 */
export default function SettingsBar({ settings, onSave, healthText }: Props) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(settings);

  return (
    <div className="card">
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div style={{ fontSize: 13 }}>
          <strong>الاتصال:</strong> <span className="mono">{settings.baseUrl}</span>
          {' · '}
          <span>{healthText}</span>
        </div>
        <button
          className="ghost"
          onClick={() => {
            setDraft(settings);
            setOpen(!open);
          }}
        >
          {open ? 'إغلاق الإعدادات' : 'إعدادات الاتصال'}
        </button>
      </div>
      {open && (
        <div style={{ marginTop: 12 }}>
          <div className="grid two">
            <div>
              <label>عنوان الـ API / Proxy</label>
              <input
                type="text"
                value={draft.baseUrl}
                dir="ltr"
                onChange={(e) => setDraft({ ...draft, baseUrl: e.target.value })}
                placeholder="/api"
              />
            </div>
            <div>
              <label>Tenant ID</label>
              <input
                type="text"
                value={draft.tenantId}
                dir="ltr"
                onChange={(e) => setDraft({ ...draft, tenantId: e.target.value })}
              />
            </div>
          </div>
          <div className="row" style={{ marginTop: 10 }}>
            <button
              className="primary"
              onClick={() => {
                onSave(draft);
                setOpen(false);
              }}
            >
              حفظ
            </button>
            <span style={{ fontSize: 12, color: '#6b7280' }}>
              مفتاح API يُحقن من الـ proxy على الخادم، ولا يُحفظ في المتصفح.
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
