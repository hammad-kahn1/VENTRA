const ACCESS_TOKEN_KEY = "ventra.access-token";
const EXPIRES_AT_KEY = "ventra.access-token-expires-at";

/**
 * Keep the short-lived bearer token in this browser tab only. Closing the tab
 * ends the session; the token is refreshed while the employee stays active.
 */
export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(ACCESS_TOKEN_KEY);
}

/** Epoch milliseconds when the stored token expires, if known. */
export function getAccessTokenExpiry(): number | null {
  if (typeof window === "undefined") return null;
  const value = Number(window.sessionStorage.getItem(EXPIRES_AT_KEY));
  return Number.isFinite(value) && value > 0 ? value : null;
}

export function storeAccessToken(token: string, expiresInSeconds?: number): void {
  window.sessionStorage.setItem(ACCESS_TOKEN_KEY, token);
  if (expiresInSeconds) {
    window.sessionStorage.setItem(EXPIRES_AT_KEY, String(Date.now() + expiresInSeconds * 1000));
  } else {
    window.sessionStorage.removeItem(EXPIRES_AT_KEY);
  }
}

export function clearAccessToken(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  window.sessionStorage.removeItem(EXPIRES_AT_KEY);
}
