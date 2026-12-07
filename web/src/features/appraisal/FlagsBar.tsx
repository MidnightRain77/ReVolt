import { flagInfo } from '@/lib/flags';
import { cx } from '@/lib/cx';

/**
 * Fusion flags with a plain-language tooltip (visible on hover and on keyboard focus).
 * An empty flag list is stated explicitly, so "no flags" cannot be confused with "not loaded".
 */
export function FlagsBar({ flags }: { flags: string[] }) {
  if (flags.length === 0) {
    return (
      <p className="text-2xs text-slate">
        No exception flags — the evidence sources agree and the interval is tight.
      </p>
    );
  }

  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Appraisal flags">
      {flags.map((flag) => {
        const info = flagInfo(flag);
        return (
          <li key={flag} className="group relative">
            <button
              type="button"
              className="focus-ring inline-flex items-center gap-1 rounded-full border border-amber/30 bg-amber/10 px-2 py-0.5 text-2xs font-semibold uppercase tracking-wide text-amber"
              aria-describedby={`flag-${flag}`}
            >
              <span aria-hidden="true">●</span>
              {info.label}
            </button>
            <span
              id={`flag-${flag}`}
              role="tooltip"
              className={cx(
                'pointer-events-none absolute left-0 top-full z-20 mt-1 w-56 rounded-md border border-slate/20 bg-white p-2 text-2xs font-normal normal-case tracking-normal text-ink shadow-pop',
                'invisible opacity-0 transition group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100',
              )}
            >
              {info.description}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
