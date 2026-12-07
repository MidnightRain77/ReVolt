import { Card, CardHeader } from '@/components/ui';
import type { Ladder, Offer } from '@/api/types';
import { cx } from '@/lib/cx';
import { signedUsd, usd } from '@/lib/format';
import { buildWaterfall, type WaterfallRow } from './waterfall';

function deltaTone(delta: number): string {
  if (delta > 0) return 'text-teal';
  if (delta < 0) return 'text-coral';
  return 'text-slate';
}

const KIND_CLASSES: Record<WaterfallRow['kind'], string> = {
  book: 'border-slate/15 bg-paper',
  adjustment: 'border-teal/20 bg-mint/30',
  reserve: 'border-coral/20 bg-coral/5',
  offer: 'border-navy/20 bg-navy text-white',
};

export function OfferWaterfall({ offer, ladder }: { offer: Offer | undefined; ladder?: Ladder }) {
  if (!offer) {
    return (
      <Card>
        <CardHeader title="Offer" />
        <p className="p-4 text-xs text-slate">No offer was returned for this appraisal.</p>
      </Card>
    );
  }

  const rows = buildWaterfall(offer);
  const final = rows[rows.length - 1];
  const equation = `${usd(offer.v_book_usd, 2)} ${signedUsd(
    offer.battery_adj_usd,
    2,
  )} − ${usd(offer.reserve_usd, 2)} = ${usd(final?.value ?? 0, 2)}`;

  return (
    <Card>
      <CardHeader
        title="Offer"
        hint="Book value plus the battery adjustment minus the risk reserve"
        action={
          <span className="text-2xs text-slate" title="Dollars of value per SoH point">
            k {offer.k_usd_per_soh_pt !== undefined ? usd(offer.k_usd_per_soh_pt, 2) : '—'}/pt
          </span>
        }
      />
      <div className="p-4">
        <div className="grid grid-cols-2 gap-2 xl:grid-cols-4">
          {rows.map((row) => (
            <div
              key={row.label}
              className={cx('min-w-0 rounded-md border p-3', KIND_CLASSES[row.kind])}
            >
              <p
                className={cx(
                  'text-2xs font-semibold uppercase tracking-wide',
                  row.kind === 'offer' ? 'text-white/70' : 'text-slate',
                )}
              >
                {row.label}
              </p>
              <p
                className={cx(
                  'tabular mt-1 truncate text-base font-semibold 2xl:text-lg',
                  row.kind === 'offer' ? 'text-white' : 'text-navy',
                )}
                data-testid={`waterfall-${row.kind}`}
              >
                {usd(row.value, 2)}
              </p>
              <p
                className={cx(
                  'tabular mt-0.5 text-2xs',
                  row.delta === null
                    ? 'text-transparent'
                    : row.kind === 'offer'
                      ? ''
                      : deltaTone(row.delta),
                )}
              >
                {row.delta === null ? '—' : `${signedUsd(row.delta, 2)} vs prior step`}
              </p>
            </div>
          ))}
        </div>

        <p className="tabular mt-3 text-2xs text-slate" data-testid="offer-equation">
          {equation}
        </p>

        {offer.p_below_floor !== undefined ? (
          <p className="mt-1 text-2xs text-slate">
            Reserve prices {(offer.p_below_floor * 100).toFixed(1)}% probability of falling below
            the warranty floor by resale
            {offer.coverage !== undefined
              ? offer.coverage >= 1
                ? ' · warranty still covers that date'
                : ' · no warranty coverage at resale'
              : ''}
            .
          </p>
        ) : null}

        {ladder && ladder.steps.length > 0 ? (
          <div className="mt-4 border-t border-slate/10 pt-3">
            <div className="flex items-center justify-between">
              <p className="label">Evidence bonus ladder</p>
              {ladder.evidence_bonus_usd !== undefined ? (
                <p className="tabular text-2xs text-slate">
                  Total bonus{' '}
                  <span
                    className={cx(
                      'font-semibold',
                      ladder.evidence_bonus_usd > 0
                        ? 'text-teal'
                        : ladder.evidence_bonus_usd < 0
                          ? 'text-coral'
                          : 'text-slate',
                    )}
                  >
                    {signedUsd(ladder.evidence_bonus_usd, 2)}
                  </span>
                </p>
              ) : null}
            </div>
            <ul className="mt-2 grid gap-1.5 sm:grid-cols-3">
              {ladder.steps.map((step) => (
                <li
                  key={step.name}
                  className={cx(
                    'rounded-md border px-2.5 py-2',
                    step.available ? 'border-slate/15 bg-paper' : 'border-dashed border-slate/20',
                  )}
                >
                  <p
                    className={cx(
                      'text-2xs font-medium',
                      step.available ? 'text-ink' : 'text-slate/60',
                    )}
                  >
                    {step.label}
                  </p>
                  <p
                    className={cx(
                      'tabular mt-0.5 text-xs font-semibold',
                      !step.available
                        ? 'text-slate/50'
                        : (step.bonus_usd ?? 0) > 0
                          ? 'text-teal'
                          : 'text-slate',
                    )}
                  >
                    {step.available
                      ? step.bonus_usd !== undefined
                        ? signedUsd(step.bonus_usd, 2)
                        : 'included'
                      : 'no data'}
                  </p>
                  {step.available && step.offer ? (
                    <p className="tabular text-2xs text-slate">
                      offer {usd(step.offer.offer_usd, 2)}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-2xs text-slate">
              Each step re-prices with more evidence: tighter σ raises the LCB, which raises the
              offer. Bonuses are cumulative from the first available step.
            </p>
          </div>
        ) : null}
      </div>
    </Card>
  );
}
