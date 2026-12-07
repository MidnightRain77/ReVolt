import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useCustomerExplain, usePublicOffer, useUploadCustomerEvidence } from '@/api/queries';
import type { CustomerEvidence } from '@/api/types';
import { Badge, Button, Card, ErrorNote, Spinner } from '@/components/ui';
import { routeLabel } from '@/features/appraisal/routes';
import { useAnimatedNumber } from '@/hooks/useAnimatedNumber';
import { DEMO_MODE } from '@/layout/TopBar';
import { PublicShell } from '@/layout/PublicShell';
import { signedUsd, usd } from '@/lib/format';

function expiryCopy(error: unknown): { title: string; body: string } {
  if (error instanceof ApiError && (error.status === 410 || error.code === 'LINK_EXPIRED')) {
    return {
      title: 'This offer link has expired',
      body: 'Offer links are private and last seven days. Ask your dealer for a fresh link — your appraisal has not been deleted.',
    };
  }
  if (error instanceof ApiError && error.status === 404) {
    return {
      title: 'We could not find this offer',
      body: 'Check the link you were sent. If it was copied by hand, a character may be missing.',
    };
  }
  return {
    title: 'This offer is unavailable right now',
    body: 'The dealership service is not answering. Please try again in a moment.',
  };
}

const ROUTE_STORY: Record<string, string> = {
  CPO: 'This car qualifies for the dealer’s Certified Pre-Owned programme — the strongest resale path.',
  RETAIL: 'This car is a good fit for the retail lot.',
  WHOLESALE: 'This car is best sent to wholesale rather than retail.',
  SECOND_LIFE: 'This pack is a better fit for a second life than for resale.',
};

export function CustomerOfferPage() {
  const { token = '' } = useParams();
  const offer = usePublicOffer(token);
  const upload = useUploadCustomerEvidence(token);
  const explanation = useCustomerExplain(token);
  const fileInput = useRef<HTMLInputElement>(null);
  const askedForExplanation = useRef(false);

  // One plain-language explanation per visit; the gateway caches it and stores it on the appraisal.
  useEffect(() => {
    if (!askedForExplanation.current && token) {
      askedForExplanation.current = true;
      explanation.mutate();
    }
  }, [token, explanation]);

  const [result, setResult] = useState<CustomerEvidence | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [sampleLoading, setSampleLoading] = useState(false);

  const offerTarget = result?.offerUsd ?? offer.data?.offerUsd ?? 0;
  const lowTarget = result?.appraisal.ciLow ?? offer.data?.ciLow ?? 0;
  const highTarget = result?.appraisal.ciHigh ?? offer.data?.ciHigh ?? 0;
  const sohTarget = result?.appraisal.sohMean ?? offer.data?.sohMean ?? 0;

  const animatedOffer = useAnimatedNumber(offerTarget);
  const animatedLow = useAnimatedNumber(lowTarget);
  const animatedHigh = useAnimatedNumber(highTarget);
  const animatedSoh = useAnimatedNumber(sohTarget);

  async function send(file: File) {
    setUploadError(null);
    try {
      setResult(await upload.mutateAsync(file));
    } catch (cause) {
      setResult(null);
      setUploadError(
        cause instanceof ApiError
          ? cause.message
          : 'We could not read that file. Check it is the charging CSV your dealer sent.',
      );
    }
  }

  async function loadSample() {
    setSampleLoading(true);
    setUploadError(null);
    try {
      const response = await fetch('/sample-charging.csv');
      if (!response.ok) {
        throw new Error('Sample file is not available in this build');
      }
      const blob = await response.blob();
      await send(new File([blob], 'car2_charging.csv', { type: 'text/csv' }));
    } catch (cause) {
      setUploadError(cause instanceof Error ? cause.message : 'Could not load the sample file');
    } finally {
      setSampleLoading(false);
    }
  }

  if (offer.isLoading) {
    return (
      <PublicShell>
        <div className="flex min-h-[40vh] items-center justify-center">
          <Spinner label="Loading your offer" />
        </div>
      </PublicShell>
    );
  }

  if (offer.isError || !offer.data) {
    const copy = expiryCopy(offer.error);
    return (
      <PublicShell>
        <Card className="mx-auto max-w-md p-6 text-center">
          <p className="text-lg font-semibold text-navy">{copy.title}</p>
          <p className="mt-2 text-sm leading-relaxed text-slate">{copy.body}</p>
        </Card>
      </PublicShell>
    );
  }

  const data = offer.data;
  const route = result?.appraisal.route ?? data.route;
  const bonus = result?.evidenceBonusUsd ?? null;
  const pending = upload.isPending || sampleLoading;

  return (
    <PublicShell
      footerNote={
        data.synthetic
          ? 'Synthetic demonstration data · numbers are produced by the ReVolt battery model, not a real vehicle.'
          : undefined
      }
    >
      <div className="space-y-4">
        <div>
          <p className="text-2xs font-semibold uppercase tracking-wide text-teal">
            Your trade-in offer
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-navy sm:text-3xl">
            {data.model ?? data.vin}
          </h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-2xs text-slate">
            <span className="font-mono">{data.vin}</span>
            {data.synthetic ? <Badge tone="amber">Synthetic data</Badge> : null}
          </p>
          <p className="mt-1 text-2xs text-slate">
            Prepared by your dealership · this private link expires{' '}
            {new Date(data.expiresAt).toLocaleDateString('en-US', {
              month: 'long',
              day: 'numeric',
              year: 'numeric',
            })}
          </p>
        </div>

        <Card className="p-5">
          <p className="label">Your battery health</p>
          <p className="mt-1 text-2xl font-semibold text-navy sm:text-3xl">
            <span className="tabular">{animatedSoh.toFixed(1)}%</span>{' '}
            <span className="text-sm font-normal text-slate">
              (very likely between <span className="tabular">{animatedLow.toFixed(1)}%</span> and{' '}
              <span className="tabular">{animatedHigh.toFixed(1)}%</span>)
            </span>
          </p>
          <p className="mt-2 text-xs leading-relaxed text-slate">
            We measured this pack from the evidence available and show the full range, not just a
            single number. A narrower range means a more certain valuation.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Badge
              tone={route === 'SECOND_LIFE' ? 'coral' : route === 'WHOLESALE' ? 'amber' : 'teal'}
            >
              {routeLabel(route)}
            </Badge>
            <span className="text-2xs text-slate">
              {ROUTE_STORY[route ?? ''] ?? 'Your dealer will confirm the final disposition.'}
            </span>
          </div>
        </Card>

        {explanation.data?.text ? (
          <Card className="p-5">
            <p className="label">In plain words</p>
            <p className="mt-1.5 text-sm leading-relaxed text-ink">{explanation.data.text}</p>
            <p className="mt-2 text-2xs text-slate">
              A short explanation of the figures above. It cannot change your offer — only the
              dealer can revise an offer.
            </p>
          </Card>
        ) : null}

        <Card className="p-5">
          <div className="flex items-baseline justify-between gap-2">
            <p className="label">Your offer</p>
            <p className="tabular text-2xl font-semibold text-navy sm:text-3xl" aria-live="polite">
              {usd(animatedOffer, 2)}
            </p>
          </div>

          <dl className="mt-4 space-y-2 border-t border-slate/10 pt-3 text-sm">
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-slate">Dealer book value</dt>
              <dd className="tabular text-ink">{usd(data.vBookUsd, 2)}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-slate">Battery condition adjustment</dt>
              <dd className={`tabular ${data.batteryAdjUsd < 0 ? 'text-coral' : 'text-teal'}`}>
                {signedUsd(data.batteryAdjUsd, 2)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-slate">Risk reserve</dt>
              <dd className="tabular text-ink">
                {data.reserveUsd > 0 ? `−${usd(data.reserveUsd, 2)}` : usd(0, 2)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-3 border-t border-slate/10 pt-2 font-semibold">
              <dt className="text-navy">Your offer</dt>
              <dd className="tabular text-navy">{usd(animatedOffer, 2)}</dd>
            </div>
          </dl>
          <p className="mt-3 text-2xs leading-relaxed text-slate">
            The offer starts from the dealer&rsquo;s book value, then adjusts for battery health and
            sets aside a reserve for warranty risk. Pricing uses the cautious end of the battery
            estimate, never the optimistic one.
          </p>
        </Card>

        <Card className="border-teal/25 bg-mint/30 p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="text-sm font-semibold text-navy">
                {data.nextAchievableBonusUsd !== null && data.nextAchievableBonusUsd !== undefined
                  ? `Unlock up to ${usd(Math.max(data.nextAchievableBonusUsd, 0))} more by sharing your charging history`
                  : 'Unlock more by sharing your charging history'}
              </p>
              <p className="mt-1 text-xs leading-relaxed text-ink">
                {data.nextEvidence
                  ? `Next evidence: ${data.nextEvidence}. Charging records let us measure capacity instead of estimating it, which tightens the range and can raise the offer.`
                  : 'Charging records let us measure capacity instead of estimating it, which tightens the range and can raise the offer.'}
              </p>
            </div>
            <Badge tone="teal">Evidence bonus</Badge>
          </div>

          <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              ref={fileInput}
              type="file"
              accept=".csv,text/csv"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void send(file);
              }}
            />
            <Button variant="accent" onClick={() => fileInput.current?.click()} disabled={pending}>
              {upload.isPending ? 'Reading your sessions…' : 'Upload charging history (CSV)'}
            </Button>
            {DEMO_MODE ? (
              <Button onClick={() => void loadSample()} disabled={pending}>
                {sampleLoading ? 'Loading sample…' : 'Use sample file'}
              </Button>
            ) : null}
            <span className="text-2xs text-slate">CSV · up to 2 MB</span>
          </div>

          {uploadError ? (
            <div className="mt-3">
              <ErrorNote>{uploadError}</ErrorNote>
            </div>
          ) : null}

          {bonus !== null && result ? (
            <div
              role="status"
              className="mt-4 rounded-md border border-teal/30 bg-white p-3"
              aria-live="polite"
            >
              <p className="text-2xs font-semibold uppercase tracking-wide text-teal">
                {bonus > 0 ? 'Bonus unlocked' : 'Updated offer'}
              </p>
              <p className="mt-1 text-lg font-semibold text-navy">
                {bonus > 0
                  ? `+${usd(bonus, 2)} added to your offer`
                  : bonus === 0
                    ? 'No change to your offer'
                    : `${usd(Math.abs(bonus), 2)} below the previous offer`}
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate">
                {result.rowCount ?? 0} charging sessions read. Your battery range is now{' '}
                <span className="tabular">{result.appraisal.ciLow.toFixed(1)}%</span> –{' '}
                <span className="tabular">{result.appraisal.ciHigh.toFixed(1)}%</span>
                {bonus > 0
                  ? ', so we could value the pack more precisely and raise the offer.'
                  : '.'}
              </p>
            </div>
          ) : null}
        </Card>

        <p className="px-1 text-2xs leading-relaxed text-slate">
          Your data is used only to value this vehicle. ReVolt never shares personal details, and
          the VIN is the only identifier in the appraisal.
        </p>
      </div>
    </PublicShell>
  );
}
