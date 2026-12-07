import { useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useAppraisal, useAppraise, useVehicle } from '@/api/queries';
import { Badge, Button, Card, CardHeader, EmptyState, ErrorNote, Spinner } from '@/components/ui';
import { ActionsBar } from '@/features/appraisal/ActionsBar';
import { CopilotPanel } from '@/features/copilot/CopilotPanel';
import { EvidenceDrawer } from '@/features/appraisal/EvidenceDrawer';
import { FlagsBar } from '@/features/appraisal/FlagsBar';
import { ForecastChart } from '@/features/appraisal/ForecastChart';
import { OfferWaterfall } from '@/features/appraisal/OfferWaterfall';
import { RouteBadge } from '@/features/appraisal/RouteBadge';
import { routeLabel } from '@/features/appraisal/routes';
import { SohCard } from '@/features/appraisal/SohCard';
import { WhyThisScore } from '@/features/appraisal/WhyThisScore';
import { dateTime, miles, num, vehicleLabel } from '@/lib/format';

const ALERT_TONES: Record<string, 'amber' | 'teal' | 'coral' | 'slate'> = {
  WARRANTY_WINDOW: 'amber',
  ACQUISITION_SIGNAL: 'teal',
  AGEING_OUTLIER: 'coral',
  CONFLICT_REVIEW: 'amber',
};

export function VehicleAppraisalPage() {
  const { vin = '' } = useParams();
  const vehicleQuery = useVehicle(vin);
  const appraisalQuery = useAppraisal(vin);
  const appraise = useAppraise(vin);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const autoStarted = useRef(false);

  useEffect(() => {
    autoStarted.current = false;
  }, [vin]);

  // A VIN that is registered but has never been appraised gets its first appraisal here; the ref
  // keeps React strict mode from firing it twice.
  useEffect(() => {
    if (autoStarted.current) return;
    if (
      vehicleQuery.data &&
      appraisalQuery.isSuccess &&
      appraisalQuery.data === null &&
      !appraise.isPending
    ) {
      autoStarted.current = true;
      appraise.mutate();
    }
  }, [vehicleQuery.data, appraisalQuery.isSuccess, appraisalQuery.data, appraise]);

  const notRegistered = vehicleQuery.error instanceof ApiError && vehicleQuery.error.status === 404;

  if (vehicleQuery.isLoading || appraisalQuery.isLoading) {
    return (
      <div className="p-8">
        <Spinner label="Loading appraisal" />
      </div>
    );
  }

  if (notRegistered) {
    return (
      <div className="mx-auto max-w-xl space-y-3 py-12">
        <h1 className="text-lg font-semibold text-navy">VIN not registered</h1>
        <p className="text-sm text-slate">
          <span className="font-mono">{vin}</span> is not in this dealer&rsquo;s registry, so there
          is nothing to appraise yet.
        </p>
        <p className="text-xs text-slate">
          Demo cars: <code className="font-mono">5YJ3EA1S8PF900001</code> (CPO),{' '}
          <code className="font-mono">KM8KR8A1XNU900002</code> (wholesale),{' '}
          <code className="font-mono">3FMK1R5A0NM900003</code> (second life).
        </p>
        <Link
          to="/appraisals"
          className="focus-ring inline-block rounded text-sm font-medium text-teal underline"
        >
          Back to the appraiser console
        </Link>
      </div>
    );
  }

  if (vehicleQuery.isError || appraisalQuery.isError) {
    return (
      <div className="space-y-3 py-8">
        <ErrorNote>
          {vehicleQuery.error instanceof ApiError
            ? vehicleQuery.error.message
            : appraisalQuery.error instanceof ApiError
              ? appraisalQuery.error.message
              : 'Could not load this vehicle.'}
        </ErrorNote>
        <Link to="/appraisals" className="text-sm font-medium text-teal underline">
          Back to the appraiser console
        </Link>
      </div>
    );
  }

  const vehicle = vehicleQuery.data;
  const appraisal = appraisalQuery.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Link to="/appraisals" className="focus-ring rounded text-2xs text-slate hover:text-teal">
            ← Appraiser console
          </Link>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold text-navy">{vehicleLabel(vehicle, vin)}</h1>
            <span className="font-mono text-xs text-slate">{vin}</span>
            {vehicle?.synthetic || appraisal?.synthetic ? (
              <Badge tone="amber" title="Synthetic vehicle from the simulator">
                Synthetic
              </Badge>
            ) : null}
          </div>
          <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-2xs text-slate">
            {vehicle ? (
              <>
                <span>{miles(vehicle.odometerMiles)}</span>
                <span>{vehicle.climateZone.toLowerCase()} climate</span>
                <span>
                  {vehicle.evModel?.chemistry ?? '—'} · {num(vehicle.evModel?.usableKwh ?? 0, 1)}{' '}
                  kWh
                </span>
                {vehicle.inServiceDate ? <span>in service {vehicle.inServiceDate}</span> : null}
              </>
            ) : null}
            {appraisal ? <span>appraised {dateTime(appraisal.createdAt)}</span> : null}
          </div>
        </div>
        {appraisal ? <FlagsBar flags={appraisal.flags} /> : null}
      </div>

      {appraise.isPending && !appraisal ? (
        <Card className="p-6">
          <p className="text-sm font-medium text-navy">Running the first appraisal…</p>
          <p className="mt-1 text-xs text-slate">
            Gathering evidence, the book value, the cohort reference and the forecast.
          </p>
        </Card>
      ) : null}

      {!appraisal && !appraise.isPending ? (
        <Card className="p-6">
          <p className="text-sm font-medium text-navy">No appraisal yet for this VIN</p>
          <p className="mt-1 text-xs text-slate">
            Run one now, or upload evidence first to tighten the interval.
          </p>
          {appraise.isError ? (
            <div className="mt-3">
              <ErrorNote>
                {appraise.error instanceof ApiError
                  ? appraise.error.message
                  : 'The appraisal did not complete.'}
              </ErrorNote>
            </div>
          ) : null}
          <Button variant="primary" className="mt-3" onClick={() => appraise.mutate()}>
            Run appraisal
          </Button>
        </Card>
      ) : null}

      {appraisal ? (
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="space-y-4 xl:col-span-2">
            <SohCard
              sohMean={appraisal.sohMean}
              sohSigma={appraisal.sohSigma}
              ciLow={appraisal.ciLow}
              ciHigh={appraisal.ciHigh}
              lcb={appraisal.lcb}
              tiersPresent={
                appraisal.payload.fusion?.tiers_present ??
                appraisal.contributions.map((contribution) => contribution.tier)
              }
            />
            <ForecastChart forecast={appraisal.forecast} warranty={appraisal.payload.warranty} />
            <OfferWaterfall offer={appraisal.offer} ladder={appraisal.ladder} />
            <WhyThisScore
              shap={appraisal.payload.shap_top}
              contributions={appraisal.contributions}
            />
          </div>

          <div className="space-y-4">
            <ActionsBar appraisal={appraisal} vin={vin} onUpload={() => setDrawerOpen(true)} />

            <CopilotPanel vin={vin} />

            <Card>
              <CardHeader title="Disposition" hint="First matching router rule wins" />
              <div className="p-4">
                <RouteBadge route={appraisal.route} showMeaning />
                {appraisal.reasons.length > 0 ? (
                  <ol className="mt-3 space-y-1.5">
                    {appraisal.reasons.map((reason, index) => (
                      <li key={`${index}-${reason}`} className="flex gap-2 text-2xs text-ink">
                        <span className="mt-1 h-1 w-1 shrink-0 rounded-full bg-slate/50" />
                        <span>{reason}</span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="mt-2 text-2xs text-slate">No routing reasons were returned.</p>
                )}
              </div>
            </Card>

            <Card>
              <CardHeader
                title="Service-lane signals"
                hint={`Raised by this appraisal · ${routeLabel(appraisal.route)}`}
              />
              {appraisal.alerts.length > 0 ? (
                <ul className="divide-y divide-slate/10">
                  {appraisal.alerts.map((alert, index) => (
                    <li key={`${alert.kind}-${index}`} className="px-4 py-2.5">
                      <Badge tone={ALERT_TONES[alert.kind] ?? 'slate'}>
                        {alert.kind.replaceAll('_', ' ')}
                      </Badge>
                      <p className="mt-1 text-2xs leading-relaxed text-ink">{alert.message}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState title="No signal raised">
                  Nothing for the service lane or acquisition team on this car.
                </EmptyState>
              )}
            </Card>

            <Card>
              <CardHeader title="Provenance" hint="What this number is made of" />
              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 p-4 text-2xs">
                <dt className="text-slate">Model version</dt>
                <dd className="truncate text-right font-mono text-ink">
                  {appraisal.modelVersion ?? '—'}
                </dd>
                <dt className="text-slate">Config hash</dt>
                <dd className="truncate text-right font-mono text-ink" title={appraisal.configHash}>
                  {appraisal.configHash ? `${appraisal.configHash.slice(0, 12)}…` : '—'}
                </dd>
                <dt className="text-slate">Evidence items</dt>
                <dd className="tabular text-right text-ink">{appraisal.evidenceIds.length}</dd>
                <dt className="text-slate">Appraised by</dt>
                <dd className="truncate text-right text-ink">{appraisal.createdBy}</dd>
              </dl>
              <p className="border-t border-slate/10 px-4 py-2 text-2xs text-slate">
                Every figure carries its uncertainty; pricing uses the lower confidence bound, not
                the mean.
              </p>
            </Card>
          </div>
        </div>
      ) : null}

      <EvidenceDrawer vin={vin} open={drawerOpen} onClose={() => setDrawerOpen(false)} />
    </div>
  );
}
