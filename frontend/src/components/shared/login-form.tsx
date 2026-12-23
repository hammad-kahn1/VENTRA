"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api/client";

import { useAuth } from "./auth-provider";

export function LoginForm() {
  const router = useRouter();
  const { signIn, user, isLoading, endedReason } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isLoading && user) router.replace("/dashboard");
  }, [isLoading, router, user]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await signIn(email, password);
      router.replace("/dashboard");
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Sign in could not be completed. Try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-accent">Welcome back</p>
      <h1 className="mt-2 text-title font-semibold tracking-tight">Sign in to VENTRA</h1>
      <p className="mt-2 text-sm text-muted-foreground">Use the account your company administrator created for you.</p>
      {endedReason === "expired" ? (
        <p role="status" className="mt-5 rounded-md border border-warning/30 bg-warning-soft px-3 py-2 text-sm text-warning">
          Your session ended. Sign in again to continue.
        </p>
      ) : null}
      <form className="mt-7 space-y-5" onSubmit={submit}>
        <div className="space-y-1.5">
          <label htmlFor="email" className="text-sm font-medium">Work email</label>
          <Input
            id="email"
            type="email"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            maxLength={320}
          />
        </div>
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-3">
            <label htmlFor="password" className="text-sm font-medium">Password</label>
            <Link href="/forgot-password" className="text-xs font-medium text-primary hover:underline">Forgot password?</Link>
          </div>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            maxLength={128}
          />
        </div>
        {error ? <p role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p> : null}
        <Button type="submit" className="w-full" loading={submitting}>Sign in</Button>
      </form>
      <p className="mt-6 text-center text-sm text-muted-foreground">
        Setting up VENTRA for your company?{" "}
        <Link href="/register" className="font-medium text-primary hover:underline">Register your company</Link>
      </p>
    </div>
  );
}
