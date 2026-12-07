import { NavLink } from 'react-router-dom';
import { hasRole, type Role } from '@/auth/auth-context';
import { useAuth } from '@/auth/useAuth';
import { cx } from '@/lib/cx';

type NavItem = { to: string; label: string; roles?: Role[] };

const ITEMS: NavItem[] = [
  { to: '/appraisals', label: 'Appraisals' },
  { to: '/service-lane', label: 'Service Lane' },
  { to: '/dashboard', label: 'Dashboard', roles: ['MANAGER', 'ADMIN'] },
  { to: '/orchestration', label: 'Orchestration' },
  { to: '/admin', label: 'Admin', roles: ['ADMIN'] },
];

export function SideNav() {
  const { user } = useAuth();
  const items = ITEMS.filter((item) => !item.roles || hasRole(user?.role, ...item.roles));

  return (
    <nav
      aria-label="Primary"
      className="flex w-52 shrink-0 flex-col border-r border-slate/15 bg-white"
    >
      <div className="px-3 pb-2 pt-4">
        <p className="label">Workspace</p>
      </div>
      <ul className="space-y-0.5 px-2">
        {items.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              className={({ isActive }) =>
                cx(
                  'focus-ring relative flex h-9 items-center rounded-md px-3 text-sm transition',
                  isActive
                    ? 'bg-mint font-semibold text-navy before:absolute before:left-0 before:h-5 before:w-0.5 before:rounded-full before:bg-teal'
                    : 'text-ink hover:bg-paper',
                )
              }
            >
              {item.label}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="mt-auto px-4 py-4 text-2xs leading-relaxed text-slate">
        <p className="font-semibold text-ink">Odometer ≠ battery health</p>
        <p>True trade-in value = book + health + trajectory − uncertainty.</p>
      </div>
    </nav>
  );
}
