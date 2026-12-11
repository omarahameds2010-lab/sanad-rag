import { useEffect, useMemo, useRef, useState } from 'react';
import { api, formatApiError, type SanadSettings } from '../api';
import { SOURCE_LIST, sourceMeta } from '../data/sourceCatalog';
import type { Copy, Lang } from '../i18n';
import { branchLabel } from '../i18n';
import type { ChatResponse, ChatUserRole } from '../types';
import { ArrowUpIcon, BookIcon, LayersIcon, SparkIcon } from './Icons';

interface ChatPageProps {
  settings: SanadSettings;
  lang: Lang;
  copy: Copy;
}

interface ChatTurn {
  id: number;
  role: 'user' | 'assistant';
  /** User message text, or the assistant error message. */
  text?: string;
  response?: ChatResponse;
  error?: string;
  /** The question this assistant turn answers, kept for retry. */
  question?: string;
}

function chunkSourceTitle(chunkId: string): string | null {
  const sourceId = chunkId.split('::')[0];
  return sourceMeta(sourceId)?.title ?? null;
}

export default function ChatPage({ settings, lang, copy }: ChatPageProps) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState('');
  const [role, setRole] = useState<ChatUserRole>('student');
  const [branch, setBranch] = useState('');
  const [loading, setLoading] = useState(false);
  const idRef = useRef(1);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const branches = useMemo(
    () => Array.from(new Set(SOURCE_LIST.map((source) => source.branch))),
    [],
  );

  useEffect(() => {
    if (!turns.length && !loading) return;
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [turns, loading]);

  async function send(text: string, options: { appendUser?: boolean; replaceId?: number } = {}) {
    const clean = text.trim();
    if (!clean || loading) return;
    const { appendUser = true, replaceId } = options;

    setDraft('');
    setLoading(true);
    setTurns((prev) => [
      ...prev.filter((turn) => turn.id !== replaceId),
      ...(appendUser ? [{ id: idRef.current++, role: 'user' as const, text: clean }] : []),
    ]);

    try {
      const response = await api.chat(settings, {
        question: clean,
        tenant_id: settings.tenantId,
        user_role: role,
        top_k: 5,
        branch: branch || undefined,
        use_learned_memory: true,
      });
      setTurns((prev) => [
        ...prev,
        { id: idRef.current++, role: 'assistant', response, question: clean },
      ]);
    } catch (requestError) {
      setTurns((prev) => [
        ...prev,
        { id: idRef.current++, role: 'assistant', error: formatApiError(requestError), question: clean },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function newChat() {
    if (loading) return;
    setTurns([]);
    setDraft('');
  }

  const hasTurns = turns.length > 0;

  return (
    <div className="chat-page">
      <header className="page-head chat-head">
        <div>
          <p className="eyebrow">
            <SparkIcon size={14} />
            {copy.navChat}
          </p>
          <h1>{copy.chatTitle}</h1>
          <p>{copy.chatLead}</p>
        </div>
      </header>

      <div className="chat-controls">
        <div className="chat-role-toggle" role="group" aria-label={copy.chatRoleLabel}>
          <button
            type="button"
            className={role === 'student' ? 'is-active' : ''}
            aria-pressed={role === 'student'}
            onClick={() => setRole('student')}
          >
            {copy.chatStudent}
          </button>
          <button
            type="button"
            className={role === 'teacher' ? 'is-active' : ''}
            aria-pressed={role === 'teacher'}
            onClick={() => setRole('teacher')}
          >
            {copy.chatTeacher}
          </button>
        </div>

        <label className="chat-branch-field">
          <span>{copy.branch}</span>
          <select value={branch} onChange={(event) => setBranch(event.target.value)}>
            <option value="">{copy.allBranches}</option>
            {branches.map((branchId) => (
              <option key={branchId} value={branchId}>
                {branchLabel(branchId, lang)}
              </option>
            ))}
          </select>
        </label>

        {hasTurns && (
          <button type="button" className="text-button chat-new-button" onClick={newChat} disabled={loading}>
            {copy.chatNewChat}
          </button>
        )}
      </div>

      <section className="chat-thread" aria-live="polite" aria-busy={loading}>
        {!hasTurns && !loading && (
          <div className="chat-empty">
            <span className="chat-empty__mark" aria-hidden="true">
              س
            </span>
            <h2>{copy.chatEmptyTitle}</h2>
            <p>{copy.chatEmptyHint}</p>
            <div className="suggestions__row chat-empty__suggestions">
              {copy.suggestions.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  className="suggestion-chip"
                  onClick={() => send(suggestion)}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn) =>
          turn.role === 'user' ? (
            <div key={turn.id} className="chat-msg chat-msg--user">
              <div className="chat-bubble chat-bubble--user">
                <span className="chat-bubble__label">{copy.you}</span>
                <p>{turn.text}</p>
              </div>
            </div>
          ) : (
            <AssistantTurn
              key={turn.id}
              turn={turn}
              copy={copy}
              busy={loading}
              onRetry={() =>
                turn.question && send(turn.question, { appendUser: false, replaceId: turn.id })
              }
            />
          ),
        )}

        {loading && (
          <div className="chat-msg chat-msg--assistant">
            <span className="assistant-avatar" aria-hidden="true">
              س
            </span>
            <div className="chat-bubble chat-bubble--assistant chat-typing" role="status">
              <span className="loading-dots" aria-hidden="true">
                <span />
                <span />
                <span />
              </span>
              <span>{copy.chatSending}</span>
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </section>

      <form
        className="chat-composer"
        onSubmit={(event) => {
          event.preventDefault();
          send(draft);
        }}
      >
        <textarea
          className="chat-composer__input"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault();
              send(draft);
            }
          }}
          placeholder={copy.chatPlaceholder}
          aria-label={copy.chatPlaceholder}
          rows={2}
          maxLength={2000}
        />
        <div className="chat-composer__foot">
          <span className="chat-composer__hint">Enter ↵ · Shift+Enter</span>
          <button type="submit" className="button button--accent" disabled={loading || !draft.trim()}>
            <span>{loading ? copy.chatSending : copy.chatSend}</span>
            <ArrowUpIcon size={16} />
          </button>
        </div>
      </form>
    </div>
  );
}

interface AssistantTurnProps {
  turn: ChatTurn;
  copy: Copy;
  busy: boolean;
  onRetry: () => void;
}

function AssistantTurn({ turn, copy, busy, onRetry }: AssistantTurnProps) {
  const response = turn.response;

  return (
    <div className="chat-msg chat-msg--assistant">
      <span className="assistant-avatar" aria-hidden="true">
        س
      </span>
      <div className="chat-bubble chat-bubble--assistant">
        <header className="chat-bubble__head">
          <strong>{copy.assistant}</strong>
          {response && (
            <span className="chat-latency">
              <span>
                {copy.chatRetrievalLabel} {copy.retrievalTime(response.retrieval_ms)}
              </span>
              <span aria-hidden="true">·</span>
              <span>
                {copy.chatGenerationLabel} {copy.retrievalTime(response.generation_ms)}
              </span>
            </span>
          )}
        </header>

        {turn.error && (
          <div className="chat-error" role="alert">
            <p>{turn.error}</p>
            <button type="button" className="button button--dark" onClick={onRetry} disabled={busy}>
              {copy.retry}
            </button>
          </div>
        )}

        {response && (
          <>
            <p className="chat-answer">{response.answer}</p>

            {response.citations_repaired && (
              <span className="chat-warning" role="status">
                <span className="status-dot status-dot--warn" />
                <span>
                  {copy.chatCitationsRepaired}
                  {response.unknown_cited_ids?.length
                    ? ` (${copy.chatUnknownCitations(response.unknown_cited_ids.length)})`
                    : ''}
                </span>
              </span>
            )}

            <details className="chat-evidence">
              <summary>
                <BookIcon size={15} />
                <span>{copy.sources}</span>
                <span className="chat-evidence__count">{response.cited_chunk_ids.length}</span>
              </summary>
              {response.cited_chunk_ids.length ? (
                <ul className="chat-evidence__list">
                  {response.cited_chunk_ids.map((chunkId) => {
                    const title = chunkSourceTitle(chunkId);
                    return (
                      <li key={chunkId}>
                        {title && <span className="chat-evidence__title">{title}</span>}
                        <span className="mono" dir="ltr">
                          {chunkId}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="chat-evidence__empty">{copy.chatNoSources}</p>
              )}
            </details>

            <details className="chat-evidence chat-evidence--memory">
              <summary>
                <LayersIcon size={15} />
                <span>{copy.chatMemoryTitle}</span>
                <span className="chat-evidence__count">{response.learned_memory_ids.length}</span>
              </summary>
              {response.learned_memory_ids.length ? (
                <ul className="chat-evidence__list">
                  {response.learned_memory_ids.map((memoryId) => (
                    <li key={memoryId}>
                      <span className="mono" dir="ltr">
                        {memoryId}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="chat-evidence__empty">{copy.chatNoMemory}</p>
              )}
            </details>

            <footer className="chat-bubble__foot">
              <span>{copy.chatModelLabel}</span>
              <span className="mono" dir="ltr">
                {response.model_used}
              </span>
            </footer>
          </>
        )}
      </div>
    </div>
  );
}
