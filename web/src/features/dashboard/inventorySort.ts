import type { InventoryRow } from '@/api/types';

export type InventorySortKey = 'vin' | 'model' | 'soh' | 'route' | 'alerts';
export type SortDirection = 'asc' | 'desc';

/** Risk order, not alphabetical: the dashboard sorts routes by how far the car is from retail. */
const ROUTE_RANK: Record<string, number> = {
  CPO: 0,
  RETAIL: 1,
  WHOLESALE: 2,
  SECOND_LIFE: 3,
  UNROUTED: 4,
};

export function sortInventory(
  rows: InventoryRow[],
  key: InventorySortKey,
  direction: SortDirection,
): InventoryRow[] {
  const sorted = [...rows].sort((left, right) => {
    let compare = 0;
    switch (key) {
      case 'soh':
        compare = left.sohMean - right.sohMean;
        break;
      case 'alerts':
        compare = left.openAlerts - right.openAlerts;
        break;
      case 'route':
        compare = (ROUTE_RANK[left.route] ?? 9) - (ROUTE_RANK[right.route] ?? 9);
        break;
      case 'model':
        compare = left.model.localeCompare(right.model);
        break;
      default:
        compare = left.vin.localeCompare(right.vin);
    }
    if (compare === 0) {
      compare = left.vin.localeCompare(right.vin);
    }
    return direction === 'asc' ? compare : -compare;
  });
  return sorted;
}

/** Substring search over VIN and model, plus an optional exact route filter. */
export function filterInventory(
  rows: InventoryRow[],
  query: string,
  route: string,
): InventoryRow[] {
  const needle = query.trim().toLowerCase();
  return rows.filter((row) => {
    if (route && row.route !== route) return false;
    if (!needle) return true;
    return row.vin.toLowerCase().includes(needle) || row.model.toLowerCase().includes(needle);
  });
}
