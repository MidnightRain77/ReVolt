import { Link, useParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useVerifyCertificate } from '@/api/queries';
import type { VerifyResult } from '@/api/types';
import { Badge, Card, Spinner } from '@/components/ui';
import { PublicShell } from '@/layout/PublicShell';
import { dateTime, num } from '@/lib/format';

const STATE_COPY: Record<
  VerifyResult['status'],
  { label: string; tone: 'teal' | 'coral' | 'amber'; headline: string; body: string }
> = {
  VALID: {
    label: 'Valid',
    tone: 'teal',
    headline: 'This certificate is genuine',
    body: 'The stored payload matches the signature the dealership issued. The battery figures below have not been altered.',
  },
  TAMPERED: {
    label: 'Tampered',
    tone: 'coral',
    headline: 'This certificate has been altered',
    body: 'The payload no longer matches its signature. Do not rely on the figures below.',
  },
  REVOKED: {
    label: 'Revoked',
    tone: 'amber',
    headline: 'This certificate was revoked',
    body: 'The dealership withdrew this certificate. Ask for a current one before relying on it.',
  },
};

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-2xs uppercase tracking-wide text-slate">{label}</dt>
      <dd className="mt-0.5 text-sm text-ink">{value}</dd>
    </div>
  );
}

/** Public certificate verification (CLAUDE.md §11 screen 4). */
export function VerifyPage() {
  const { id = '' } = useParams();
  const verify = useVerifyCertificate(id);

  if (verify.isLoading) {
    return (
      <PublicShell>
        <div className="flex min-h-[40vh] items-center justify-center">
          <Spinner label="Checking the signature" />
        </div>
      </PublicShell>
    );
  }

  if (verify.isError || !verify.data) {
    return (
      <PublicShell>
        <Card className="mx-auto max-w-md p-6 text-center">
          <p className="text-lg font-semibold text-navy">Certificate not found</p>
          <p className="mt-2 text-sm text-slate">
            {verify.error instanceof ApiError && verify.error.status === 404
              ? 'No certificate has this id. Check the link or rescan the QR code.'
              : 'The verification service is not answering right now. Try again in a moment.'}
          </p>
        </Card>
      </PublicShell>
    );
  }

  const result = verify.data;
  const copy = STATE_COPY[result.status];
  const payload = result.payload;
  const soh = typeof payload.soh_mean === 'number' ? num(payload.soh_mean) : '—';
  const low = typeof payload.ci90_low === 'number' ? num(payload.ci90_low) : '—';
  const high = typeof payload.ci90_high === 'number' ? num(payload.ci90_high) : '—';
  const lcb = typeof payload.lcb === 'number' ? num(payload.lcb) : '—';
  const vin = typeof payload.vin === 'string' ? payload.vin : '—';
  const model = typeof payload.model === 'string' ? payload.model : '—';
  const route = typeof payload.route === 'string' ? payload.route.replaceAll('_', ' ') : '—';

  return (
    <PublicShell footerNote="Verification recomputes the certificate's HMAC-SHA256 signature on the server.">
      <div className="space-y-4">
        <Card className="overflow-hidden">
          <div
            className={
              copy.tone === 'teal'
                ? 'bg-mint/60 p-5'
                : copy.tone === 'coral'
                  ? 'bg-coral/10 p-5'
                  : 'bg-amber/10 p-5'
            }
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-3">
                <span
                  aria-hidden="true"
                  className={
                    copy.tone === 'teal'
                      ? 'flex h-10 w-10 items-center justify-center rounded-full bg-teal text-lg font-bold text-white'
                      : copy.tone === 'coral'
                        ? 'flex h-10 w-10 items-center justify-center rounded-full bg-coral text-lg font-bold text-white'
                        : 'flex h-10 w-10 items-center justify-center rounded-full bg-amber text-lg font-bold text-white'
                  }
                >
                  {copy.tone === 'teal' ? '✓' : '!'}
                </span>
                <div>
                  <p className="text-2xl font-semibold uppercase tracking-wide text-navy">
                    {copy.label}
                  </p>
                  <p className="text-xs text-ink">{copy.headline}</p>
                </div>
              </div>
              <Badge tone={copy.tone}>{result.status}</Badge>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-ink">{copy.body}</p>
          </div>

          <div className="p-5">
            <p className="label">Certificate</p>
            <p className="break-all font-mono text-2xs text-ink">{result.id}</p>
            <p className="mt-1 text-2xs text-slate">Issued {dateTime(result.issuedAt)}</p>

            <dl className="mt-5 grid gap-4 sm:grid-cols-2">
              <Field label="Vehicle" value={model} />
              <Field label="VIN" value={vin} />
              <Field label="State of health" value={`${soh}%`} />
              <Field label="90% confidence interval" value={`${low}% – ${high}%`} />
              <Field label="Lower confidence bound (pricing)" value={`${lcb}%`} />
              <Field label="Disposition" value={route} />
              <Field
                label="Model version"
                value={typeof payload.model_version === 'string' ? payload.model_version : '—'}
              />
              <Field
                label="Signature fingerprint"
                value={(result.signature.slice(0, 32).match(/.{1,8}/g) ?? []).join(' ')}
              />
            </dl>

            <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-slate/10 pt-3">
              <Link
                to={`/certificates/${result.id}`}
                className="focus-ring rounded text-xs font-medium text-teal underline"
              >
                Open the printable certificate
              </Link>
              <span className="break-all font-mono text-2xs text-slate">{result.qrContent}</span>
            </div>
          </div>
        </Card>

        <p className="px-1 text-2xs leading-relaxed text-slate">
          A certificate is signed over a canonical JSON payload. If any stored value changes, the
          signature stops matching and this page reports TAMPERED.
        </p>
      </div>
    </PublicShell>
  );
}
