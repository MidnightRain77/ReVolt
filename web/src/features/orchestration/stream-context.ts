import { createContext } from 'react';
import type { FeedEvent } from '@/api/types';

export type StreamStatus = 'connecting' | 'live' | 'offline';

export type Toast = {
  id: string;
  title: string;
  body?: string;
  tone: 'teal' | 'amber' | 'coral';
};

export type EventStreamValue = {
  events: FeedEvent[];
  status: StreamStatus;
  toasts: Toast[];
  dismiss: (id: string) => void;
  notify: (toast: Omit<Toast, 'id'>) => void;
};

export const EventStreamContext = createContext<EventStreamValue | null>(null);
