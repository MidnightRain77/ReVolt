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

const evalSummary = {
  synthetic: true,
  caption: 'Synthetic fleet (calibrated to Geotab rates)',
  dataset: { held_out_vehicles: 1500, model_version: 'rv-test', k_usd_per_soh_pt: 108.87 },
  ablation: [
    {
      level: 4,
      label: '+ OBD',
      n: 1500,
      mae: 0.59,
      rmse: 0.76,
      coverage: 0.875,
      mean_ci_half_width: 1.15,
    },
  ],
  offers: { revolt: { mae: 224 }, battery_blind: { mae: 265 } },
  impact: {
    assumptions: { trade_ins_per_year: 180, cpo_premium_usd: 750 },
    per_dealership_year: {
      losses_avoided_usd: 34809,
      certified_premium_usd: 116280,
      total_benefit_usd: 154242,
      kwh_first_life: 12277,
      kwh_second_life: 158,
      co2_avoided_tonnes: 9.5,
    },
    roi: { annual_cost_usd: 13809.52, multiple: 11.17 },
  },
};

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
        const body = url.includes('/inventory')
          ? inventory
          : url.includes('/eval-summary')
            ? evalSummary
            : portfolio;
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

    // The Impact panel only ever shows what `make eval` measured on the held-out fleet.
    expect(await screen.findByText('$154,242')).toBeInTheDocument();
    expect(screen.getByText('11.2× ROI')).toBeInTheDocument();
    expect(screen.getByText('Held-out evaluation · 1,500 vehicles')).toBeInTheDocument();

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
