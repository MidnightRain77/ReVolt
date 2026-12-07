import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '@/auth/useAuth';
import { Badge, Button } from '@/components/ui';

export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true';

export function TopBar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-slate/15 bg-white px-5">
      <div className="flex items-center gap-3">
        <Link to="/appraisals" className="focus-ring flex items-baseline gap-1 rounded">
          <span className="text-lg font-bold tracking-tight text-navy">ReVolt</span>
          <span className="h-2 w-2 rounded-full bg-teal" aria-hidden="true" />
        </Link>
        <span className="hidden text-xs text-slate 2xl:inline">
          Battery intelligence for EV trade-ins
        </span>
        {DEMO_MODE ? (
          <Badge tone="amber" title="Every vehicle in this environment is synthetic">
            Synthetic data
          </Badge>
        ) : null}
      </div>

      <div className="flex min-w-0 items-center gap-3">
        {user ? (
          <>
            <div className="hidden min-w-0 text-right leading-tight sm:block">
              <p className="max-w-[180px] truncate text-xs font-medium text-ink" title={user.email}>
                {user.email}
              </p>
              <p className="text-2xs uppercase tracking-wide text-slate">{user.role}</p>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                logout();
                navigate('/login', { replace: true });
              }}
            >
              Sign out
            </Button>
          </>
        ) : null}
      </div>
    </header>
  );
}
