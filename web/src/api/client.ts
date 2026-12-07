import { problemSchema, tokenResponseSchema, type TokenResponse } from './types';

/**
 * The one place that talks to the gateway.
 *
 * Access and refresh tokens live in module memory only (never localStorage), so an XSS cannot
 * lift a long-lived credential out of storage and a browser reload starts from a clean login.
 * A 401 triggers one silent refresh and one retry; if the refresh also fails the session ends and
 * the auth provider sends the operator back to /login.
 */

export type AuthTokens = {
  accessToken: string;
  refreshToken: string;
  expiresAt: number;
  user: TokenResponse['user'];
};

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly errors: { field?: string | null; message: string }[];

  constructor(
    status: number,
    message: string,
    code?: string,
    errors: { field?: string | null; message: string }[] = [],
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.errors = errors;
  }
}

let tokens: AuthTokens | null = null;
const listeners = new Set<(next: AuthTokens | null) => void>();

export function getTokens(): AuthTokens | null {
  return tokens;
}

export function setTokens(next: AuthTokens | null): void {
  tokens = next;
  listeners.forEach((listener) => listener(next));
}

export function onTokensChange(listener: (next: AuthTokens | null) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function tokensFromResponse(response: TokenResponse): AuthTokens {
  return {
    accessToken: response.accessToken,
    refreshToken: response.refreshToken,
    // Refresh a minute early rather than waiting for the first 401.
    expiresAt: Date.now() + Math.max(response.expiresInSeconds - 60, 30) * 1000,
    user: response.user,
  };
}

let refreshInFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  const current = tokens;
  if (!current) {
    return false;
  }
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const response = await fetch('/api/auth/refresh', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refreshToken: current.refreshToken }),
        });
        if (!response.ok) {
          setTokens(null);
          return false;
        }
        const parsed = tokenResponseSchema.safeParse(await response.json());
        if (!parsed.success) {
          setTokens(null);
          return false;
        }
        setTokens(tokensFromResponse(parsed.data));
        return true;
      } catch {
        setTokens(null);
        return false;
      }
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // A proxy or a crash can answer with plain text; the status still tells the story.
  }
  const problem = problemSchema.safeParse(body);
  if (problem.success) {
    const detail = problem.data.detail ?? problem.data.title ?? response.statusText;
    return new ApiError(response.status, detail, problem.data.code, problem.data.errors ?? []);
  }
  return new ApiError(
    response.status,
    response.statusText || `Request failed (${response.status})`,
  );
}

async function request(
  path: string,
  init: RequestInit = {},
  allowRefresh = true,
): Promise<Response> {
  const headers = new Headers(init.headers);
  if (typeof init.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (tokens) {
    headers.set('Authorization', `Bearer ${tokens.accessToken}`);
  }

  const response = await fetch(path, { ...init, headers });
  const isAuthPath = path.startsWith('/api/auth/');

  if (response.status === 401 && allowRefresh && !isAuthPath) {
    if (await refreshSession()) {
      return request(path, init, false);
    }
  }
  return response;
}

type Parser<T> = {
  safeParse: (value: unknown) => { success: true; data: T } | { success: false; error: unknown };
};

export async function apiJson<T>(
  path: string,
  schema: Parser<T>,
  init: RequestInit = {},
): Promise<T> {
  const response = await request(path, init);
  if (!response.ok) {
    throw await toApiError(response);
  }
  const parsed = schema.safeParse(await response.json());
  if (!parsed.success) {
    throw new ApiError(502, `Unexpected response shape for ${path}`, 'BAD_RESPONSE');
  }
  return parsed.data;
}

export async function apiSend(path: string, init: RequestInit = {}): Promise<void> {
  const response = await request(path, init);
  if (!response.ok) {
    throw await toApiError(response);
  }
}

export function jsonBody(value: unknown, method = 'POST'): RequestInit {
  return { method, body: JSON.stringify(value), headers: { 'Content-Type': 'application/json' } };
}

/** Reads without a schema (only when the caller just needs a status check). */
export async function apiStatus(path: string, init: RequestInit = {}): Promise<number> {
  return (await request(path, init)).status;
}
