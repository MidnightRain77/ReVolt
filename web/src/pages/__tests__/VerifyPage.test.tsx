import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VerifyPage } from '../VerifyPage';

const base = {
  id: 'c1',
  issuedAt: '2026-12-01T10:00:00Z',
  signature: 'abcdef0123456789'.repeat(4),
  payload: {
    vin: 'KM8KR8A1XNU900002',
    model: 'Hyundai Kona Electric 2022',
    soh_mean: 90.2,
    ci90_low: 89.6,
    ci90_high: 90.8,
    lcb: 89.5,
    route: 'CPO',
    model_version: 'v1',
  },
  qrContent: 'http://localhost:3000/verify/c1',
};

function renderVerify(body: typeof base & { status: 'VALID' | 'TAMPERED' | 'REVOKED' }) {
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () =>
        new Response(JSON.stringify(body), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
    ),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/verify/c1']}>
        <Routes>
          <Route path="/verify/:id" element={<VerifyPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('VerifyPage', () => {
  it('shows a valid certificate with its payload', async () => {
    renderVerify({ ...base, status: 'VALID' });

    expect(await screen.findByText('This certificate is genuine')).toBeInTheDocument();
    expect(screen.getByText('VALID')).toBeInTheDocument();
    expect(screen.getByText('KM8KR8A1XNU900002')).toBeInTheDocument();
    expect(screen.getByText('90.2%')).toBeInTheDocument();
    expect(screen.getByText('89.6% – 90.8%')).toBeInTheDocument();
  });

  it('reports an altered payload as tampered', async () => {
    renderVerify({ ...base, status: 'TAMPERED' });

    expect(await screen.findByText('This certificate has been altered')).toBeInTheDocument();
    expect(screen.getByText('TAMPERED')).toBeInTheDocument();
    expect(screen.getByText(/Do not rely on the figures below/)).toBeInTheDocument();
  });

  it('reports a revoked certificate', async () => {
    renderVerify({ ...base, status: 'REVOKED' });

    expect(await screen.findByText('This certificate was revoked')).toBeInTheDocument();
    expect(screen.getByText('REVOKED')).toBeInTheDocument();
  });
});
