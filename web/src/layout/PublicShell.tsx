import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

/** Chromeless layout for the customer offer, certificate and verify pages. */
export function PublicShell({
  children,
  footerNote,
}: {
  children: ReactNode;
  footerNote?: string;
}) {
  return (
    <div className="flex min-h-full flex-col bg-paper">
      <header className="border-b border-slate/15 bg-white print:hidden">
        <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Link to="/" className="focus-ring flex items-baseline gap-1 rounded">
            <span className="text-lg font-bold tracking-tight text-navy">ReVolt</span>
            <span className="h-2 w-2 rounded-full bg-teal" aria-hidden="true" />
          </Link>
          <span className="text-2xs text-slate">Battery intelligence for EV trade-ins</span>
        </div>
      </header>
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-5 sm:px-6 sm:py-8">{children}</main>
      <footer className="border-t border-slate/10 px-4 py-4 text-center text-2xs leading-relaxed text-slate print:hidden sm:px-6">
        {footerNote ??
          'Odometer ≠ battery health · every figure is shown with its 90% confidence interval.'}
      </footer>
    </div>
  );
}
