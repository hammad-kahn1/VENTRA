"use client";

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartCard } from "./chart-card";
import { axisProps, ChartDataTable, ChartLegend, ChartTooltip, type ChartSeries } from "./chart-primitives";

interface AreaTrendChartProps<T extends Record<string, unknown>> {
  title: string;
  description?: string;
  data: T[] | undefined;
  xKey: keyof T & string;
  xLabel?: string;
  series: ChartSeries[];
  formatValue?: (value: number) => string;
  formatAxis?: (value: number) => string;
  height?: number;
  isLoading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  isRetrying?: boolean;
  className?: string;
}

/** Change over time for one to four series, on a single shared y-axis. */
export function AreaTrendChart<T extends Record<string, unknown>>({
  title,
  description,
  data,
  xKey,
  xLabel = "Period",
  series,
  formatValue = (v) => String(v),
  formatAxis = formatValue,
  height = 280,
  isLoading,
  error,
  onRetry,
  isRetrying,
  className,
}: AreaTrendChartProps<T>) {
  const rows = data ?? [];
  // Recharts types data keys per row shape; the generic row is widened for it.
  const plotRows = rows as Record<string, unknown>[];
  const plotKey = xKey as string;
  return (
    <ChartCard
      title={title}
      description={description}
      height={height}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      isRetrying={isRetrying}
      isEmpty={!isLoading && !error && rows.length === 0}
      legend={<ChartLegend series={series} />}
      table={<ChartDataTable data={rows} xKey={xKey} xLabel={xLabel} series={series} formatValue={formatValue} />}
      className={className}
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={plotRows} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
          <defs>
            {series.map((s) => (
              <linearGradient key={s.key} id={`fill-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={s.color} stopOpacity={0.22} />
                <stop offset="100%" stopColor={s.color} stopOpacity={0.02} />
              </linearGradient>
            ))}
          </defs>
          <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
          <XAxis dataKey={plotKey} {...axisProps} dy={8} />
          <YAxis {...axisProps} width={56} tickFormatter={formatAxis} />
          <Tooltip
            cursor={{ stroke: "var(--subtle)", strokeDasharray: "4 4" }}
            content={(props) => (
              <ChartTooltip
                active={props.active}
                label={props.label as string}
                payload={props.payload as never}
                series={series}
                formatValue={formatValue}
              />
            )}
          />
          {series.map((s) => (
            <Area
              key={s.key}
              type="monotone"
              dataKey={s.key}
              name={s.label}
              stroke={s.color}
              strokeWidth={2}
              fill={`url(#fill-${s.key})`}
              activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--card)" }}
              isAnimationActive={false}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
