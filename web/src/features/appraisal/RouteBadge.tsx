import { Badge } from '@/components/ui';
import { cx } from '@/lib/cx';
import { ROUTE_LABELS, ROUTE_TONES } from './routes';

export function RouteBadge({
  route,
  size = 'md',
  showMeaning = false,
}: {
  route: string | null | undefined;
  size?: 'sm' | 'md';
  showMeaning?: boolean;
}) {
  if (!route) {
    return (
      <Badge tone="slate" className={size === 'sm' ? 'text-[10px]' : undefined}>
        Unrouted
      </Badge>
    );
  }
  return (
    <Badge
      tone={ROUTE_TONES[route] ?? 'slate'}
      title={ROUTE_LABELS[route] ?? route}
      className={cx(size === 'sm' ? 'text-[10px]' : undefined)}
    >
      {route.replaceAll('_', '-')}
      {showMeaning ? (
        <span className="font-normal normal-case tracking-normal opacity-80">
          — {ROUTE_LABELS[route] ?? route}
        </span>
      ) : null}
    </Badge>
  );
}
