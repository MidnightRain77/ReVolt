import type { Forecast } from '@/api/types';

const Z90 = 1.645;

export type ForecastRow = {
  t: number;
  mean: number;
  low: number;
  high: number;
  band: [number, number];
};

/** The CI90 band around the mean, one row per forecast point. */
export function forecastRows(forecast: Forecast): ForecastRow[] {
  return forecast.points.map((point) => {
    const low = point.mean - Z90 * point.sigma;
    const high = point.mean + Z90 * point.sigma;
    return { t: point.t_years, mean: point.mean, low, high, band: [low, high] };
  });
}
