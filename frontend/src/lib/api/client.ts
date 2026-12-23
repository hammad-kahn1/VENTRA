import { siteConfig } from "@/config/site";

import { getAccessToken } from "@/lib/auth/session";

/** Fired when an authenticated request is rejected because the session ended. */
export const SESSION_EXPIRED_EVENT = "ventra:session-expired";

/** A fresh key for a payment or receipt request; reuse it when retrying the same submission. */
export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

/** An HTTP or network failure with a message that is safe to show to users. */
export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Query = Record<string, string | number | boolean | undefined | null>;

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  query?: Query;
}

function buildUrl(path: string, query?: Query): string {
  const url = new URL(`${siteConfig.apiBaseUrl.replace(/\/$/, "")}/${path.replace(/^\//, "")}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null) url.searchParams.set(key, String(value));
    }
  }
  return url.toString();
}

function messageFor(status: number, payload: unknown): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    // FastAPI validation errors: report the first field problem in plain words.
    if (Array.isArray(detail) && detail[0] && typeof detail[0] === "object") {
      const first = detail[0] as { msg?: unknown; loc?: unknown };
      if (typeof first.msg === "string") {
        const field = Array.isArray(first.loc) ? first.loc.filter((part) => part !== "body").at(-1) : undefined;
        const message = first.msg.replace(/^Value error, /, "");
        return typeof field === "string" && !/^\d+$/.test(field)
          ? `${field.replace(/_/g, " ")}: ${message}`
          : message;
      }
    }
  }
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return "You do not have permission to do that.";
  if (status === 404) return "We couldn't find what you were looking for.";
  if (status >= 500) return "The server ran into a problem. Please try again.";
  return "The request could not be completed.";
}

/** Typed JSON fetch against the VENTRA API. Throws ApiError on failure. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, query, headers, ...init } = options;
  let response: Response;
  try {
    response = await fetch(buildUrl(path, query), {
      ...init,
      credentials: "omit",
      headers: {
        Accept: "application/json",
        ...(getAccessToken() ? { Authorization: `Bearer ${getAccessToken()}` } : {}),
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...headers,
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("We couldn't reach the server. Check your connection and try again.", 0);
  }

  const text = await response.text();
  const payload: unknown = text ? safeJson(text) : undefined;

  if (!response.ok) {
    if (response.status === 401 && getAccessToken() && !path.replace(/^\//, "").startsWith("auth/")) {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
    throw new ApiError(messageFor(response.status, payload), response.status, payload);
  }
  return payload as T;
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}
