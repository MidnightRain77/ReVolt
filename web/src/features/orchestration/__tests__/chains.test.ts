import { describe, expect, it } from 'vitest';
import type { FeedEvent } from '@/api/types';
import { buildChains, chainSummary } from '../chains';

function event(overrides: Partial<FeedEvent>): FeedEvent {
  return {
    event_id: 'e1',
    type: 'EVIDENCE_ADDED',
    vin: 'VIN-1',
    occurred_at: '2026-12-08T10:00:00Z',
    source: 'service-lane',
    schema_version: 1,
    payload: { correlation_id: 'c1' },
    ...overrides,
  };
}

describe('buildChains', () => {
  it('groups evidence, re-score and alerts into one chain by correlation id', () => {
    const chains = buildChains([
      event({
        event_id: 'e1',
        payload: { correlation_id: 'c1', evidence_type: 'OBD_SNAPSHOT' },
      }),
      event({
        event_id: 'e2',
        type: 'VEHICLE_RESCORED',
        occurred_at: '2026-12-08T10:00:02Z',
        source: 'rescorer',
        payload: {
          correlation_id: 'c1',
          soh_mean: 84.1,
          sigma: 0.7,
          route: 'WHOLESALE',
          acquisition_lead_sent: true,
        },
      }),
      event({
        event_id: 'e3',
        type: 'ALERT_RAISED',
        occurred_at: '2026-12-08T10:00:03Z',
        source: 'rescorer',
        payload: {
          correlation_id: 'c1',
          alert_type: 'WARRANTY_WINDOW',
          message: '22% chance of dropping below the floor',
        },
      }),
    ]);

    expect(chains).toHaveLength(1);
    expect(chains[0]?.steps.map((step) => step.kind)).toEqual(['evidence', 'scored', 'alert']);
    expect(chains[0]?.acquisitionLead).toBe(true);
    expect(chainSummary(chains[0]!)).toBe(
      'OBD reading (service-lane) → re-scored 84.1 ± 0.7 → WHOLESALE → WARRANTY WINDOW alert',
    );
  });

  it('keeps unrelated chains apart and sorts newest first', () => {
    const chains = buildChains([
      event({ event_id: 'a', payload: { correlation_id: 'c1' } }),
      event({
        event_id: 'b',
        occurred_at: '2026-12-08T11:00:00Z',
        payload: { correlation_id: 'c2' },
      }),
    ]);
    expect(chains.map((chain) => chain.id)).toEqual(['c2', 'c1']);
  });

  it('falls back to the event id when a producer omits the correlation id', () => {
    const chains = buildChains([event({ event_id: 'solo', payload: {} })]);
    expect(chains[0]?.id).toBe('solo');
  });
});
