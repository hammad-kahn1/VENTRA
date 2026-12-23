import type { DateRange } from "@/components/shared/date-range-filter";
import { addDaysIso, formatDate, todayIso } from "@/lib/utils";

export type Bucketed = { period: string } & Record<string, number | string>;

const MONTH_FORMAT = new Intl.DateTimeFormat(undefined, { month: "short", year: "numeric", timeZone: "UTC" });

/**
 * Turns sparse per-day report rows into a continuous series: one point per day for ranges
 * up to ~3 months, one per month beyond that. Days without activity count as zero.
 */
export function bucketize<Row extends { date: string }>(
  rows: Row[],
  range: DateRange,
  fields: { key: string; value: (row: Row) => number }[],
): Bucketed[] {
  const dates = rows.map((row) => row.date).sort();
  const start = range.start_date || dates[0];
  const end = range.end_date || todayIso();
  if (!start) return [];
  const days = Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1;
  const monthly = days > 92;
  const keyOf = (iso: string) => (monthly ? iso.slice(0, 7) : iso);
  const buckets = new Map<string, Bucketed>();
  for (let cursor = start; cursor <= end; cursor = monthly ? nextMonth(cursor) : addDaysIso(cursor, 1)) {
    const key = keyOf(cursor);
    if (!buckets.has(key)) {
      buckets.set(key, {
        period: monthly ? MONTH_FORMAT.format(new Date(`${key}-01T00:00:00Z`)) : formatDate(key, "short"),
        ...Object.fromEntries(fields.map((field) => [field.key, 0])),
      });
    }
  }
  for (const row of rows) {
    const bucket = buckets.get(keyOf(row.date));
    if (!bucket) continue;
    for (const field of fields) bucket[field.key] = Math.round(((bucket[field.key] as number) + field.value(row)) * 100) / 100;
  }
  return [...buckets.values()];
}

function nextMonth(iso: string) {
  const [year, month] = iso.slice(0, 7).split("-").map(Number);
  return month === 12 ? `${year + 1}-01-01` : `${year}-${String(month + 1).padStart(2, "0")}-01`;
}

