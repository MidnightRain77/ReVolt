export const ROUTE_LABELS: Record<string, string> = {
  CPO: 'Certified pre-owned',
  RETAIL: 'Retail',
  WHOLESALE: 'Wholesale',
  SECOND_LIFE: 'Second life',
};

export const ROUTE_TONES: Record<string, 'teal' | 'navy' | 'amber' | 'coral'> = {
  CPO: 'teal',
  RETAIL: 'navy',
  WHOLESALE: 'amber',
  SECOND_LIFE: 'coral',
};

export function routeLabel(route: string | null | undefined): string {
  if (!route) return 'Not routed';
  return ROUTE_LABELS[route] ?? route;
}
