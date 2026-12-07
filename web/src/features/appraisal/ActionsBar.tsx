import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useAppraise, useCertificate, useCustomerLink, useExplain, type Appraisal } from '@/api/queries';
import { isManager } from '@/auth/auth-context';
import { useAuth } from '@/auth/useAuth';
import { Button, Card, CardHeader, ErrorNote } from '@/components/ui';
import { dateTime, num } from '@/lib/format';

/**
 * The appraiser's actions on a stored appraisal. Every action is role-checked against the same
 * rules the gateway enforces, so the UI never offers a button that would come back as 403.
 */
export function ActionsBar({
  appraisal,
  vin,
  onUpload,
}: {
  appraisal: Appraisal;
  vin: string;
  onUpload: () => void;
}) {
  const { user } = useAuth();
  const appraise = useAppraise(vin);
  const certificate = useCertificate(appraisal.id);
  const customerLink = useCustomerLink(appraisal.id);
  const explain = useExplain(appraisal.id, 'appraiser');
  const [actionError, setActionError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const manager = isManager(user?.role);

  function run(action: () => void) {
    setActionError(null);
    action();
  }

  async function copyLink() {
    if (!customerLink.data) return;
    try {
      await navigator.clipboard.writeText(customerLink.data.url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setActionError('Could not copy; select the link and copy it manually.');
    }
  }

  return (
    <Card>
      <CardHeader title="Actions" hint="Every action is audited against your account" />
      <div className="grid grid-cols-2 gap-2 p-3">
        <Button
          variant="primary"
          size="sm"
          disabled={appraise.isPending}
          onClick={() => run(() => appraise.mutate())}
          title="Re-run the appraisal with the stored evidence"
        >
          {appraise.isPending ? 'Appraising…' : 'Re-appraise'}
        </Button>
        <Button size="sm" onClick={onUpload}>
          Upload evidence
        </Button>
        <Button
          variant="accent"
          size="sm"
          disabled={!manager || certificate.isPending}
          title={
            manager
              ? 'Sign a Battery Health Certificate'
              : 'Only MANAGER or ADMIN can issue a certificate'
          }
          onClick={() => run(() => certificate.mutate())}
        >
          {certificate.isPending ? 'Signing…' : 'Certificate'}
        </Button>
        <Button
          size="sm"
          disabled={customerLink.isPending}
          title="Create a 7-day public offer link"
          onClick={() => run(() => customerLink.mutate())}
        >
          {customerLink.isPending ? 'Creating…' : 'Customer link'}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          className="col-span-2"
          disabled={explain.isPending}
          title="Explain these numbers in plain language (read-only)"
          onClick={() => run(() => explain.mutate())}
        >
          {explain.isPending ? 'Explaining…' : 'Explain this appraisal'}
        </Button>
      </div>

      {explain.data ? (
        <div className="mx-3 mb-3 rounded-md border border-slate/15 bg-paper p-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-2xs font-semibold uppercase tracking-wide text-slate">
              Explanation
            </p>
            <span className="text-2xs text-slate">
              {explain.data.provider}
              {explain.data.cached ? ' · cached' : ''}
            </span>
            {explain.data.guardrailTriggered ? (
              <span className="rounded border border-amber/40 bg-amber/10 px-1.5 py-0.5 text-2xs text-ink">
                Guardrail: template used
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-2xs leading-relaxed text-ink">{explain.data.text}</p>
          <p className="mt-1 text-2xs text-slate">
            Explains the stored appraisal only; it cannot change a price, route or alert.
          </p>
        </div>
      ) : null}

      {explain.isError ? (
        <div className="px-3 pb-3">
          <ErrorNote>
            {explain.error instanceof ApiError
              ? explain.error.message
              : 'Could not generate an explanation.'}
          </ErrorNote>
        </div>
      ) : null}

      {!manager ? (
        <p className="px-3 pb-2 text-2xs text-slate">
          Certificates are issued by a manager. You can still send the customer link.
        </p>
      ) : null}

      {actionError ? (
        <div className="px-3 pb-3">
          <ErrorNote>{actionError}</ErrorNote>
        </div>
      ) : null}

      {appraise.isError ? (
        <div className="px-3 pb-3">
          <ErrorNote>
            {appraise.error instanceof ApiError
              ? appraise.error.message
              : 'Could not re-run the appraisal.'}
          </ErrorNote>
        </div>
      ) : null}

      {certificate.isError ? (
        <div className="px-3 pb-3">
          <ErrorNote>
            {certificate.error instanceof ApiError
              ? certificate.error.message
              : 'Could not issue the certificate.'}
          </ErrorNote>
        </div>
      ) : null}

      {certificate.data ? (
        <div className="mx-3 mb-3 rounded-md border border-teal/25 bg-mint/40 p-2.5">
          <p className="text-2xs font-semibold uppercase tracking-wide text-teal">
            Certificate signed
          </p>
          <p className="mt-1 font-mono text-2xs text-ink">
            {certificate.data.signature.slice(0, 32)}…
          </p>
          <p className="mt-1 text-2xs text-slate">
            Issued {dateTime(certificate.data.issuedAt)} · SoH{' '}
            {num(Number(certificate.data.payload.soh_mean ?? 0))}%
          </p>
          <div className="mt-1 flex flex-wrap gap-3">
            <Link
              to={`/certificates/${certificate.data.id}`}
              className="focus-ring rounded text-2xs font-medium text-teal underline"
            >
              Open printable certificate
            </Link>
            <a
              href={certificate.data.qrContent}
              target="_blank"
              rel="noreferrer"
              className="focus-ring rounded text-2xs font-medium text-teal underline"
            >
              Verification page
            </a>
          </div>
        </div>
      ) : null}

      {customerLink.isError ? (
        <div className="px-3 pb-3">
          <ErrorNote>
            {customerLink.error instanceof ApiError
              ? customerLink.error.message
              : 'Could not create the customer link.'}
          </ErrorNote>
        </div>
      ) : null}

      {customerLink.data ? (
        <div className="mx-3 mb-3 rounded-md border border-slate/20 bg-paper p-2.5">
          <p className="text-2xs font-semibold uppercase tracking-wide text-slate">Customer link</p>
          <p className="mt-1 break-all font-mono text-2xs text-ink">{customerLink.data.url}</p>
          <div className="mt-2 flex items-center gap-2">
            <Button size="sm" onClick={() => void copyLink()}>
              {copied ? 'Copied' : 'Copy link'}
            </Button>
            <span className="text-2xs text-slate">
              expires {dateTime(customerLink.data.expiresAt)}
            </span>
          </div>
        </div>
      ) : null}
    </Card>
  );
}
