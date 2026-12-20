/**
 * The API sends Decimal values (money, quantities) as strings such as "125.50".
 * These helpers convert at the boundary so components work with numbers.
 */
export type DecimalString = string;

export function toNumber(value: DecimalString | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

/** Money for request bodies: 2 decimal places. */
export function toMoneyString(value: number): DecimalString {
  return (Math.round(value * 100) / 100).toFixed(2);
}

/** Quantities for request bodies: up to 3 decimal places. */
export function toQuantityString(value: number): DecimalString {
  return String(Math.round(value * 1000) / 1000);
}
