import { apiFetch } from "./client";

type Query = Record<string, string | number | boolean | undefined | null>;

/** Zero-based page request, as used by DataTable's server mode. */
export interface PageRequest {
  pageIndex: number;
  pageSize: number;
}

export interface Page<T> {
  rows: T[];
  /** The API returns no total count, so we only know whether one more page exists. */
  hasNextPage: boolean;
}

/** The backend caps `limit` at 100. */
export const MAX_PAGE_SIZE = 99;

/**
 * Fetches one page from a `limit`/`offset` list endpoint.
 * Asks for one extra row: if it arrives, there is a next page.
 */
export async function fetchPage<T>(path: string, page: PageRequest, query: Query = {}): Promise<Page<T>> {
  const pageSize = Math.min(page.pageSize, MAX_PAGE_SIZE);
  const rows = await apiFetch<T[]>(path, {
    query: { ...query, limit: pageSize + 1, offset: page.pageIndex * pageSize },
  });
  return { rows: rows.slice(0, pageSize), hasNextPage: rows.length > pageSize };
}

/** Fetches up to the API's maximum of 100 rows, e.g. for pickers and per-customer summaries. */
export function fetchFirst100<T>(path: string, query: Query = {}): Promise<T[]> {
  return apiFetch<T[]>(path, { query: { ...query, limit: 100, offset: 0 } });
}
