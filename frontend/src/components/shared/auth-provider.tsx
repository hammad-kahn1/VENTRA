"use client";

import * as React from "react";

import { ApiError, apiFetch } from "@/lib/api/client";
import { clearAccessToken, getAccessToken, storeAccessToken } from "@/lib/auth/session";

export interface AuthUser {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
}

interface TokenResponse {
  access_token: string;
  expires_in: number;
}

interface AuthContextValue {
  user: AuthUser | null;
  isLoading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  establishSession: (token: string, user: AuthUser) => void;
  signOut: () => Promise<void>;
}

const AuthContext = React.createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = React.useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = React.useState(() => Boolean(getAccessToken()));

  React.useEffect(() => {
    let active = true;
    const token = getAccessToken();
    if (!token) return;

    void apiFetch<AuthUser>("auth/me", { cache: "no-store" })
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

  const establishSession = React.useCallback((token: string, authenticatedUser: AuthUser) => {
    storeAccessToken(token);
    setUser(authenticatedUser);
  }, []);

  const signIn = React.useCallback(async (email: string, password: string) => {
    const result = await apiFetch<TokenResponse>("auth/login", {
      method: "POST",
      body: { email, password },
    });
    storeAccessToken(result.access_token);
    try {
      const authenticatedUser = await apiFetch<AuthUser>("auth/me", { cache: "no-store" });
      setUser(authenticatedUser);
    } catch (error) {
      clearAccessToken();
      throw error;
    }
  }, []);

  const signOut = React.useCallback(async () => {
    try {
      await apiFetch("auth/logout", { method: "POST" });
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error;
    } finally {
      clearAccessToken();
      setUser(null);
    }
  }, []);

  const value = React.useMemo(
    () => ({ user, isLoading, signIn, establishSession, signOut }),
    [user, isLoading, signIn, establishSession, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = React.useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
