"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "./auth-provider";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading && !user) router.replace("/login");
  }, [isLoading, user, router]);

  if (isLoading || !user) {
    return (
      <main className="grid min-h-dvh place-items-center bg-background px-6" aria-live="polite">
        <p className="text-sm text-muted-foreground">Checking your VENTRA session…</p>
      </main>
    );
  }

  return children;
}
