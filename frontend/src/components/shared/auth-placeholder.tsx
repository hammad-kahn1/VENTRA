import { ArrowRight, KeyRound } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";

/** Holding screen for authentication routes until Milestone 2 builds them. */
export function AuthPlaceholder({ title, description }: { title: string; description: string }) {
  return (
    <div>
      <span className="flex size-11 items-center justify-center rounded-lg bg-secondary text-primary">
        <KeyRound className="size-5" aria-hidden />
      </span>
      <h1 className="mt-5 text-title font-semibold tracking-tight">{title}</h1>
      <p className="mt-2 text-sm text-muted-foreground">{description}</p>
      <p className="mt-4 rounded-md border border-border bg-card p-3 text-xs text-muted-foreground">
        This screen is built in Milestone 2. Until then you can explore VENTRA with demo data.
      </p>
      <Button className="mt-6 w-full" asChild>
        <Link href="/dashboard">
          Continue to the dashboard
          <ArrowRight aria-hidden />
        </Link>
      </Button>
    </div>
  );
}
