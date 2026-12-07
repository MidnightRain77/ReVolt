import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { cx } from '@/lib/cx';

type ButtonVariant = 'primary' | 'accent' | 'secondary' | 'ghost' | 'danger';
type ButtonSize = 'sm' | 'md';

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-navy text-white hover:bg-ink',
  accent: 'bg-teal text-white hover:bg-[#128a73]',
  secondary: 'border border-slate/30 bg-white text-ink hover:border-slate/60 hover:bg-paper',
  ghost: 'text-ink hover:bg-slate/10',
  danger: 'bg-coral text-white hover:bg-[#bd3c22]',
};

const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: 'h-7 px-2.5 text-xs',
  md: 'h-9 px-3.5 text-sm',
};

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; size?: ButtonSize }
>(function Button({ variant = 'secondary', size = 'md', className, ...props }, ref) {
  return (
    <button
      ref={ref}
      className={cx(
        'focus-ring inline-flex select-none items-center justify-center gap-1.5 rounded-md font-medium transition disabled:cursor-not-allowed disabled:opacity-50',
        BUTTON_VARIANTS[variant],
        BUTTON_SIZES[size],
        className,
      )}
      {...props}
    />
  );
});

type Tone = 'teal' | 'mint' | 'amber' | 'coral' | 'slate' | 'navy';

const BADGE_TONES: Record<Tone, string> = {
  teal: 'bg-teal/10 text-teal border-teal/20',
  mint: 'bg-mint text-teal border-teal/20',
  amber: 'bg-amber/10 text-amber border-amber/25',
  coral: 'bg-coral/10 text-coral border-coral/25',
  slate: 'bg-slate/10 text-slate border-slate/20',
  navy: 'bg-navy/5 text-navy border-navy/15',
};

export function Badge({
  tone = 'slate',
  className,
  title,
  children,
}: {
  tone?: Tone;
  className?: string;
  title?: string;
  children: ReactNode;
}) {
  return (
    <span
      title={title}
      className={cx(
        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-2xs font-semibold uppercase tracking-wide',
        BADGE_TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function Card({
  className,
  children,
  as: Tag = 'section',
}: {
  className?: string;
  children: ReactNode;
  as?: 'section' | 'div' | 'article';
}) {
  return <Tag className={cx('card', className)}>{children}</Tag>;
}

export function CardHeader({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate/10 px-4 py-3">
      <div>
        <h2 className="text-sm font-semibold text-navy">{title}</h2>
        {hint ? <p className="mt-0.5 text-xs text-slate">{hint}</p> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-xs text-slate">
      <span
        aria-hidden="true"
        className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate/30 border-t-teal"
      />
      {label}
    </span>
  );
}

export function Field({
  label,
  htmlFor,
  hint,
  error,
  children,
}: {
  label: string;
  htmlFor?: string;
  hint?: string;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={htmlFor} className="block text-xs font-semibold text-ink">
        {label}
      </label>
      {children}
      {error ? (
        <p role="alert" className="text-2xs font-medium text-coral">
          {error}
        </p>
      ) : hint ? (
        <p className="text-2xs text-slate">{hint}</p>
      ) : null}
    </div>
  );
}

export const inputClass =
  'focus-ring h-9 w-full rounded-md border border-slate/30 bg-white px-3 text-sm text-ink placeholder:text-slate/60';

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-4 py-8 text-center">
      <p className="text-sm font-medium text-ink">{title}</p>
      {children ? <div className="mt-1 text-xs text-slate">{children}</div> : null}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="rounded-md border border-coral/25 bg-coral/5 px-3 py-2 text-xs text-coral"
    >
      {children}
    </p>
  );
}
