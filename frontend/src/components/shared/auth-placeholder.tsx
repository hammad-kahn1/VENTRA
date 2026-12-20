import { KeyRound } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";

/** Safe notice for password recovery flows until recovery APIs are available. */
export function AuthPlaceholder({ title, description }: { title: string; description: string }) {
  return (
    <div>
      <span className="flex size-11 items-center justify-center rounded-lg bg-secondary text-primary">
        <KeyRound className="size-5" aria-hidden />
      </span>
      <h1 className="mt-5 text-title font-semibold tracking-tight">{title}</h1>
      <p className="mt-2 text-sm text-muted-foreground">{description}</p>
      <p className="mt-4 rounded-md border border-border bg-card p-3 text-xs leading-5 text-muted-foreground">
        Password recovery is not available yet. Contact your company administrator for help with your account.
      </p>
      <Button className="mt-6 w-full" asChild>
        <Link href="/login">Return to sign in</Link>
      </Button>
    </div>
  );
}
