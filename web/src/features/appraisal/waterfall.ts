import type { Offer } from '@/api/types';

export type WaterfallRow = {
  label: string;
  /** The running total after this row. */
  value: number;
  /** The signed delta this row contributes, or null for the opening/closing rows. */
  delta: number | null;
  kind: 'book' | 'adjustment' | 'reserve' | 'offer';
};

/**
 * Book → battery adjustment → risk reserve → offer. A pure function so the arithmetic can be
 * tested directly: the rows reconcile to the offer the gateway stored.
 */
export function buildWaterfall(offer: Offer): WaterfallRow[] {
  const afterBattery = offer.v_book_usd + offer.battery_adj_usd;
  const afterReserve = afterBattery - offer.reserve_usd;
  return [
    { label: 'Book value', value: offer.v_book_usd, delta: null, kind: 'book' },
    {
      label: 'Battery adjustment',
      value: afterBattery,
      delta: offer.battery_adj_usd,
      kind: 'adjustment',
    },
    {
      label: 'Risk reserve',
      value: afterReserve,
      delta: -offer.reserve_usd,
      kind: 'reserve',
    },
    { label: 'Offer', value: afterReserve, delta: null, kind: 'offer' },
  ];
}
