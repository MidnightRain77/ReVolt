import { render, screen } from '@testing-library/react';
import type { Forecast, Warranty } from '@/api/types';
import { ForecastChart } from '../ForecastChart';
import { forecastRows } from '../forecast';

const forecast: Forecast = {
  points: [
    { t_years: 0, mean: 95.861, sigma: 0.3559 },
    { t_years: 1, mean: 94.361, sigma: 1.0878 },
    { t_years: 2, mean: 92.861, sigma: 2.0688 },
  ],
  t_end_years: 4.227,
  p_below_floor: 3.2e-6,
};

const warranty: Warranty = {
  years: 8,
  ends_on: '2030-02-01',
  soh_floor_pct: 70,
  miles_remaining: 91550,
  years_remaining: 4.227,
};

describe('forecastRows', () => {
  it('turns each point into a CI90 band around the mean', () => {
    const rows = forecastRows(forecast);

    expect(rows).toHaveLength(3);
    expect(rows[0]?.low).toBeCloseTo(95.861 - 1.645 * 0.3559, 6);
    expect(rows[0]?.high).toBeCloseTo(95.861 + 1.645 * 0.3559, 6);
    expect(rows[2]?.band[1]).toBeGreaterThan(rows[2]?.mean ?? 0);
    // The band must widen as the horizon grows (more uncertainty, never less).
    const widths = rows.map((row) => row.high - row.low);
    expect(widths[0]).toBeLessThan(widths[1] ?? 0);
    expect(widths[1]).toBeLessThan(widths[2] ?? 0);
  });
});

describe('ForecastChart', () => {
  it('draws the confidence band, the mean line and the warranty floor', () => {
    const { container } = render(<ForecastChart forecast={forecast} warranty={warranty} />);

    expect(screen.getByTestId('forecast-chart')).toBeInTheDocument();
    expect(screen.getAllByText(/90% CI band/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Mean SoH/)).toBeInTheDocument();
    expect(screen.getAllByText(/Floor 70%/).length).toBeGreaterThan(0);

    // The Area series and the floor reference line really reached the SVG.
    expect(container.querySelector('.recharts-area-area')).not.toBeNull();
    expect(container.querySelector('.recharts-line-curve')).not.toBeNull();
    expect(screen.getByText(/Warranty floor 70%/)).toBeInTheDocument();
    expect(screen.getByText('Warranty end')).toBeInTheDocument();
    expect(screen.getByText(/Probability of dropping below the 70% floor/)).toBeInTheDocument();
  });
});
