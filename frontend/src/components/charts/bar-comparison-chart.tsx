"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartCard } from "./chart-card";
import { axisProps, ChartDataTable, ChartLegend, ChartTooltip, type ChartSeries } from "./chart-primitives";

interface BarComparisonChartProps<T extends Record<string, unknown>> {
  title: string;
  description?: string;
  data: T[] | undefined;
  xKey: keyof T & string;
  xLabel?: string;
  series: ChartSeries[];
  /** Horizontal bars suit long category names. */
  layout?: "vertical" | "horizontal";
  formatValue?: (value: number) => string;
  formatAxis?: (value: number) => string;
  height?: number;
  isLoading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  isRetrying?: boolean;
  className?: string;
}

/** Magnitude comparison across categories. */
export function BarComparisonChart<T extends Record<string, unknown>>({
  title,
  description,
  data,
  xKey,
  xLabel = "Category",
  series,
  layout = "vertical",
  formatValue = (v) => String(v),
  formatAxis = formatValue,
  height = 280,
  isLoading,
  error,
  onRetry,
  isRetrying,
  className,
}: BarComparisonChartProps<T>) {
  const rows = data ?? [];
  // Recharts types data keys per row shape; the generic row is widened for it.
  const plotRows = rows as Record<string, unknown>[];
  const plotKey = xKey as string;
  const horizontal = layout === "horizontal";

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
        <BarChart
          data={plotRows}
          layout={horizontal ? "vertical" : "horizontal"}
          margin={{ top: 4, right: 8, bottom: 0, left: 0 }}
          barGap={2}
          barCategoryGap="28%"
        >
          <CartesianGrid vertical={horizontal} horizontal={!horizontal} stroke="var(--chart-grid)" />
          {horizontal ? (
            <>
              <XAxis type="number" {...axisProps} tickFormatter={formatAxis} />
              <YAxis type="category" dataKey={plotKey} {...axisProps} width={112} />
            </>
          ) : (
            <>
              <XAxis dataKey={plotKey} {...axisProps} dy={8} />
              <YAxis {...axisProps} width={56} tickFormatter={formatAxis} />
            </>
          )}
          <Tooltip
            cursor={{ fill: "var(--highlight)", opacity: 0.6 }}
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
            <Bar
              key={s.key}
              dataKey={s.key}
              name={s.label}
              fill={s.color}
              radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]}
              maxBarSize={36}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
