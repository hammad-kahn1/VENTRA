/**
 * Helpers for the demo data layer used until each module is wired to the API.
 * Append `?demo=empty` or `?demo=error` to a page URL to preview its empty and
 * error states.
 */
export type DemoMode = "normal" | "empty" | "error";

export function getDemoMode(): DemoMode {
  if (typeof window === "undefined") return "normal";
  const mode = new URLSearchParams(window.location.search).get("demo");
  return mode === "empty" || mode === "error" ? mode : "normal";
}

export function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** Resolves demo data after a short delay, honouring the `?demo=` preview mode. */
export async function mockResponse<T>(data: T, empty: T, ms = 700): Promise<T> {
  await delay(ms);
  const mode = getDemoMode();
  if (mode === "error") throw new Error("Demo error: the data could not be loaded.");
  return mode === "empty" ? empty : data;
}
