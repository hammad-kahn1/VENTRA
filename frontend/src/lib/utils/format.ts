/** VENTRA is configured for a company in Pakistan: Pakistani formatting and rupees. */
const LOCALE = "en-PK";
export const CURRENCY = "PKR";

/**
 * Money as "Rs 1,250,000.50". Rupee amounts keep both decimals so displayed totals
 * always match the stored paisa (Intl would otherwise round PKR to whole rupees).
 * Compact form for chart axes: "Rs 1.3M".
 */
export function formatCurrency(value: number, currency = CURRENCY, compact = false): string {
  return new Intl.NumberFormat(LOCALE, {
    style: "currency",
    currency,
    notation: compact ? "compact" : "standard",
    minimumFractionDigits: compact ? 0 : 2,
    maximumFractionDigits: compact ? 1 : 2,
  }).format(value);
}

/** Short money for chart axes and tight spaces, e.g. "Rs 1.3M". */
export function formatCompactCurrency(value: number): string {
  return formatCurrency(value, CURRENCY, true);
}

export function formatNumber(value: number, compact = false): string {
  return new Intl.NumberFormat(LOCALE, {
    notation: compact ? "compact" : "standard",
    maximumFractionDigits: 1,
  }).format(value);
}

/** Formats a ratio such as 0.124 as "12.4%". */
export function formatPercent(value: number, digits = 1): string {
  return new Intl.NumberFormat(LOCALE, {
    style: "percent",
    maximumFractionDigits: digits,
  }).format(value);
}

export function formatDate(value: Date | string, style: "short" | "medium" = "medium"): string {
  const date = typeof value === "string" ? new Date(value) : value;
  return new Intl.DateTimeFormat(LOCALE, {
    dateStyle: style,
    timeZone: "UTC",
  }).format(date);
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function formatDateTime(value: Date | string): string {
  const date = typeof value === "string" ? new Date(value) : value;
  return new Intl.DateTimeFormat(LOCALE, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

/** API decimals arrive as strings; trailing zeros are trimmed for quantities. */
export function formatQuantity(value: string | number): string {
  return new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 3 }).format(Number(value));
}

export function formatMoney(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === "" ? "—" : formatCurrency(Number(value));
}

/** "partially_paid" → "Partially paid". */
export function humanize(value: string): string {
  const text = value.replace(/[_:]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/**
 * Adds decimal money strings exactly by working in cents. Financial totals are
 * computed by the API; use this only to total rows the API returned.
 */
export function sumMoney(values: Iterable<string | number>): number {
  let cents = 0;
  for (const value of values) cents += Math.round(Number(value) * 100);
  return cents / 100;
}

/** Today's date as YYYY-MM-DD in the browser's time zone. */
export function todayIso(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
}

export function addDaysIso(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** Whole days from `from` to `to` (both YYYY-MM-DD). */
export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}
