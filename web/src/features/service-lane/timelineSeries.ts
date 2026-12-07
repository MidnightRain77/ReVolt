import type { Forecast, TimelineReading } from '@/api/types';

const Z90 = 1.645;

export type TimelinePoint = {
  t: number;
  mean: number | null;
  band: [number, number] | null;
  soh: number | null;
};

/**
 * Merges the Kalman forecast with the measured service-lane readings into one x-axis so Recharts
 * can draw the mean line, its CI90 band and the reading dots together. The forecast is clipped at
 * the warranty end (CLAUDE.md §11 screen 6).
 */
export function timelineSeries(
  forecast: Forecast | undefined,
  readings: TimelineReading[],
  warrantyEndYears: number | undefined,
): TimelinePoint[] {
  const points = forecast?.points ?? [];
  const lastT = points.length > 0 ? (points[points.length - 1]?.t_years ?? 10) : 10;
  const end = warrantyEndYears ?? lastT;
  const horizon = Math.max(lastT, end);
  const clipped = points.filter((point) => point.t_years <= end + 1e-9);
  const visibleReadings = readings.filter((reading) => reading.tYears <= horizon + 1e-9);

  const times = Array.from(
    new Set([
      ...clipped.map((point) => point.t_years),
      ...visibleReadings.map((reading) => reading.tYears),
      end,
    ]),
  ).sort((left, right) => left - right);

  return times.map((t) => {
    const exact = clipped.find((point) => Math.abs(point.t_years - t) < 1e-9);
    let mean: number | null = null;
    let band: [number, number] | null = null;

    if (exact) {
      mean = exact.mean;
      band = [exact.mean - Z90 * exact.sigma, exact.mean + Z90 * exact.sigma];
    } else {
      const before = [...clipped].reverse().find((point) => point.t_years < t);
      const after = clipped.find((point) => point.t_years > t);
      if (before && after) {
        const weight = (t - before.t_years) / (after.t_years - before.t_years);
        const value = before.mean + (after.mean - before.mean) * weight;
        const sigma = before.sigma + (after.sigma - before.sigma) * weight;
        mean = value;
        band = [value - Z90 * sigma, value + Z90 * sigma];
      }
    }

    const reading = visibleReadings.find((item) => Math.abs(item.tYears - t) < 1e-9);
    return { t, mean, band, soh: reading?.soh ?? null };
  });
}
