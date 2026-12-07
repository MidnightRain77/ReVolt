import type { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { hasRole, type Role } from './auth-context';
import { useAuth } from './useAuth';

/** Hides a screen from a role the gateway would answer with 403 anyway. */
export function RoleGate({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useAuth();
  if (!hasRole(user?.role, ...roles)) {
    return <Navigate to="/appraisals" replace />;
  }
  return <>{children}</>;
}
