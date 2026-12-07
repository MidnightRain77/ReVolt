import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DashboardPage } from '../DashboardPage';

const portfolio = {
  vehicles: 2,
  syntheticVehicles: 2,
  averageSohMean: 88.4,
  averageCiLow: 87.2,
  averageCiHigh: 89.6,
  routeCounts: { CPO: 1, WHOLESALE: 1 },
  openAlerts: 2,
  kwhFirstLife: 130,
  kwhSecondLife: 42,
  topRisks: [],
};

const inventory = [
  {
    vin: 'VIN-HIGH',
    model: 'Tesla Model 3 2022',
    synthetic: true,
    sohMean: 93.4,
    ciLow: 92.8,
    ciHigh: 94.0,
    route: 'CPO',
    flags: [],
    openAlerts: 0,
    createdAt: '2026-12-01T00:00:00Z',
  },
  {
    vin: 'VIN-LOW',
    model: 'Nissan Leaf 2019',
    synthetic: true,
    sohMean: 81.2,
    ciLow: 80.4,
    ciHigh: 82.0,
    route: 'SECOND_LIFE',
    flags: ['LOW_EVIDENCE'],
    openAlerts: 2,
    createdAt: '2026-12-02T00:00:00Z',
  },
];

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('DashboardPage', () => {
  it('renders the KPIs and sorts the inventory table by SoH on header click', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url =
          typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
        const body = url.includes('/inventory') ? inventory : portfolio;
        return new Response(JSON.stringify(body), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }),
    );

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText('EV inventory')).toBeInTheDocument();
    expect(screen.getByText('Open alerts')).toBeInTheDocument();
    expect(screen.getByText('Pending evaluation (P15)')).toBeInTheDocument();

    const table = await screen.findByRole('table');
    const bodyRows = () =>
      within(table)
        .getAllByRole('row')
        .slice(1)
        .map((tr) => within(tr).getAllByRole('cell')[0]?.textContent ?? '');

    // Default sort: lowest SoH first, because the riskiest car matters most.
    expect(bodyRows()[0]).toContain('VIN-LOW');

    const sohHeader = within(table).getByRole('button', { name: /SoH/ });
    await userEvent.click(sohHeader);

    expect(sohHeader.closest('th')).toHaveAttribute('aria-sort', 'descending');
    expect(bodyRows()[0]).toContain('VIN-HIGH');
  });
});
