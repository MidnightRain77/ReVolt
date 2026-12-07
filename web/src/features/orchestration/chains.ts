import type { FeedEvent } from '@/api/types';

export type ChainStepKind = 'evidence' | 'scored' | 'alert';

export type ChainStep = {
  kind: ChainStepKind;
  event: FeedEvent;
  at: string;
};

export type Chain = {
  id: string;
  vin: string;
  source: string;
  startedAt: string;
  steps: ChainStep[];
  acquisitionLead: boolean;
};

function text(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

function number(value: unknown): number | null {
  return typeof value === 'number' ? value : null;
}

/**
 * Groups the flat SSE stream into one chain per correlation id: evidence → re-score → alerts.
 * Events without a correlation id (older producers) form their own single-step chain.
 */
export function buildChains(events: FeedEvent[]): Chain[] {
  const chains = new Map<string, Chain>();
  for (const event of events) {
    const payload = event.payload ?? {};
    const correlation = text(payload.correlation_id) ?? event.event_id;
    const kind: ChainStepKind =
      event.type === 'VEHICLE_RESCORED'
        ? 'scored'
        : event.type === 'ALERT_RAISED'
          ? 'alert'
          : 'evidence';
    const step: ChainStep = { kind, event, at: event.occurred_at };
    const existing = chains.get(correlation);
    if (existing) {
      existing.steps.push(step);
      if (payload.acquisition_lead_sent === true) {
        existing.acquisitionLead = true;
      }
      if (kind === 'evidence') {
        existing.source = event.source;
        existing.startedAt = event.occurred_at;
      }
    } else {
      chains.set(correlation, {
        id: correlation,
        vin: event.vin,
        source: event.source,
        startedAt: event.occurred_at,
        steps: [step],
        acquisitionLead: payload.acquisition_lead_sent === true,
      });
    }
  }
  return [...chains.values()]
    .map((chain) => ({
      ...chain,
      steps: [...chain.steps].sort((left, right) => left.at.localeCompare(right.at)),
    }))
    .sort((left, right) => right.startedAt.localeCompare(left.startedAt));
}

/** "OBD reading (service lane) → re-scored 84.1 ± 0.7 → WARRANTY_WINDOW alert". */
export function chainSummary(chain: Chain): string {
  return chain.steps
    .map((step) => stepLabel(step))
    .filter((label): label is string => Boolean(label))
    .join(' → ');
}

export function stepLabel(step: ChainStep): string | null {
  const payload = step.event.payload ?? {};
  if (step.kind === 'evidence') {
    const type = text(payload.evidence_type) ?? 'Evidence';
    const label =
      type === 'OBD_SNAPSHOT'
        ? 'OBD reading'
        : type === 'CHARGE_SESSIONS'
          ? 'Charging history'
          : type === 'SERVICE_HISTORY'
            ? 'Service history'
            : type.replaceAll('_', ' ').toLowerCase();
    return `${label} (${step.event.source})`;
  }
  if (step.kind === 'scored') {
    const soh = number(payload.soh_mean);
    const sigma = number(payload.sigma);
    const route = text(payload.route);
    const value = soh !== null && sigma !== null ? `${soh.toFixed(1)} ± ${sigma.toFixed(1)}` : 're-scored';
    return `re-scored ${value}${route ? ` → ${route.replaceAll('_', ' ')}` : ''}`;
  }
  const type = text(payload.alert_type);
  return type ? `${type.replaceAll('_', ' ')} alert` : 'alert';
}
