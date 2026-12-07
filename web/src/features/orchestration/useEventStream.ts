import { useContext } from 'react';
import { EventStreamContext, type EventStreamValue } from './stream-context';

export function useEventStream(): EventStreamValue {
  const value = useContext(EventStreamContext);
  if (!value) {
    throw new Error('useEventStream must be used inside EventStreamProvider');
  }
  return value;
}
