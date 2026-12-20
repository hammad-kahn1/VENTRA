"use client";

import * as React from "react";

import { cn } from "@/lib/utils";

export interface ChartSeries {
  /** Data key in each row. */
  key: string;
  label: string;
  /** CSS colour, normally a token such as `var(--chart-1)`. Assign in fixed order. */
  color: string;
}

/** Categorical colours in their validated order. Never cycle past the end. */
export const chartColors = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)"];

export const axisProps = {
  stroke: "var(--chart-grid)",
  tick: { fill: "var(--chart-axis)", fontSize: 12 },
  tickLine: false,
  axisLine: false,
} as const;

export function ChartLegend({ series, className }: { series: ChartSeries[]; className?: string }) {
  if (series.length < 2) return null;
  return (
    <ul className={cn("flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted-foreground", className)}>
      {series.map((s) => (
        <li key={s.key} className="flex items-center gap-1.5">
          <span aria-hidden className="size-2.5 rounded-sm" style={{ background: s.color }} />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

interface TooltipPayloadItem {
  dataKey?: string | number;
  value?: number | string;
  color?: string;
}

interface ChartTooltipProps {
  active?: boolean;
  label?: string | number;
  payload?: TooltipPayloadItem[];
  series: ChartSeries[];
  formatValue: (value: number) => string;
}

/** Tooltip body shared by every chart; values use text colours, the swatch carries identity. */
export function ChartTooltip({ active, label, payload, series, formatValue }: ChartTooltipProps) {
  if (!active || !payload?.length) return null;
  return (
    <div className="min-w-40 rounded-lg border border-border bg-popover px-3 py-2.5 text-xs shadow-overlay">
      <p className="mb-1.5 font-semibold text-foreground">{label}</p>
      <ul className="space-y-1">
        {payload.map((item) => {
          const s = series.find((entry) => entry.key === item.dataKey);
          if (!s) return null;
          return (
            <li key={s.key} className="flex items-center gap-2">
              <span aria-hidden className="size-2.5 rounded-sm" style={{ background: s.color }} />
              <span className="flex-1 text-muted-foreground">{s.label}</span>
              <span className="font-medium tabular-nums text-foreground">
                {formatValue(Number(item.value ?? 0))}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Accessible tabular fallback shown when a user switches a chart to table view. */
export function ChartDataTable<T extends Record<string, unknown>>({
  data,
  xKey,
  xLabel,
  series,
  formatValue,
}: {
  data: T[];
  xKey: keyof T & string;
  xLabel: string;
  series: ChartSeries[];
  formatValue: (value: number) => string;
}) {
  return (
    <div className="max-h-72 overflow-auto rounded-md border border-border">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-muted">
          <tr>
            <th scope="col" className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground">
              {xLabel}
            </th>
            {series.map((s) => (
              <th key={s.key} scope="col" className="px-3 py-2 text-right text-xs font-semibold text-muted-foreground">
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((row, index) => (
            <tr key={index} className="border-t border-border">
              <th scope="row" className="px-3 py-2 text-left font-medium">
                {String(row[xKey])}
              </th>
              {series.map((s) => (
                <td key={s.key} className="px-3 py-2 text-right tabular-nums">
                  {formatValue(Number(row[s.key] ?? 0))}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
