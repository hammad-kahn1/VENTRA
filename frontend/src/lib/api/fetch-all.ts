import { apiFetch } from "./client";

const PAGE_SIZE = 100;
/** Upper bound on pages fetched for one list, so a runaway loop cannot hammer the API. */
const MAX_PAGES = 50;

type Params = Record<string, string | number | boolean | undefined | null>;

/** Reads every page of a limit/offset list endpoint. */
export async function fetchAll<T>(path: string, params: Params = {}): Promise<T[]> {
  const records: T[] = [];
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const rows = await apiFetch<T[]>(path, {
      cache: "no-store",
      query: { ...params, limit: PAGE_SIZE, offset: page * PAGE_SIZE },
    });
    records.push(...rows);
    if (rows.length < PAGE_SIZE) break;
  }
  return records;
}
