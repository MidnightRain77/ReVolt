import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAlerts, useRecentAppraisals } from '@/api/queries';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorNote,
  Spinner,
  inputClass,
} from '@/components/ui';
import { RouteBadge } from '@/features/appraisal/RouteBadge';
import { cx } from '@/lib/cx';
import { num, relativeTime } from '@/lib/format';
import { validateVin } from '@/lib/vin';

const ALERT_TONES: Record<string, 'amber' | 'teal' | 'coral' | 'slate'> = {
  WARRANTY_WINDOW: 'amber',
  ACQUISITION_SIGNAL: 'teal',
  AGEING_OUTLIER: 'coral',
  CONFLICT_REVIEW: 'amber',
};

export function AppraiserConsolePage() {
  const navigate = useNavigate();
  const [vin, setVin] = useState('');
  const [vinError, setVinError] = useState<string | null>(null);
  const recent = useRecentAppraisals(12);
  const alerts = useAlerts();

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const check = validateVin(vin);
    if (!check.ok) {
      setVinError(check.error);
      return;
    }
    setVinError(null);
    navigate(`/vehicles/${check.vin}`);
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-navy">Appraiser console</h1>
          <p className="mt-0.5 text-xs text-slate">
            Enter a VIN to read its battery health, offer and disposition.
          </p>
        </div>
        <p className="text-2xs text-slate">
          All fleet data in this environment is synthetic and labelled as such.
        </p>
      </div>

      <Card className="p-4">
        <form onSubmit={onSubmit} className="flex flex-wrap items-start gap-3">
          <div className="min-w-[280px] flex-1">
            <label htmlFor="vin" className="label block">
              VIN
            </label>
            <input
              id="vin"
              name="vin"
              inputMode="text"
              autoComplete="off"
              spellCheck={false}
              maxLength={17}
              placeholder="17-character VIN, e.g. 5YJ3EA1S8PF900001"
              className={cx(inputClass, 'mt-1 font-mono uppercase tracking-wide')}
              value={vin}
              aria-invalid={Boolean(vinError)}
              aria-describedby={vinError ? 'vin-error' : 'vin-hint'}
              onChange={(event) => {
                setVin(event.target.value.toUpperCase());
                if (vinError) setVinError(null);
              }}
            />
            <p id="vin-hint" className="mt-1 text-2xs text-slate">
              The check digit (position 9) is validated before we call the gateway.
            </p>
            {vinError ? (
              <div id="vin-error" className="mt-1">
                <ErrorNote>{vinError}</ErrorNote>
              </div>
            ) : null}
          </div>
          <Button type="submit" variant="primary" className="mt-5">
            Open appraisal
          </Button>
        </form>
      </Card>

      <div className="grid gap-4 xl:grid-cols-[1.7fr_1fr]">
        <Card>
          <CardHeader
            title="Recent appraisals"
            hint="Newest first · every figure carries its 90% confidence interval"
            action={
              recent.isFetching ? (
                <Spinner label="Refreshing" />
              ) : (
                <span className="text-2xs text-slate">{recent.data?.length ?? 0} rows</span>
              )
            }
          />
          {recent.isError ? (
            <div className="p-4">
              <ErrorNote>Could not load recent appraisals.</ErrorNote>
            </div>
          ) : recent.isLoading ? (
            <div className="p-4">
              <Spinner />
            </div>
          ) : recent.data && recent.data.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate/10 text-2xs uppercase tracking-wide text-slate">
                    <th scope="col" className="px-4 py-2 font-semibold">
                      VIN
                    </th>
                    <th scope="col" className="px-2 py-2 font-semibold">
                      Route
                    </th>
                    <th scope="col" className="px-2 py-2 text-right font-semibold">
                      SoH (90% CI)
                    </th>
                    <th scope="col" className="px-4 py-2 text-right font-semibold">
                      Appraised
                    </th>
                  </tr>
                </thead>
                <tbody className="tabular">
                  {recent.data.map((row) => (
                    <tr
                      key={row.id}
                      className="border-b border-slate/5 last:border-0 hover:bg-paper"
                    >
                      <td className="px-4 py-2">
                        <Link
                          to={`/vehicles/${row.vin}`}
                          className="focus-ring rounded font-mono text-2xs font-medium text-navy hover:text-teal"
                        >
                          {row.vin}
                        </Link>
                        {row.synthetic ? (
                          <span className="ml-2 text-2xs uppercase text-slate/70">synth</span>
                        ) : null}
                      </td>
                      <td className="px-2 py-2">
                        <RouteBadge route={row.route} size="sm" />
                      </td>
                      <td className="px-2 py-2 text-right text-ink">
                        {num(row.sohMean)}%
                        <span className="ml-1 text-slate">
                          ({num(row.ciLow)}–{num(row.ciHigh)})
                        </span>
                      </td>
                      <td className="px-4 py-2 text-right text-slate">
                        {relativeTime(row.createdAt)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No appraisals yet">
              Appraise a demo car to see it here: <code>5YJ3EA1S8PF900001</code>.
            </EmptyState>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Alert inbox"
            hint="Service-lane signals across the lot"
            action={<Badge tone="slate">{alerts.data?.length ?? 0} open</Badge>}
          />
          {alerts.isError ? (
            <div className="p-4">
              <ErrorNote>Could not load alerts.</ErrorNote>
            </div>
          ) : alerts.isLoading ? (
            <div className="p-4">
              <Spinner />
            </div>
          ) : alerts.data && alerts.data.length > 0 ? (
            <ul className="max-h-[480px] divide-y divide-slate/10 overflow-y-auto">
              {alerts.data.slice(0, 10).map((alert) => (
                <li key={alert.id} className="px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone={ALERT_TONES[alert.type] ?? 'slate'}>
                      {alert.type.replaceAll('_', ' ')}
                    </Badge>
                    <span className="text-2xs text-slate">{relativeTime(alert.createdAt)}</span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-ink">
                    {alert.payload?.message ?? 'Review this vehicle.'}
                  </p>
                  <Link
                    to={`/vehicles/${alert.vin}`}
                    className="focus-ring mt-1 inline-block rounded font-mono text-2xs text-slate hover:text-teal"
                  >
                    {alert.vin}
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No open alerts">
              Nothing needs the service lane right now.
            </EmptyState>
          )}
        </Card>
      </div>
    </div>
  );
}
