import { KeyRound } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { Button } from "@/components/ui/button";

export const metadata: Metadata = { title: "Forgot password" };

export default function ForgotPasswordPage() {
  return (
    <div>
      <span className="flex size-11 items-center justify-center rounded-lg bg-secondary text-primary">
        <KeyRound className="size-5" aria-hidden />
      </span>
      <h1 className="mt-5 text-title font-semibold tracking-tight">Forgot your password?</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        VENTRA accounts are managed by your company administrator, who can create a secure,
        single-use reset link for you.
      </p>
      <ol className="mt-5 space-y-3 rounded-lg border border-border bg-card p-4 text-sm">
        <li className="flex gap-3">
          <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-semibold text-primary">1</span>
          <span>Ask an administrator to open <strong>Settings → Users &amp; roles</strong> and choose <strong>Create reset link</strong> for your account.</span>
        </li>
        <li className="flex gap-3">
          <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-semibold text-primary">2</span>
          <span>Open the link they share with you. It works once and expires after 24 hours.</span>
        </li>
        <li className="flex gap-3">
          <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-semibold text-primary">3</span>
          <span>Choose a new password of at least 12 characters, then sign in.</span>
        </li>
      </ol>
      <p className="mt-4 text-xs leading-5 text-muted-foreground">
        This installation does not send email, so reset links are always shared by your administrator directly.
      </p>
      <Button className="mt-6 w-full" asChild>
        <Link href="/login">Return to sign in</Link>
      </Button>
    </div>
  );
}
