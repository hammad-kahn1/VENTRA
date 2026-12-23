"use client";

import { useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { ApiError, apiFetch, SESSION_EXPIRED_EVENT } from "@/lib/api/client";
import {
  clearAccessToken,
  getAccessToken,
  getAccessTokenExpiry,
  storeAccessToken,
} from "@/lib/auth/session";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string | null;
  job_title: string | null;
  phone: string | null;
  is_active: boolean;
  role_names: string[];
  /** Permission codes the API will honour for this account. */
  permissions: string[];
  created_at: string;
}

interface TokenResponse {
  access_token: string;
  expires_in: number;
}

export type SignOutReason = "user" | "expired";

interface AuthContextValue {
  user: AuthUser | null;
  isLoading: boolean;
  /** Why the last session ended, so the sign-in page can explain it. */
  endedReason: SignOutReason | null;
  signIn: (email: string, password: string) => Promise<void>;
  /** Adopt a token issued elsewhere (first-time setup) and load the account. */
  establishSession: (token: string, expiresIn: number) => Promise<void>;
  /** Reload the account after a profile or role change. */
  refreshUser: () => Promise<void>;
  signOut: () => Promise<void>;
  /** True when the account holds any of the given permission codes. */
  can: (...codes: string[]) => boolean;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

/** Refresh this long before the token expires. */
const REFRESH_MARGIN_MS = 90_000;
/** Without keyboard or pointer activity for this long, the session is allowed to lapse. */
const IDLE_LIMIT_MS = 30 * 60_000;

async function loadCurrentUser(): Promise<AuthUser> {
  return apiFetch<AuthUser>("auth/me", { cache: "no-store" });
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = React.useState(() => Boolean(getAccessToken()));
  const [endedReason, setEndedReason] = React.useState<SignOutReason | null>(null);
  const lastActivity = React.useRef(0);

  const endSession = React.useCallback(
    (reason: SignOutReason) => {
      clearAccessToken();
      setUser(null);
      setEndedReason(reason);
      // Nothing cached for one account may be shown to the next one.
      queryClient.clear();
    },
    [queryClient],
  );

  React.useEffect(() => {
    let active = true;
    if (!getAccessToken()) return;
    void loadCurrentUser()
      .then((currentUser) => {
        if (active) setUser(currentUser);
      })
      .catch(() => {
        clearAccessToken();
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  // Any API call rejected with 401 means the session is over (expired, revoked, or deactivated).
  React.useEffect(() => {
    const onExpired = () => endSession("expired");
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, [endSession]);

  // Track activity so an unattended tab is not kept signed in forever.
  React.useEffect(() => {
    lastActivity.current = Date.now();
    const mark = () => {
      lastActivity.current = Date.now();
    };
    const events = ["pointerdown", "keydown", "wheel", "touchstart"] as const;
    events.forEach((name) => window.addEventListener(name, mark, { passive: true }));
    return () => events.forEach((name) => window.removeEventListener(name, mark));
  }, []);

  // Refresh the short-lived token shortly before it expires while the employee is active.
  React.useEffect(() => {
    if (!user) return;
    const expiresAt = getAccessTokenExpiry();
    if (!expiresAt) return;
    const delay = Math.max(expiresAt - Date.now() - REFRESH_MARGIN_MS, 5_000);
    const timer = window.setTimeout(() => {
      if (Date.now() - lastActivity.current > IDLE_LIMIT_MS) {
        // Idle: let the token lapse and end the session when it does.
        const remaining = Math.max(expiresAt - Date.now(), 0);
        window.setTimeout(() => endSession("expired"), remaining);
        return;
      }
      void apiFetch<TokenResponse>("auth/refresh", { method: "POST" })
        .then((result) => {
          storeAccessToken(result.access_token, result.expires_in);
          // A new object re-arms this effect for the next refresh.
          setUser((current) => (current ? { ...current } : current));
        })
        .catch(() => endSession("expired"));
    }, delay);
    return () => window.clearTimeout(timer);
  }, [user, endSession]);

  const establishSession = React.useCallback(async (token: string, expiresIn: number) => {
    storeAccessToken(token, expiresIn);
    try {
      setUser(await loadCurrentUser());
      setEndedReason(null);
    } catch (error) {
      clearAccessToken();
      throw error;
    }
  }, []);

  const signIn = React.useCallback(
    async (email: string, password: string) => {
      const result = await apiFetch<TokenResponse>("auth/login", {
        method: "POST",
        body: { email, password },
      });
      queryClient.clear();
      await establishSession(result.access_token, result.expires_in);
    },
    [establishSession, queryClient],
  );

  const refreshUser = React.useCallback(async () => {
    setUser(await loadCurrentUser());
  }, []);

  const signOut = React.useCallback(async () => {
    try {
      await apiFetch("auth/logout", { method: "POST" });
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error;
    } finally {
      endSession("user");
    }
  }, [endSession]);

  const can = React.useCallback(
    (...codes: string[]) => Boolean(user && codes.some((code) => user.permissions.includes(code))),
    [user],
  );

  const value = React.useMemo(
    () => ({ user, isLoading, endedReason, signIn, establishSession, refreshUser, signOut, can }),
    [user, isLoading, endedReason, signIn, establishSession, refreshUser, signOut, can],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = React.useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}

/** A display name for an account: its full name, else the part of the email before "@". */
export function displayName(account: { full_name?: string | null; email: string }): string {
  return account.full_name?.trim() || account.email.split("@")[0] || account.email;
}
