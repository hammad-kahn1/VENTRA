"use client";

import { CheckCircle2, KeyRound } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError, apiFetch } from "@/lib/api/client";

/** Reads the token from the URL fragment, which browsers never send to servers. */
function readToken(): string {
  if (typeof window === "undefined") return "";
  return new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token") ?? "";
}

export function ResetPasswordForm() {
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const value = readToken();
    // Remove the token from the address bar so it is not left in view or in history.
    if (value) window.history.replaceState(null, "", window.location.pathname);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the fragment is only readable after mount
    setToken(value);
  }, []);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (password.length < 12) {
      setError("Use at least 12 characters.");
      return;
    }
    if (password !== confirmation) {
      setError("The passwords don’t match.");
      return;
    }
    setSubmitting(true);
    try {
      await apiFetch("auth/reset-password", { method: "POST", body: { token, new_password: password } });
      setDone(true);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Your password could not be reset. Try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (token === null) {
    return <p className="text-sm text-muted-foreground" role="status">Checking your reset link…</p>;
  }

  if (done) {
    return (
      <div role="status">
        <span className="flex size-11 items-center justify-center rounded-lg bg-success-soft text-success">
          <CheckCircle2 className="size-5" aria-hidden />
        </span>
        <h1 className="mt-5 text-title font-semibold tracking-tight">Password updated</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Your new password is active and any earlier sessions were signed out.
        </p>
        <Button className="mt-6 w-full" asChild>
          <Link href="/login">Sign in</Link>
        </Button>
      </div>
    );
  }

  if (!token) {
    return (
      <div>
        <h1 className="text-title font-semibold tracking-tight">Reset link missing</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Open the complete reset link your administrator shared with you, or ask them for a new one.
        </p>
        <Button className="mt-6 w-full" variant="outline" asChild>
          <Link href="/forgot-password">How password resets work</Link>
        </Button>
      </div>
    );
  }

  return (
    <div>
      <span className="flex size-11 items-center justify-center rounded-lg bg-secondary text-primary">
        <KeyRound className="size-5" aria-hidden />
      </span>
      <h1 className="mt-5 text-title font-semibold tracking-tight">Choose a new password</h1>
      <p className="mt-2 text-sm text-muted-foreground">Use at least 12 characters. This link works only once.</p>
      <form className="mt-7 space-y-5" onSubmit={submit} noValidate>
        <div className="space-y-1.5">
          <label htmlFor="new-password" className="text-sm font-medium">New password</label>
          <Input id="new-password" type="password" autoComplete="new-password" minLength={12} maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} required />
        </div>
        <div className="space-y-1.5">
          <label htmlFor="confirm-password" className="text-sm font-medium">Confirm new password</label>
          <Input id="confirm-password" type="password" autoComplete="new-password" minLength={12} maxLength={128} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} required />
        </div>
        {error ? <p role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">{error}</p> : null}
        <Button type="submit" className="w-full" loading={submitting}>Set new password</Button>
      </form>
    </div>
  );
}
