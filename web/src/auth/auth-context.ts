import { createContext } from 'react';
import type { AuthTokens } from '@/api/client';

export type AuthState = {
  session: AuthTokens | null;
  user: AuthTokens['user'] | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
};

export const AuthContext = createContext<AuthState | null>(null);

export type Role = 'APPRAISER' | 'MANAGER' | 'ADMIN';

const RANK: Record<string, number> = { APPRAISER: 1, MANAGER: 2, ADMIN: 3 };

export function hasRole(role: string | undefined, ...allowed: Role[]): boolean {
  if (!role) return false;
  return allowed.some((candidate) => (RANK[role] ?? 0) >= (RANK[candidate] ?? 0));
}

export function isManager(role: string | undefined): boolean {
  return hasRole(role, 'MANAGER');
}
