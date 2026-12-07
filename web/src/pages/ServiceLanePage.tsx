import { useMemo } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useAlerts, useSimulateServiceVisit, useTimeline, useVehicles } from '@/api/queries';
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
import { useEventStream } from '@/features/orchestration/useEventStream';
import { TimelineChart } from '@/features/service-lane/TimelineChart';
import { cx } from '@/lib/cx';
import { dateTime, num } from '@/lib/format';

const DEMO_VINS = [
  { vin: '5YJ3EA1S8PF900001', label: 'Car 1 · Healthy' },
  { vin: 'KM8KR8A1XNU900002', label: 'Car 2 · Mystery' },
  { vin: '3FMK1R5A0NM900003', label: 'Car 3 · Abused' },
  { vin: 'WVGF1E1A6MD900004', label: 'Car 4 · Fast ager' },
];

const ALERT_TONES: Record<string, 'amber' | 'teal' | 'coral' | 'slate'> = {
  WARRANTY_WINDOW: 'amber',
  ACQUISITION_SIGNAL: 'teal',
  AGEING_OUTLIER: 'coral',
  CONFLICT_REVIEW: 'amber',
};

/** Service lane (CLAUDE.md §11 screen 6). */
export function ServiceLanePage() {
  const [params, setParams] = useSearchParams();
  const vin = params.get('vin') ?? '';
  const vehicles = useVehicles();
  const timeline = useTimeline(vin);
  const alerts = useAlerts();
  const simulate = useSimulateServiceVisit(vin);
  const { notify } = useEventStream();

  const options = useMemo(
    () =>
      (vehicles.data ?? [])
        .slice()
        .sort((left, right) => left.vin.localeCompare(right.vin))
        .map((vehicle) => ({
          vin: vehicle.vin,
          label:
            `${vehicle.vin} · ${vehicle.evModel?.make ?? ''} ${vehicle.evModel?.model ?? ''} ${vehicle.modelYear}`.trim(),
        })),
    [vehicles.data],
  );

  const vehicleAlerts = (alerts.data ?? []).filter((alert) => alert.vin === vin);
  const noTimeline = timeline.error instanceof ApiError && timeline.error.status === 404;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-navy">Service lane</h1>
          <p className="mt-0.5 text-xs text-slate">
            Every service visit adds a measured reading; the forecast and alerts follow it.
          </p>
        </div>
        <Button
          variant="accent"
          disabled={!vin || simulate.isPending}
          title={
            vin
              ? 'Generates the next plausible OBD reading from the timeline (DEMO_MODE)'
              : 'Pick a vehicle first'
          }
          aria-describedby="simulate-hint"
          onClick={() => {
            simulate.mutate(undefined, {
              onSuccess: (visit) => {
                notify({
                  title: 'Service visit recorded',
                  body: `OBD reading ${visit.socePct.toFixed(1)}% · re-scoring ${vin}`,
                  tone: 'teal',
                });
              },
            });
          }}
        >
          {simulate.isPending ? 'Recording visit…' : 'Simulate service visit'}
        </Button>
      </div>
      <p id="simulate-hint" className="-mt-3 text-2xs text-slate">
        The next reading is generated from this vehicle&rsquo;s timeline, written as Tier A
        evidence, and re-scored by the event loop; the chart and any alert update live.
      </p>
      {simulate.isError ? (
        <div className="max-w-xl">
          <ErrorNote>
            Could not record the service visit. Appraise the vehicle first so a timeline exists.
          </ErrorNote>
        </div>
      ) : null}

      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[280px] flex-1">
            <label htmlFor="service-vin" className="label block">
              Vehicle
            </label>
            <select
              id="service-vin"
              className={cx(inputClass, 'mt-1 font-mono text-xs')}
              value={vin}
              onChange={(event) => {
                const next = new URLSearchParams(params);
                if (event.target.value) next.set('vin', event.target.value);
                else next.delete('vin');
                setParams(next, { replace: true });
              }}
            >
              <option value="">Choose a VIN…</option>
              {options.map((option) => (
                <option key={option.vin} value={option.vin}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap gap-1.5 pb-0.5">
            {DEMO_VINS.map((demo) => (
              <Button
                key={demo.vin}
                size="sm"
                variant={vin === demo.vin ? 'primary' : 'secondary'}
                onClick={() => {
                  const next = new URLSearchParams(params);
                  next.set('vin', demo.vin);
                  setParams(next, { replace: true });
                }}
              >
                {demo.label}
              </Button>
            ))}
          </div>
        </div>
      </Card>

      {!vin ? (
        <Card>
          <EmptyState title="Pick a vehicle">
            Choose a VIN above, or start with one of the demo cars.
          </EmptyState>
        </Card>
      ) : timeline.isLoading ? (
        <div className="p-6">
          <Spinner label="Loading the timeline" />
        </div>
      ) : timeline.isError || !timeline.data ? (
        <Card className="p-5">
          <ErrorNote>
            {noTimeline
              ? 'This vehicle has no timeline yet — appraise it first.'
              : 'Could not load this timeline.'}
          </ErrorNote>
          <Link
            to={`/vehicles/${vin}`}
            className="focus-ring mt-2 inline-block rounded text-xs font-medium text-teal underline"
          >
            Open the appraisal for {vin}
          </Link>
        </Card>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[1.6fr_1fr]">
          <div className="space-y-4">
            <TimelineChart timeline={timeline.data} />
            <Card className="p-4">
              <div className="flex flex-wrap items-center gap-4 text-2xs text-slate">
                <span>
                  Filtered SoH{' '}
                  <span className="tabular font-semibold text-ink">
                    {num(Number(timeline.data.soh))}%
                  </span>
                </span>
                <span>
                  Ageing rate{' '}
                  <span className="tabular font-semibold text-ink">
                    {num(Number(timeline.data.rate), 2)} %/yr
                  </span>
                </span>
                <span>Updated {dateTime(timeline.data.updatedAt)}</span>
                <Link
                  to={`/vehicles/${vin}`}
                  className="focus-ring rounded font-medium text-teal underline"
                >
                  Full appraisal
                </Link>
              </div>
            </Card>
          </div>

          <Card>
            <CardHeader
              title="Alerts for this VIN"
              hint="Open service-lane signals"
              action={<Badge tone="slate">{vehicleAlerts.length}</Badge>}
            />
            {vehicleAlerts.length === 0 ? (
              <EmptyState title="No open alerts">
                This car has not triggered a warranty, ageing or acquisition signal.
              </EmptyState>
            ) : (
              <ul className="divide-y divide-slate/10">
                {vehicleAlerts.map((alert) => (
                  <li key={alert.id} className="px-4 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <Badge tone={ALERT_TONES[alert.type] ?? 'slate'}>
                        {alert.type.replaceAll('_', ' ')}
                      </Badge>
                      <span className="text-2xs text-slate">{dateTime(alert.createdAt)}</span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-ink">
                      {alert.payload?.message ?? 'Review this vehicle.'}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
