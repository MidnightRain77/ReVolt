import { Badge, Card } from '@/components/ui';
import { cx } from '@/lib/cx';
import { num } from '@/lib/format';
import type { Tier } from '@/api/types';

const TIER_LABELS: Record<Tier, { name: string; hint: string }> = {
  A: { name: 'Measured', hint: 'Tier A — BMS / OBD reading' },
  B: { name: 'Observed', hint: 'Tier B — charging sessions' },
  C: { name: 'History', hint: 'Tier C — service history and the ML residual' },
  D: { name: 'Prior', hint: 'Tier D — model and chemistry ageing prior' },
};

const TIERS: Tier[] = ['A', 'B', 'C', 'D'];

function bandTone(soh: number): { cell: string; text: string } {
  if (soh >= 80) return { cell: 'bg-teal', text: 'text-teal' };
  if (soh >= 70) return { cell: 'bg-amber', text: 'text-amber' };
  return { cell: 'bg-coral', text: 'text-coral' };
}

/**
 * The hero figure (CLAUDE.md §2.2): a SoH never appears without sigma and the 90% CI, so the
 * interval sits directly under the big number and the LCB — the number pricing actually uses — is
 * called out separately.
 */
export function SohCard({
  sohMean,
  sohSigma,
  ciLow,
  ciHigh,
  lcb,
  tiersPresent,
  className,
}: {
  sohMean: number;
  sohSigma: number;
  ciLow: number;
  ciHigh: number;
  lcb: number;
  tiersPresent: string[];
  className?: string;
}) {
  const tone = bandTone(sohMean);
  const filled = Math.max(0, Math.min(10, sohMean / 10));

  return (
    <Card className={cx('p-5', className)}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="label">State of health</p>
          <div className="mt-1 flex items-baseline gap-2">
            <span className={cx('tabular text-5xl font-semibold tracking-tight', tone.text)}>
              {num(sohMean)}
            </span>
            <span className="text-lg font-medium text-slate">%</span>
          </div>
          <p className="tabular mt-1 text-xs text-ink">
            90% CI {num(ciLow)} – {num(ciHigh)}%
            <span className="ml-2 text-slate">σ {num(sohSigma, 2)} pts</span>
          </p>
          <p
            className="tabular mt-0.5 text-xs text-slate"
            title="Lower confidence bound: the SoH pricing is based on"
          >
            LCB {num(lcb)}% <span className="text-slate/70">(used for pricing)</span>
          </p>
        </div>

        <div className="min-w-[220px] flex-1">
          <div
            role="img"
            aria-label={`SoH ${num(sohMean)} percent, ten-segment battery bar, ${Math.round(sohMean)} percent filled`}
            className="flex gap-1"
          >
            {Array.from({ length: 10 }, (_, index) => {
              const fill = Math.max(0, Math.min(1, filled - index));
              return (
                <div
                  key={index}
                  className="h-6 flex-1 overflow-hidden rounded-[3px] border border-slate/20 bg-paper"
                >
                  <div
                    className={cx('h-full', tone.cell)}
                    style={{ width: `${fill * 100}%` }}
                    data-testid={`soh-cell-${index}`}
                    data-fill={fill}
                  />
                </div>
              );
            })}
          </div>
          <div className="mt-1 flex justify-between text-2xs text-slate">
            <span>100%</span>
            <span>0%</span>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5">
            {TIERS.map((tier) => {
              const present = tiersPresent.includes(tier);
              return (
                <span
                  key={tier}
                  title={TIER_LABELS[tier].hint + (present ? '' : ' (no evidence of this tier)')}
                  className={cx(
                    'inline-flex items-center gap-1.5 rounded border px-2 py-1 text-2xs',
                    present
                      ? 'border-teal/25 bg-mint/60 text-teal'
                      : 'border-slate/15 bg-paper text-slate/60',
                  )}
                  data-present={present}
                >
                  <span className="font-bold">{tier}</span>
                  <span className={present ? 'font-medium' : ''}>{TIER_LABELS[tier].name}</span>
                </span>
              );
            })}
          </div>
        </div>
      </div>

      {sohMean >= 80 ? (
        <p className="mt-4 text-2xs text-slate">
          <Badge tone="mint">Strong</Badge>{' '}
          <span className="ml-1">
            Above the 80% CPO floor with a {num(ciHigh - ciLow, 1)}-point-wide interval.
          </span>
        </p>
      ) : null}
    </Card>
  );
}
