import { describe, expect, it } from 'vitest';
import type { InventoryRow } from '@/api/types';
import { filterInventory, sortInventory } from '../inventorySort';

function row(vin: string, soh: number, route: string, alerts = 0): InventoryRow {
  return {
    vin,
    model: `Model ${vin.slice(-1)}`,
    synthetic: true,
    sohMean: soh,
    ciLow: soh - 1,
    ciHigh: soh + 1,
    route,
    flags: [],
    openAlerts: alerts,
    createdAt: '2026-12-01T00:00:00Z',
  };
}

const rows = [
  row('VIN-C', 95.2, 'CPO', 0),
  row('VIN-A', 84.1, 'SECOND_LIFE', 3),
  row('VIN-B', 89.9, 'WHOLESALE', 1),
];

describe('sortInventory', () => {
  it('sorts by SoH ascending and descending without mutating the input', () => {
    expect(sortInventory(rows, 'soh', 'asc').map((item) => item.vin)).toEqual([
      'VIN-A',
      'VIN-B',
      'VIN-C',
    ]);
    expect(sortInventory(rows, 'soh', 'desc').map((item) => item.vin)).toEqual([
      'VIN-C',
      'VIN-B',
      'VIN-A',
    ]);
    expect(rows.map((item) => item.vin)).toEqual(['VIN-C', 'VIN-A', 'VIN-B']);
  });

  it('sorts routes by risk order rather than alphabetically', () => {
    expect(sortInventory(rows, 'route', 'asc').map((item) => item.route)).toEqual([
      'CPO',
      'WHOLESALE',
      'SECOND_LIFE',
    ]);
  });

  it('sorts by VIN and by open alerts', () => {
    expect(sortInventory(rows, 'vin', 'asc').map((item) => item.vin)).toEqual([
      'VIN-A',
      'VIN-B',
      'VIN-C',
    ]);
    expect(sortInventory(rows, 'alerts', 'desc').map((item) => item.openAlerts)).toEqual([3, 1, 0]);
  });
});

describe('filterInventory', () => {
  it('matches VIN or model case-insensitively and filters by route', () => {
    expect(filterInventory(rows, 'vin-b', '').map((item) => item.vin)).toEqual(['VIN-B']);
    expect(filterInventory(rows, 'Model C', '').map((item) => item.vin)).toEqual(['VIN-C']);
    expect(filterInventory(rows, '', 'WHOLESALE').map((item) => item.vin)).toEqual(['VIN-B']);
    expect(filterInventory(rows, 'nope', '')).toHaveLength(0);
  });
});
