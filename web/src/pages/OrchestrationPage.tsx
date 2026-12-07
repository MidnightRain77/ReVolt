import { Link } from 'react-router-dom';
import { Badge, Card, CardHeader, EmptyState } from '@/components/ui';
import { buildChains, stepLabel, type Chain } from '@/features/orchestration/chains';
import { useEventStream } from '@/features/orchestration/useEventStream';
import { relativeTime } from '@/lib/format';

const STATUS_COPY = {
  live: { label: 'Live', tone: 'teal' as const },
  connecting: { label: 'Connecting…', tone: 'amber' as const },
  offline: { label: 'Reconnecting…', tone: 'coral' as const },
};

function StepRow({ chain }: { chain: Chain }) {
  return (
    <ol className="mt-2 space-y-1.5">
      {chain.steps.map((step) => {
        const payload = step.event.payload ?? {};
        const message = typeof payload.message === 'string' ? payload.message : null;
        const action =
          typeof payload.suggested_action === 'string' ? payload.suggested_action : null;
        return (
          <li key={step.event.event_id} className="flex items-start gap-2 text-xs">
            <span
              aria-hidden="true"
              className={
                step.kind === 'evidence'
                  ? 'mt-1 h-2 w-2 shrink-0 rounded-full bg-navy'
                  : step.kind === 'scored'
                    ? 'mt-1 h-2 w-2 shrink-0 rounded-full bg-teal'
                    : 'mt-1 h-2 w-2 shrink-0 rounded-full bg-amber'
              }
            />
            <div className="min-w-0">
              <p className="text-ink">{stepLabel(step)}</p>
              {message ? <p className="mt-0.5 text-2xs text-slate">{message}</p> : null}
              {action ? <p className="mt-0.5 text-2xs text-teal">{action}</p> : null}
            </div>
            <span className="ml-auto shrink-0 text-2xs text-slate">
              {relativeTime(step.at)}
            </span>
          </li>
        );
      })}
      {chain.acquisitionLead ? (
        <li className="flex items-start gap-2 pl-4 text-2xs text-teal">
          <span aria-hidden="true">↳</span>
          Acquisition lead sent to Vehicle Acquisition AI (mock)
        </li>
      ) : null}
    </ol>
  );
}

/**
 * The live orchestration feed (CLAUDE.md §4, §10): every evidence event, its re-score and the
 * alerts it raised, grouped into one chain per correlation id.
 */
export function OrchestrationPage() {
  const { events, status } = useEventStream();
  const chains = buildChains(events);
  const statusCopy = STATUS_COPY[status];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-navy">Orchestration</h1>
          <p className="mt-0.5 text-xs text-slate">
            battery.evidence → revolt-rescorer → battery.scored → battery.alerts · keyed by VIN
          </p>
        </div>
        <span
          className="inline-flex items-center gap-2 text-2xs text-slate"
          title="Server-Sent Events: GET /api/stream"
        >
          <span
            aria-hidden="true"
            className={
              status === 'live'
                ? 'h-2 w-2 animate-pulse rounded-full bg-teal'
                : status === 'connecting'
                  ? 'h-2 w-2 rounded-full bg-amber'
                  : 'h-2 w-2 rounded-full bg-coral'
            }
          />
          <Badge tone={statusCopy.tone}>{statusCopy.label}</Badge>
        </span>
      </div>

      <div className="grid gap-4 xl:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader
            title="Activity feed"
            hint="One chain per evidence event, newest first"
            action={<Badge tone="slate">{chains.length}</Badge>}
          />
          <div aria-live="polite" className="divide-y divide-slate/10">
            {chains.length === 0 ? (
              <EmptyState title="Waiting for events">
                Simulate a service visit on Car 4, or upload evidence, and the chain will appear
                here as the consumer re-scores the vehicle.
              </EmptyState>
            ) : (
              chains.map((chain) => (
                <article key={chain.id} className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      to={`/vehicles/${chain.vin}`}
                      className="focus-ring rounded font-mono text-2xs font-medium text-navy hover:text-teal"
                    >
                      {chain.vin}
                    </Link>
                    <Badge tone="slate">{chain.source}</Badge>
                    <span className="ml-auto text-2xs text-slate">
                      {relativeTime(chain.startedAt)}
                    </span>
                  </div>
                  <StepRow chain={chain} />
                </article>
              ))
            )}
          </div>
        </Card>

        <Card className="self-start">
          <CardHeader title="How to read this" hint="The loop behind the demo" />
          <ol className="space-y-3 p-4 text-xs leading-relaxed text-slate">
            <li>
              <span className="font-semibold text-ink">1 · Evidence</span> — an upload, a DMS repair
              order or a service visit writes one evidence row and publishes{' '}
              <code className="rounded bg-paper px-1">battery.evidence</code>.
            </li>
            <li>
              <span className="font-semibold text-ink">2 · Re-score</span> — the{' '}
              <code className="rounded bg-paper px-1">revolt-rescorer</code> group claims the
              event id in Redis (SET NX, 24 h), so a redelivery is a no-op, then calls the same
              appraisal service a manual appraisal uses.
            </li>
            <li>
              <span className="font-semibold text-ink">3 · Act</span> —{' '}
              <code className="rounded bg-paper px-1">battery.scored</code> and one{' '}
              <code className="rounded bg-paper px-1">battery.alerts</code> per new alert drive the
              browser feed, the service lane and the mock acquisition webhook together.
            </li>
            <li className="text-2xs">
              With <code className="rounded bg-paper px-1">EVENTS_ENABLED=false</code> the same
              re-score runs synchronously, with the same numbers and the same alerts.
            </li>
          </ol>
        </Card>
      </div>
    </div>
  );
}
