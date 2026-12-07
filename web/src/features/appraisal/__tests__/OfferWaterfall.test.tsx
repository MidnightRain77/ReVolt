import { render, screen } from '@testing-library/react';
import type { Offer } from '@/api/types';
import { OfferWaterfall } from '../OfferWaterfall';
import { buildWaterfall } from '../waterfall';

const offer: Offer = {
  v_book_usd: 22449.87,
  battery_adj_usd: -6.205480376421628,
  reserve_usd: 0,
  offer_usd: 22443.664519623577,
  p_below_floor: 0,
  coverage: 1,
  k_usd_per_soh_pt: 108.87,
};

describe('buildWaterfall', () => {
  it('reconciles book + battery adjustment − reserve to the offer', () => {
    const rows = buildWaterfall(offer);

    expect(rows.map((row) => row.label)).toEqual([
      'Book value',
      'Battery adjustment',
      'Risk reserve',
      'Offer',
    ]);
    expect(rows[1]?.delta).toBeCloseTo(-6.205, 3);
    expect(rows[2]?.delta).toBeCloseTo(0, 6);
    expect(rows[3]?.value).toBeCloseTo(rows[0]!.value - 6.205, 2);
    expect(rows[3]?.value).toBeCloseTo(offer.offer_usd, 2);
  });

  it('subtracts a real reserve rather than adding it', () => {
    const rows = buildWaterfall({ ...offer, reserve_usd: 1368.2 });
    expect(rows[2]?.delta).toBeCloseTo(-1368.2, 2);
    expect(rows[3]?.value).toBeCloseTo(offer.v_book_usd + offer.battery_adj_usd - 1368.2, 2);
  });
});

describe('OfferWaterfall', () => {
  it('shows every step and the reconciling equation', () => {
    render(<OfferWaterfall offer={offer} />);

    expect(screen.getByTestId('waterfall-book')).toHaveTextContent('$22,449.87');
    expect(screen.getByTestId('waterfall-adjustment')).toHaveTextContent('$22,443.66');
    expect(screen.getByTestId('waterfall-reserve')).toHaveTextContent('$22,443.66');
    expect(screen.getByTestId('waterfall-offer')).toHaveTextContent('$22,443.66');
    expect(screen.getByTestId('offer-equation')).toHaveTextContent(
      '$22,449.87 −$6.21 − $0.00 = $22,443.66',
    );
  });

  it('renders the evidence bonus ladder with unavailable steps greyed out', () => {
    render(
      <OfferWaterfall
        offer={offer}
        ladder={{
          steps: [
            { name: 'prior_only', label: 'Prior only', available: true, bonus_usd: 0 },
            { name: 'charging', label: '+ charging history', available: false },
            { name: 'obd_partner', label: '+ OBD / partner', available: true, bonus_usd: 637.12 },
          ],
          evidence_bonus_usd: 637.12,
        }}
      />,
    );

    expect(screen.getByText('Prior only')).toBeInTheDocument();
    expect(screen.getByText('+ OBD / partner')).toBeInTheDocument();
    expect(screen.getByText('no data')).toBeInTheDocument();
    // Once as the step's bonus, once as the ladder total.
    expect(screen.getAllByText('+$637.12')).toHaveLength(2);
  });
});
