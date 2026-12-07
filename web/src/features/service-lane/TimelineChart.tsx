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
import type { Timeline } from '@/api/types';
import { Card, CardHeader } from '@/components/ui';
import { num } from '@/lib/format';
import { timelineSeries } from './timelineSeries';

/**
 * Service-lane battery timeline: measured readings as dots against the Kalman mean, its 90% band,
 * the warranty floor and the warranty end (CLAUDE.md §11 screen 6).
 */
export function TimelineChart({ timeline }: { timeline: Timeline }) {
  const floor = timeline.warranty?.soh_floor_pct ?? 70;
  const warrantyEnd = timeline.warranty?.years_remaining;
  const points = timelineSeries(timeline.forecast, timeline.readings, warrantyEnd);
  const withBand = points.filter((point) => point.band !== null);
  const lowest = Math.min(
    ...withBand.map((point) => point.band?.[0] ?? floor),
    ...timeline.readings.map((reading) => reading.soh),
    floor,
  );
  const yMin = Math.max(0, Math.floor(lowest - 4));

  return (
    <Card>
      <CardHeader
        title="Battery timeline"
        hint="Service-visit readings (dots) against the filtered mean and its 90% band"
        action={
          <div className="flex flex-wrap items-center gap-2 text-2xs text-slate">
            <span className="inline-flex items-center gap-1">
              <span className="h-2 w-3 rounded-sm bg-teal/25" aria-hidden="true" /> 90% band
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-0.5 w-3 bg-navy" aria-hidden="true" /> Mean
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-navy" aria-hidden="true" /> Reading
            </span>
          </div>
        }
      />
      <div className="p-3">
        {points.length === 0 ? (
          <p className="p-4 text-xs text-slate">No forecast is stored for this vehicle yet.</p>
        ) : (
          <>
            <div className="h-[300px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={points} margin={{ top: 12, right: 24, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="#E4EBEE" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="t"
                    type="number"
                    domain={[0, 'dataMax']}
                    tickFormatter={(value: number) => `${num(value, 1)}y`}
                    tick={{ fontSize: 10, fill: '#6B7B85' }}
                    stroke="#C9D4D9"
                  />
                  <YAxis
                    domain={[yMin, 100]}
                    tickFormatter={(value: number) => `${value}%`}
                    tick={{ fontSize: 10, fill: '#6B7B85' }}
                    stroke="#C9D4D9"
                    width={40}
                  />
                  <Tooltip
                    formatter={(value: number | [number, number], name: string) => {
                      if (Array.isArray(value)) {
                        return [`${num(value[0])}% – ${num(value[1])}%`, name];
                      }
                      return [`${num(value)}%`, name];
                    }}
                    labelFormatter={(value: number) => `+${num(value, 1)} years`}
                    contentStyle={{ fontSize: 11, borderRadius: 8 }}
                  />
                  <Area
                    type="monotone"
                    dataKey="band"
                    name="90% band"
                    stroke="none"
                    fill="#16A085"
                    fillOpacity={0.16}
                    isAnimationActive
                    animationDuration={500}
                  />
                  <Line
                    type="monotone"
                    dataKey="mean"
                    name="Kalman mean"
                    stroke="#13202B"
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive
                    animationDuration={500}
                  />
                  <Line
                    type="linear"
                    dataKey="soh"
                    name="Service reading"
                    stroke="none"
                    strokeWidth={0}
                    dot={{ r: 3.5, fill: '#13202B', strokeWidth: 0 }}
                    activeDot={{ r: 5 }}
                    connectNulls={false}
                    isAnimationActive
                    animationDuration={500}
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
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="px-1 pt-1 text-2xs text-slate">
              {timeline.readings.length} measured reading
              {timeline.readings.length === 1 ? '' : 's'}
              {warrantyEnd !== undefined
                ? ` · forecast clipped at the warranty end (${num(warrantyEnd, 1)} years)`
                : ''}
              .
            </p>
          </>
        )}
      </div>
    </Card>
  );
}
