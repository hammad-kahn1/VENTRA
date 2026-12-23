import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merges class names and resolves conflicting Tailwind utilities. */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export {
  addDaysIso,
  daysBetween,
  CURRENCY,
  formatCompactCurrency,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatMoney,
  formatNumber,
  formatPercent,
  formatQuantity,
  humanize,
  initials,
  sumMoney,
  todayIso,
} from "./format";
export { downloadCsv, type CsvColumn } from "./csv";
