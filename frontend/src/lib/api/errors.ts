import { ApiError } from "./client";

/** A message that is safe to show for any thrown value. */
export function errorMessage(error: unknown, fallback = "Please try again."): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiError && error.status === 403;
}

/** A fresh key for endpoints that require an `Idempotency-Key` header. */
export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
