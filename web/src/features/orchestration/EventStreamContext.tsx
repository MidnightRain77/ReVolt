import { fetchEventSource } from '@microsoft/fetch-event-source';
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { apiJson } from '@/api/client';
import { getTokens } from '@/api/client';
import { queryKeys } from '@/api/queries';
import { eventEnvelopeSchema, type FeedEvent } from '@/api/types';
import { useAuth } from '@/auth/useAuth';
import { z } from 'zod';
import { EventStreamContext, type StreamStatus, type Toast } from './stream-context';

function text(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

/**
 * Server-Sent Events from {@code GET /api/stream} (CLAUDE.md §10).
 *
 * fetch-event-source is used instead of EventSource because the endpoint is authenticated and the
 * Authorization header cannot be set on a native EventSource. Reconnects are handled here so a
 * dropped connection (or an expired access token) retries with a fresh token.
 */
export function EventStreamProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [events, setEvents] = useState<FeedEvent[]>([]);
  const [status, setStatus] = useState<StreamStatus>('connecting');
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());

  const dismiss = useCallback((id: string) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback(
    (toast: Omit<Toast, 'id'>) => {
      const id = crypto.randomUUID();
      setToasts((current) => [...current.slice(-3), { ...toast, id }]);
      const timer = setTimeout(() => {
        dismiss(id);
        timers.current.delete(timer);
      }, 8_000);
      timers.current.add(timer);
    },
    [dismiss],
  );

  const onEvent = useCallback(
    (event: FeedEvent) => {
      setEvents((current) => {
        if (current.some((existing) => existing.event_id === event.event_id)) {
          return current;
        }
        return [...current, event].slice(-200);
      });

      void queryClient.invalidateQueries({ queryKey: queryKeys.alerts });
      void queryClient.invalidateQueries({ queryKey: queryKeys.portfolio });
      void queryClient.invalidateQueries({ queryKey: queryKeys.inventory });
      void queryClient.invalidateQueries({ queryKey: ['appraisals', 'recent'] });
      void queryClient.invalidateQueries({ queryKey: queryKeys.appraisal(event.vin) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.timeline(event.vin) });

      if (event.type === 'ALERT_RAISED') {
        const payload = event.payload ?? {};
        const type = text(payload.alert_type) ?? 'ALERT';
        notify({
          title: type.replaceAll('_', ' '),
          body: text(payload.message) ?? `New alert on ${event.vin}`,
          tone: type === 'ACQUISITION_SIGNAL' ? 'teal' : 'amber',
        });
      }
    },
    [notify, queryClient],
  );

  useEffect(() => {
    if (!user) return;
    let aborted = false;
    const controller = new AbortController();
    const pendingTimers = timers.current;

    apiJson('/api/events/recent', z.array(eventEnvelopeSchema))
      .then((recent) => {
        if (!aborted) {
          setEvents((current) => {
            const seen = new Set(recent.map((event) => event.event_id));
            return [...recent, ...current.filter((event) => !seen.has(event.event_id))].slice(-200);
          });
        }
      })
      .catch(() => {
        // The live stream still works if the history call fails.
      });

    async function run() {
      while (!aborted) {
        try {
          await fetchEventSource('/api/stream', {
            headers: {
              Authorization: `Bearer ${getTokens()?.accessToken ?? ''}`,
              Accept: 'text/event-stream',
            },
            signal: controller.signal,
            openWhenHidden: true,
            onopen: async (response) => {
              if (response.ok) {
                setStatus('live');
                return;
              }
              throw new Error(`stream rejected with ${response.status}`);
            },
            onmessage: (message) => {
              if (message.event !== 'battery' || !message.data) return;
              try {
                const parsed = eventEnvelopeSchema.safeParse(JSON.parse(message.data));
                if (parsed.success) onEvent(parsed.data);
              } catch {
                // Ignore a malformed frame; the next one is independent.
              }
            },
            onerror: (error) => {
              setStatus('offline');
              throw error;
            },
          });
        } catch {
          // fall through to the reconnect delay
        }
        if (aborted) break;
        setStatus('offline');
        await new Promise((resolve) => setTimeout(resolve, 3_000));
      }
    }
    void run();

    return () => {
      aborted = true;
      controller.abort();
      pendingTimers.forEach((timer) => clearTimeout(timer));
      pendingTimers.clear();
    };
  }, [onEvent, user]);

  const value = useMemo(
    () => ({ events, status, toasts, dismiss, notify }),
    [events, status, toasts, dismiss, notify],
  );

  return <EventStreamContext.Provider value={value}>{children}</EventStreamContext.Provider>;
}
