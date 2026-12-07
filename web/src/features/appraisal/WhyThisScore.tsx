import { Card, CardHeader } from '@/components/ui';
import type { Contribution, ShapFeature } from '@/api/types';
import { cx } from '@/lib/cx';
import { num, share } from '@/lib/format';

const FEATURE_LABELS: Record<string, string> = {
  age_years: 'Age (years)',
  odometer_miles: 'Odometer (miles)',
  annual_miles: 'Annual miles',
  dcfc_share: 'DC fast-charge share',
  climate_zone: 'Climate zone',
  avg_parked_soc: 'Avg parked SOC (%)',
  chemistry: 'Chemistry',
  model: 'Model',
};

const SOURCE_LABELS: Record<string, string> = {
  prior_ml: 'Prior + ML',
  charging: 'Charging sessions',
  obd: 'OBD reading',
  partner: 'Partner score',
};

function featureLabel(feature: string): string {
  return FEATURE_LABELS[feature] ?? feature.replaceAll('_', ' ');
}

function featureValue(feature: string, value: number): string {
  if (feature === 'chemistry') return value === 0 ? 'LFP' : 'NMC';
  if (feature === 'model') return `code ${num(value, 0)}`;
  if (feature === 'dcfc_share' || feature === 'avg_parked_soc') return `${num(value, 0)}%`;
  if (feature === 'age_years') return `${num(value, 1)} y`;
  if (feature.includes('miles')) return num(value, 0);
  return num(value, 2);
}

const SEGMENT_COLORS = ['bg-teal', 'bg-navy', 'bg-amber', 'bg-slate'];

/**
 * "Why this score": what the ML residual moved (SHAP, in SoH points) and how much each evidence
 * source counts in the fusion (inverse-variance weights). Both come from the ml-service payload;
 * the browser only formats them.
 */
export function WhyThisScore({
  shap,
  contributions,
}: {
  shap: ShapFeature[];
  contributions: Contribution[];
}) {
  const ranked = [...shap].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
  const maxAbs = Math.max(...ranked.map((feature) => Math.abs(feature.contribution)), 0.001);

  const shares = contributions.map((contribution) => ({
    ...contribution,
    shareValue: contribution.weight ?? contribution.precision ?? 0,
  }));
  const shareTotal = shares.reduce((sum, item) => sum + item.shareValue, 0) || 1;

  return (
    <Card>
      <CardHeader
        title="Why this score"
        hint="Model contributions in SoH points, and how much each evidence source weighs"
      />
      <div className="grid gap-5 p-4 lg:grid-cols-2">
        <div>
          <p className="label mb-2">ML residual (SHAP)</p>
          {ranked.length === 0 ? (
            <p className="text-xs text-slate">No model contribution was returned.</p>
          ) : (
            <ul className="space-y-2">
              {ranked.map((feature) => {
                const positive = feature.contribution >= 0;
                const width = (Math.abs(feature.contribution) / maxAbs) * 50;
                return (
                  <li
                    key={feature.feature}
                    className="grid grid-cols-[130px_1fr_52px] items-center gap-2"
                  >
                    <span
                      className="truncate text-2xs text-ink"
                      title={featureLabel(feature.feature)}
                    >
                      {featureLabel(feature.feature)}
                      <span className="ml-1 text-slate/70">
                        {featureValue(feature.feature, feature.value)}
                      </span>
                    </span>
                    <span className="relative h-2 rounded bg-slate/10" aria-hidden="true">
                      <span className="absolute left-1/2 top-0 h-full w-px bg-slate/30" />
                      <span
                        className={cx(
                          'absolute top-0 h-full rounded',
                          positive ? 'bg-teal' : 'bg-coral',
                        )}
                        style={
                          positive
                            ? { left: '50%', width: `${width}%` }
                            : { right: '50%', width: `${width}%` }
                        }
                      />
                    </span>
                    <span
                      className={cx(
                        'tabular text-right text-2xs font-medium',
                        positive ? 'text-teal' : 'text-coral',
                      )}
                    >
                      {positive ? '+' : '−'}
                      {num(Math.abs(feature.contribution), 2)}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div>
          <p className="label mb-2">Evidence weights</p>
          {shares.length === 0 ? (
            <p className="text-xs text-slate">No sources were fused.</p>
          ) : (
            <>
              <div className="flex h-2.5 overflow-hidden rounded" aria-hidden="true">
                {shares.map((item, index) => (
                  <span
                    key={item.name}
                    className={cx(SEGMENT_COLORS[index % SEGMENT_COLORS.length])}
                    style={{ width: `${(item.shareValue / shareTotal) * 100}%` }}
                  />
                ))}
              </div>
              <ul className="mt-2 space-y-1.5">
                {shares.map((item, index) => (
                  <li key={item.name} className="flex items-center gap-2 text-2xs">
                    <span
                      className={cx(
                        'h-2 w-2 shrink-0 rounded-sm',
                        SEGMENT_COLORS[index % SEGMENT_COLORS.length],
                      )}
                      aria-hidden="true"
                    />
                    <span className="flex-1 truncate text-ink">
                      {SOURCE_LABELS[item.name] ?? item.name}
                      <span className="ml-1 rounded bg-slate/10 px-1 text-[10px] font-semibold text-slate">
                        {item.tier}
                      </span>
                    </span>
                    <span className="tabular text-slate">
                      {num(item.soh)}% ± {num(item.sigma, 2)}
                    </span>
                    <span className="tabular w-9 text-right font-medium text-navy">
                      {share(item.shareValue / shareTotal)}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
          <p className="mt-2 text-2xs text-slate">
            Tighter sources (lower σ) carry more weight. A conflict keeps the most trusted source
            instead of averaging.
          </p>
        </div>
      </div>
    </Card>
  );
}
