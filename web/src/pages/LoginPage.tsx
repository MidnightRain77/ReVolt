import { useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useAuth } from '@/auth/useAuth';
import { Button, ErrorNote, Field, inputClass } from '@/components/ui';
import { DEMO_MODE } from '@/layout/TopBar';

export function LoginPage() {
  const { session, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? '/appraisals';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (session) {
    return <Navigate to={from} replace />;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (cause) {
      setError(
        cause instanceof ApiError ? cause.message : 'Could not sign in. Is the gateway running?',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-full lg:grid-cols-[1.1fr_1fr]">
      <div className="hidden flex-col justify-between bg-navy p-12 text-white lg:flex">
        <div className="flex items-center gap-2">
          <span className="text-2xl font-bold tracking-tight">ReVolt</span>
          <span className="h-2.5 w-2.5 rounded-full bg-teal" aria-hidden="true" />
        </div>
        <div className="max-w-md">
          <h1 className="text-3xl font-semibold leading-tight">
            Know the battery before you take the trade.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-white/70">
            State of health with a confidence interval, a risk-aware offer, and a disposition your
            service lane can act on — for every used EV that rolls onto the lot.
          </p>
          <dl className="mt-8 grid grid-cols-3 gap-4 border-t border-white/10 pt-6 text-xs">
            <div>
              <dt className="text-white/50">Health</dt>
              <dd className="mt-1 font-medium">SoH ± CI90</dd>
            </div>
            <div>
              <dt className="text-white/50">Value</dt>
              <dd className="mt-1 font-medium">Book + health − risk</dd>
            </div>
            <div>
              <dt className="text-white/50">Proof</dt>
              <dd className="mt-1 font-medium">Signed certificate</dd>
            </div>
          </dl>
        </div>
        <p className="text-2xs text-white/40">Odometer ≠ battery health.</p>
      </div>

      <div className="flex items-center justify-center px-6 py-12">
        <form onSubmit={onSubmit} className="w-full max-w-sm space-y-4">
          <div>
            <h2 className="text-xl font-semibold text-navy">Sign in</h2>
            <p className="mt-1 text-xs text-slate">
              Use your dealership account. Sessions stay in this tab and refresh automatically.
            </p>
          </div>

          <Field label="Email" htmlFor="email">
            <input
              id="email"
              type="email"
              required
              autoComplete="username"
              autoFocus
              className={inputClass}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>

          <Field label="Password" htmlFor="password">
            <input
              id="password"
              type="password"
              required
              autoComplete="current-password"
              className={inputClass}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>

          {error ? <ErrorNote>{error}</ErrorNote> : null}

          <Button type="submit" variant="primary" className="w-full" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </Button>

          {DEMO_MODE ? (
            <p className="rounded-md border border-amber/25 bg-amber/5 px-3 py-2 text-2xs leading-relaxed text-amber">
              Demo environment: the synthetic fleet is seeded with manager, appraiser and admin
              accounts. Credentials live in the stack&rsquo;s <code>.env</code>.
            </p>
          ) : null}
        </form>
      </div>
    </div>
  );
}
