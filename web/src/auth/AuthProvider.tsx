import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  apiJson,
  getTokens,
  jsonBody,
  onTokensChange,
  setTokens,
  tokensFromResponse,
  type AuthTokens,
} from '@/api/client';
import { tokenResponseSchema } from '@/api/types';
import { AuthContext, type AuthState } from './auth-context';

/**
 * Holds the session in memory (CLAUDE.md §13): the access token lasts 15 minutes, the refresh
 * token 7 days, and a failed refresh clears both so the router drops to /login.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthTokens | null>(getTokens());

  useEffect(() => onTokensChange(setSession), []);

  const login = useCallback(async (email: string, password: string) => {
    const response = await apiJson('/api/auth/login', tokenResponseSchema, {
      ...jsonBody({ email, password }),
    });
    setTokens(tokensFromResponse(response));
  }, []);

  const logout = useCallback(() => {
    setTokens(null);
  }, []);

  const value = useMemo<AuthState>(
    () => ({ session, user: session?.user ?? null, login, logout }),
    [session, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
