import { useRef, useState } from 'react';
import { ApiError, streamSse } from '@/api/client';
import { Badge, Button, Card, CardHeader, ErrorNote, inputClass } from '@/components/ui';
import { cx } from '@/lib/cx';

const SUGGESTIONS = [
  'Why is the offer below book?',
  'What if the customer shares OBD data?',
  'Why was this routed to wholesale?',
];

type Turn = { role: 'user' | 'assistant'; content: string };
type ToolChip = { name: string; summary: string; hypothetical: boolean };

/**
 * The read-only copilot (CLAUDE.md §11 screen 7, §15).
 *
 * It can inspect the stored appraisal, its timeline, the formulas and a hypothetical evidence
 * re-run — and nothing else. Every answer is annotated: a "Read-only" badge always, plus a
 * "Guardrail" badge when the numeric guardrail rejected a model answer and the deterministic
 * fallback answered instead.
 */
export function CopilotPanel({ vin }: { vin: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  const [answer, setAnswer] = useState('');
  const [tools, setTools] = useState<ToolChip[]>([]);
  const [provider, setProvider] = useState<string | null>(null);
  const [guardrail, setGuardrail] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  async function ask(question: string) {
    const trimmed = question.trim();
    if (!trimmed || streaming) return;
    const conversation: Turn[] = [...turns, { role: 'user', content: trimmed }];
    setTurns(conversation);
    setDraft('');
    setAnswer('');
    setTools([]);
    setGuardrail(false);
    setError(null);
    setStreaming(true);
    abort.current = new AbortController();

    let streamed = '';
    try {
      await streamSse(
        '/api/copilot/chat',
        {
          vin,
          messages: conversation.map((turn) => ({ role: turn.role, content: turn.content })),
        },
        (event, data) => {
          if (event === 'meta') {
            setProvider(typeof data.provider === 'string' ? data.provider : null);
          } else if (event === 'tool') {
            setTools((current) => [
              ...current,
              {
                name: String(data.name ?? 'tool'),
                summary: String(data.summary ?? ''),
                hypothetical: Boolean(data.hypothetical),
              },
            ]);
          } else if (event === 'delta') {
            streamed += String(data.text ?? '');
            setAnswer(streamed);
          } else if (event === 'done') {
            streamed = String(data.text ?? streamed);
            setAnswer(streamed);
            setGuardrail(Boolean(data.guardrail_triggered));
            setTurns((current) => [...current, { role: 'assistant', content: streamed }]);
          }
        },
        abort.current.signal,
      );
    } catch (cause) {
      if (!abort.current?.signal.aborted) {
        setError(
          cause instanceof ApiError
            ? cause.message
            : cause instanceof Error
              ? cause.message
              : 'The copilot is unavailable right now.',
        );
      }
    } finally {
      setStreaming(false);
    }
  }

  return (
    <Card>
      <CardHeader
        title="Copilot"
        hint="Read-only: it explains, never decides"
        action={<Badge tone="teal">Read-only</Badge>}
      />
      <div className="space-y-3 p-3">
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((suggestion) => (
            <button
              key={suggestion}
              type="button"
              disabled={streaming}
              onClick={() => void ask(suggestion)}
              className="focus-ring rounded-full border border-slate/20 px-2.5 py-1 text-2xs text-slate transition hover:border-teal hover:text-teal disabled:opacity-50"
            >
              {suggestion}
            </button>
          ))}
        </div>

        {turns.length > 0 ? (
          <ol className="max-h-64 space-y-2 overflow-y-auto pr-1">
            {turns.map((turn, index) => (
              <li
                key={`${index}-${turn.role}`}
                className={cx(
                  'rounded-md px-2.5 py-1.5 text-2xs leading-relaxed',
                  turn.role === 'user' ? 'bg-paper text-ink' : 'bg-mint/40 text-navy',
                )}
              >
                <span className="font-semibold uppercase tracking-wide text-slate">
                  {turn.role === 'user' ? 'You' : 'Copilot'}
                </span>
                <p className="mt-0.5 whitespace-pre-line">{turn.content}</p>
              </li>
            ))}
            {streaming && answer ? (
              <li className="rounded-md bg-mint/40 px-2.5 py-1.5 text-2xs leading-relaxed text-navy">
                <span className="font-semibold uppercase tracking-wide text-slate">Copilot</span>
                <p className="mt-0.5 whitespace-pre-line">{answer}</p>
              </li>
            ) : null}
          </ol>
        ) : (
          <p className="text-2xs leading-relaxed text-slate">
            Ask about this car&rsquo;s offer, route, timeline or what the customer&rsquo;s next
            evidence would be worth.
          </p>
        )}

        {tools.length > 0 ? (
          <div className="flex flex-wrap gap-1">
            {tools.map((tool, index) => (
              <span
                key={`${tool.name}-${index}`}
                title={tool.summary}
                className="rounded border border-slate/15 px-1.5 py-0.5 font-mono text-2xs text-slate"
              >
                {tool.name}
                {tool.hypothetical ? ' · hypothetical' : ''}
              </span>
            ))}
          </div>
        ) : null}

        <div className="flex items-center gap-2">
          <input
            className={inputClass}
            value={draft}
            placeholder={streaming ? 'Answering…' : 'Ask about this appraisal'}
            disabled={streaming}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') void ask(draft);
            }}
          />
          <Button
            size="sm"
            variant="primary"
            disabled={streaming || draft.trim().length === 0}
            onClick={() => void ask(draft)}
          >
            {streaming ? '…' : 'Ask'}
          </Button>
        </div>

        {guardrail ? (
          <div className="rounded-md border border-amber/40 bg-amber/10 px-2.5 py-1.5 text-2xs text-ink">
            The model&rsquo;s answer contained a number that is not in the appraisal, so it was
            rejected and replaced with the deterministic summary.
          </div>
        ) : null}

        {error ? <ErrorNote>{error}</ErrorNote> : null}

        <p className="text-2xs leading-relaxed text-slate">
          {provider ? `Provider: ${provider} · ` : ''}Grounded only in this appraisal. It cannot
          change a price, route or alert.
        </p>
      </div>
    </Card>
  );
}
