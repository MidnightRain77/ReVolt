import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CustomerOfferPage } from '../CustomerOfferPage';

const VIN = 'KM8KR8A1XNU900002';

const offer = {
  vin: VIN,
  model: 'Hyundai Kona Electric 2022',
  expiresAt: '2026-12-15T12:00:00Z',
  synthetic: true,
  sohMean: 89.4,
  sohSigma: 0.9,
  ciLow: 88.2,
  ciHigh: 90.6,
  lcb: 88.1,
  vBookUsd: 18000,
  batteryAdjUsd: -900,
  reserveUsd: 600,
  offerUsd: 16500,
  route: 'WHOLESALE',
  reasons: ['Tier A only'],
  nextEvidence: 'Tier B / charging history',
  nextAchievableBonusUsd: 750,
};

const uploaded = {
  evidenceId: 'e1',
  rowCount: 12,
  previousOfferUsd: 16500,
  offerUsd: 18250,
  evidenceBonusUsd: 1750,
  appraisal: {
    id: 'a2',
    vin: VIN,
    synthetic: true,
    createdAt: '2026-12-08T12:00:00Z',
    createdBy: 'customer-link',
    sohMean: 90.2,
    sohSigma: 0.35,
    ciLow: 89.6,
    ciHigh: 90.8,
    lcb: 89.5,
    flags: [],
    route: 'CPO',
    reasons: [],
    contributions: [],
    alerts: [],
    payload: {},
  },
};

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/offer/token-1']}>
        <Routes>
          <Route path="/offer/:token" element={<CustomerOfferPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('CustomerOfferPage', () => {
  it('shows the battery health with its range and the plain-language offer breakdown', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(
        async () =>
          new Response(JSON.stringify(offer), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          }),
      ),
    );

    renderPage();

    expect(await screen.findByText(/very likely between/)).toBeInTheDocument();
    expect(screen.getByText('Dealer book value')).toBeInTheDocument();
    expect(screen.getByText('Battery condition adjustment')).toBeInTheDocument();
    expect(screen.getByText('Risk reserve')).toBeInTheDocument();
    expect(screen.getByText(/Unlock up to/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Upload charging history/ })).toBeInTheDocument();
  });

  it('uploads charging history and reports the evidence bonus', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? 'GET';
      if (url.includes('/evidence') && method === 'POST') {
        return new Response(JSON.stringify(uploaded), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(JSON.stringify(offer), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });
    vi.stubGlobal('fetch', fetchMock);

    const { container } = renderPage();
    await screen.findByText(/very likely between/);

    const input = container.querySelector('input[type="file"]');
    expect(input).not.toBeNull();
    const file = new File(
      ['session_id,started_at,soc_start,soc_end,kwh_grid,charger_type,ambient_c\n'],
      'car2_charging.csv',
      { type: 'text/csv' },
    );
    await userEvent.upload(input as HTMLInputElement, file);

    await waitFor(() => expect(screen.getByText('Bonus unlocked')).toBeInTheDocument());
    expect(screen.getByText('+$1,750.00 added to your offer')).toBeInTheDocument();
    expect(screen.getByText(/12 charging sessions read/)).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(
        ([url, init]) =>
          String(url).includes('/api/public/offer/token-1/evidence') &&
          (init as RequestInit | undefined)?.method === 'POST',
      ),
    ).toBe(true);
  });
});
