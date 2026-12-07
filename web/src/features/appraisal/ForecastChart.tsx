import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Card, CardHeader } from '@/components/ui';
import type { Forecast, Warranty } from '@/api/types';
import { num } from '@/lib/format';
import { forecastRows } from './forecast';

const RESALE_HORIZON_YEARS = 1;

/**
 * The battery forecast (CLAUDE.md §11 screen 2): CI90 band, mean line, the warranty floor and the
 * warranty end, with "today" and the resale horizon marked. The band widening to the right is the
 * point — uncertainty grows with time.
 */
export function ForecastChart({
  forecast,
  warranty,
}: {
  forecast: Forecast | undefined;
  warranty: Warranty | undefined;
}) {
  const rows = forecast ? forecastRows(forecast) : [];
  const floor = warranty?.soh_floor_pct ?? 70;
  const warrantyEnd = warranty?.years_remaining;
  const lowest = Math.min(...rows.map((row) => row.low), floor);
  const yMin = Math.max(0, Math.floor(lowest - 4));
  const yMax = Math.max(100, Math.ceil(Math.max(...rows.map((row) => row.high), 100)));

  return (
    <div data-testid="forecast-chart">
      <Card>
        <CardHeader
          title="Battery forecast"
          hint="SoH over the next 10 years · shaded band is the 90% confidence interval"
          action={
            <div className="flex flex-wrap items-center gap-2 text-2xs text-slate">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-3 rounded-sm bg-teal/25" aria-hidden="true" /> 90% CI band
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-0.5 w-3 bg-navy" aria-hidden="true" /> Mean SoH
              </span>
              <span className="inline-flex items-center gap-1">
                <span
                  className="h-0.5 w-3 border-t border-dashed border-amber"
                  aria-hidden="true"
                />{' '}
                Floor {num(floor, 0)}%
              </span>
            </div>
          }
        />
        <div className="p-3">
          {rows.length === 0 ? (
            <p className="p-4 text-xs text-slate">No forecast was returned for this appraisal.</p>
          ) : (
            <>
              <div className="h-[300px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={rows} margin={{ top: 12, right: 24, bottom: 8, left: 0 }}>
                    <CartesianGrid stroke="#E4EBEE" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="t"
                      type="number"
                      domain={[0, 'dataMax']}
                      ticks={[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]}
                      tickFormatter={(value: number) => `${value}y`}
                      tick={{ fontSize: 11, fill: '#6B7B85' }}
                      stroke="#C9D4D9"
                    />
                    <YAxis
                      domain={[yMin, yMax]}
                      tickFormatter={(value: number) => `${value}%`}
                      tick={{ fontSize: 11, fill: '#6B7B85' }}
                      stroke="#C9D4D9"
                      width={42}
                    />
                    <Tooltip
                      formatter={(value: number | [number, number], name: string) => {
                        if (Array.isArray(value)) {
                          return [`${num(value[0])}% – ${num(value[1])}%`, name];
                        }
                        return [`${num(value)}%`, name];
                      }}
                      labelFormatter={(value: number) => `+${value} years`}
                      contentStyle={{
                        fontSize: 11,
                        borderRadius: 8,
                        border: '1px solid rgba(107,123,133,0.3)',
                      }}
                    />
                    <Area
                      type="monotone"
                      dataKey="band"
                      name="90% CI band"
                      stroke="none"
                      fill="#16A085"
                      fillOpacity={0.16}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="mean"
                      name="Mean SoH"
                      stroke="#13202B"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <ReferenceLine
                      y={floor}
                      stroke="#C9801A"
                      strokeDasharray="5 4"
                      label={{
                        value: `Warranty floor ${num(floor, 0)}%`,
                        position: 'insideBottomRight',
                        fill: '#C9801A',
                        fontSize: 10,
                      }}
                    />
                    {warrantyEnd !== undefined ? (
                      <ReferenceLine
                        x={warrantyEnd}
                        stroke="#D9472B"
                        strokeDasharray="2 4"
                        label={{
                          value: 'Warranty end',
                          position: 'insideTopRight',
                          fill: '#D9472B',
                          fontSize: 10,
                        }}
                      />
                    ) : null}
                    <ReferenceLine
                      x={0}
                      stroke="#6B7B85"
                      label={{
                        value: 'Today',
                        position: 'insideTopLeft',
                        fill: '#6B7B85',
                        fontSize: 10,
                      }}
                    />
                    <ReferenceLine
                      x={RESALE_HORIZON_YEARS}
                      stroke="#6B7B85"
                      strokeDasharray="2 2"
                      label={{
                        value: 'Resale +12 mo',
                        position: 'insideBottom',
                        fill: '#6B7B85',
                        fontSize: 10,
                      }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <p className="px-1 pt-1 text-2xs text-slate">
                {forecast?.t_end_years !== undefined
                  ? `Warranty ends in ${num(forecast.t_end_years, 1)} years. `
                  : ''}
                {forecast?.p_below_floor !== undefined
                  ? `Probability of dropping below the ${num(floor, 0)}% floor by then: ${num(
                      forecast.p_below_floor * 100,
                      2,
                    )}%.`
                  : null}
              </p>
            </>
          )}
        </div>
      </Card>
    </div>
  );
}
