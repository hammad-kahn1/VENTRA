"use client";

import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { addDaysIso, todayIso } from "@/lib/utils";

export interface DateRange {
  start_date: string;
  end_date: string;
}

const PRESETS: { value: string; label: string; days: number | null }[] = [
  { value: "30", label: "Last 30 days", days: 30 },
  { value: "90", label: "Last 90 days", days: 90 },
  { value: "365", label: "Last 12 months", days: 365 },
  { value: "all", label: "All time", days: null },
  { value: "custom", label: "Custom range", days: null },
];

export function rangeForPreset(preset: string): DateRange {
  const option = PRESETS.find((item) => item.value === preset);
  if (!option || option.days === null) return { start_date: "", end_date: "" };
  const today = todayIso();
  return { start_date: addDaysIso(today, -(option.days - 1)), end_date: today };
}

/** Preset or custom date range, as YYYY-MM-DD strings ("" for open-ended). */
export function DateRangeFilter({
  preset,
  range,
  onChange,
}: {
  preset: string;
  range: DateRange;
  onChange: (preset: string, range: DateRange) => void;
}) {
  const invalid = Boolean(range.start_date && range.end_date && range.start_date > range.end_date);
  return (
    <div className="flex flex-wrap items-end gap-2">
      <Select value={preset} onValueChange={(next) => onChange(next, next === "custom" ? range : rangeForPreset(next))}>
        <SelectTrigger className="w-44" aria-label="Date range">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {PRESETS.map((item) => (
            <SelectItem key={item.value} value={item.value}>
              {item.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {preset === "custom" ? (
        <>
          <Input
            type="date"
            aria-label="From date"
            className="w-40"
            value={range.start_date}
            max={range.end_date || undefined}
            onChange={(event) => onChange("custom", { ...range, start_date: event.target.value })}
          />
          <Input
            type="date"
            aria-label="To date"
            className="w-40"
            value={range.end_date}
            min={range.start_date || undefined}
            aria-invalid={invalid || undefined}
            onChange={(event) => onChange("custom", { ...range, end_date: event.target.value })}
          />
        </>
      ) : null}
      {invalid ? <p className="w-full text-xs text-danger" role="alert">The start date must be on or before the end date.</p> : null}
    </div>
  );
}
