import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import QRCode from 'qrcode';
import { ApiError } from '@/api/client';
import { useVerifyCertificate } from '@/api/queries';
import { Badge, Button, Card, Spinner } from '@/components/ui';
import { PublicShell } from '@/layout/PublicShell';
import { dateTime, num } from '@/lib/format';

function asText(value: unknown): string {
  return typeof value === 'string' ? value : '—';
}

function asNumber(value: unknown, digits = 1): string {
  return typeof value === 'number' ? num(value, digits) : '—';
}

function fingerprint(signature: string): string {
  return (signature.slice(0, 32).match(/.{1,8}/g) ?? []).join(' ');
}

/**
 * The printable Battery Health Certificate (CLAUDE.md §11 screen 4). Public, because a buyer
 * holding the paper copy must be able to check it; the HMAC signature is the proof.
 */
export function CertificatePage() {
  const { id = '' } = useParams();
  const verify = useVerifyCertificate(id);
  const [qr, setQr] = useState<string | null>(null);

  useEffect(() => {
    if (!verify.data) return;
    let cancelled = false;
    QRCode.toDataURL(verify.data.qrContent, {
      width: 480,
      margin: 1,
      color: { dark: '#13202B', light: '#FFFFFF' },
    })
      .then((url) => {
        if (!cancelled) setQr(url);
      })
      .catch(() => {
        if (!cancelled) setQr(null);
      });
    return () => {
      cancelled = true;
    };
  }, [verify.data]);

  if (verify.isLoading) {
    return (
      <PublicShell>
        <div className="flex min-h-[40vh] items-center justify-center">
          <Spinner label="Loading certificate" />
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
              ? 'This certificate id does not exist. Check the link or the QR code.'
              : 'The verification service is not answering right now.'}
          </p>
        </Card>
      </PublicShell>
    );
  }

  const certificate = verify.data;
  const payload = certificate.payload;
  const valid = certificate.status === 'VALID';

  return (
    <PublicShell footerNote="This certificate is verifiable at the URL encoded in its QR code.">
      <div className="mb-3 flex items-center justify-between gap-2 print:hidden">
        <Link
          to={`/verify/${certificate.id}`}
          className="focus-ring rounded text-xs font-medium text-teal underline"
        >
          Verify this certificate
        </Link>
        <Button variant="primary" size="sm" onClick={() => window.print()}>
          Print / save as PDF
        </Button>
      </div>

      <article className="mx-auto w-full max-w-[210mm] rounded-card border border-slate/20 bg-white p-6 shadow-card sm:p-10 print:rounded-none print:border-0 print:p-0 print:shadow-none">
        <header className="flex items-start justify-between gap-4 border-b border-slate/15 pb-4">
          <div>
            <div className="flex items-baseline gap-1">
              <span className="text-xl font-bold tracking-tight text-navy">ReVolt</span>
              <span className="h-2 w-2 rounded-full bg-teal" aria-hidden="true" />
            </div>
            <h1 className="mt-2 text-lg font-semibold text-navy">Battery Health Certificate</h1>
            <p className="text-2xs text-slate">Issued by the dealership · HMAC-SHA256 signed</p>
          </div>
          <div className="text-right">
            <p className="text-2xs uppercase tracking-wide text-slate">Certificate</p>
            <p className="break-all font-mono text-2xs text-ink">{certificate.id}</p>
            <p className="mt-1 text-2xs text-slate">{dateTime(certificate.issuedAt)}</p>
          </div>
        </header>

        <section className="mt-5 grid gap-4 sm:grid-cols-[1fr_auto]">
          <div>
            <p className="label">Vehicle</p>
            <p className="mt-1 text-lg font-semibold text-navy">{asText(payload.model)}</p>
            <p className="font-mono text-xs text-slate">{asText(payload.vin)}</p>

            <div className="mt-4 grid grid-cols-2 gap-3">
              <div>
                <p className="label">State of health</p>
                <p className="tabular mt-1 text-2xl font-semibold text-navy">
                  {asNumber(payload.soh_mean)}%
                </p>
              </div>
              <div>
                <p className="label">90% confidence</p>
                <p className="tabular mt-1 text-sm text-ink">
                  {asNumber(payload.ci90_low)}% – {asNumber(payload.ci90_high)}%
                </p>
              </div>
              <div>
                <p className="label">Lower confidence bound</p>
                <p className="tabular mt-1 text-sm text-ink">{asNumber(payload.lcb)}%</p>
              </div>
              <div>
                <p className="label">Disposition</p>
                <p className="mt-1">
                  <Badge tone={payload.route === 'SECOND_LIFE' ? 'coral' : 'teal'}>
                    {asText(payload.route).replaceAll('_', ' ')}
                  </Badge>
                </p>
              </div>
            </div>
          </div>

          <div className="w-44 text-center">
            {qr ? (
              <img
                src={qr}
                alt={`QR code linking to the verification page for certificate ${certificate.id}`}
                className="mx-auto h-36 w-36"
              />
            ) : (
              <div
                className="mx-auto h-36 w-36 animate-pulse rounded bg-paper"
                aria-hidden="true"
              />
            )}
            <p className="mx-auto mt-1 text-[10px] leading-snug text-slate">
              Scan to verify at
              <br />
              <span className="break-all font-mono">{certificate.qrContent}</span>
            </p>
          </div>
        </section>

        <section className="mt-6 border-t border-slate/15 pt-4">
          <p className="label">Signature fingerprint (HMAC-SHA256)</p>
          <p className="mt-1 font-mono text-xs tracking-wide text-ink">
            {fingerprint(certificate.signature)}
          </p>
          <p className="mt-1 break-all font-mono text-[10px] leading-relaxed text-slate">
            {certificate.signature}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Badge tone={valid ? 'teal' : certificate.status === 'REVOKED' ? 'amber' : 'coral'}>
              {certificate.status}
            </Badge>
            <span className="text-2xs text-slate">
              Model {asText(payload.model_version)} · recompute this payload&rsquo;s HMAC to check
              it yourself
            </span>
          </div>
        </section>

        <footer className="mt-6 border-t border-slate/15 pt-3 text-2xs leading-relaxed text-slate">
          The State of Health above is an estimate with its 90% confidence interval; it is not a
          guarantee of future performance. This certificate is valid only while the signature
          verifies and the certificate has not been revoked.
        </footer>
      </article>
    </PublicShell>
  );
}
