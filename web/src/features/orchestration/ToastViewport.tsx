import { useEventStream } from './useEventStream';

const TONES: Record<'teal' | 'amber' | 'coral', string> = {
  teal: 'border-teal/30 bg-mint/90',
  amber: 'border-amber/30 bg-amber/10',
  coral: 'border-coral/30 bg-coral/10',
};

/** Live alert toasts, bottom-right, keyboard dismissable (CLAUDE.md §11 screen 6). */
export function ToastViewport() {
  const { toasts, dismiss } = useEventStream();
  if (toasts.length === 0) return null;
  return (
    <div
      className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(22rem,calc(100vw-2rem))] flex-col gap-2"
      aria-live="polite"
      aria-atomic="false"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role="status"
          className={`pointer-events-auto rounded-card border px-3.5 py-3 shadow-card backdrop-blur ${TONES[toast.tone]}`}
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-2xs font-semibold uppercase tracking-wide text-ink">
                {toast.title}
              </p>
              {toast.body ? (
                <p className="mt-1 text-xs leading-relaxed text-ink/80">{toast.body}</p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => dismiss(toast.id)}
              className="focus-ring -mr-1 -mt-1 rounded p-1 text-slate hover:text-ink"
              aria-label="Dismiss notification"
            >
              ×
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
