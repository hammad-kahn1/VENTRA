import { ArrowLeft, CheckCircle2, Construction } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export interface ModuleInfo {
  title: string;
  description: string;
  /** What the finished module will do, shown while it is being built. */
  capabilities: string[];
  /** Milestone in which the module ships. */
  milestone: string;
}

interface ModulePlaceholderProps {
  info: ModuleInfo;
  /** Parent breadcrumb, e.g. Finance for Accounting. */
  parent?: { label: string; href?: string };
  actions?: React.ReactNode;
}

/** Holding page for a module that is planned but not built yet. */
export function ModulePlaceholder({ info, parent, actions }: ModulePlaceholderProps) {
  return (
    <>
      <PageHeader
        title={info.title}
        description={info.description}
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          ...(parent ? [parent] : []),
          { label: info.title },
        ]}
        actions={actions}
      />
      <Card>
        <CardHeader className="border-b border-border pb-5">
          <div className="flex items-start gap-4">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-secondary text-primary">
              <Construction className="size-5" aria-hidden />
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>{info.title} is on the way</CardTitle>
                <Badge tone="brand">{info.milestone}</Badge>
              </div>
              <CardDescription>
                The navigation, layout and shared components for this module are ready. Its screens
                arrive in an upcoming milestone.
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <h2 className="text-sm font-semibold text-foreground">What you&apos;ll be able to do</h2>
          <ul className="mt-3 grid gap-3 sm:grid-cols-2">
            {info.capabilities.map((capability) => (
              <li key={capability} className="flex items-start gap-2.5 text-sm text-muted-foreground">
                <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
                {capability}
              </li>
            ))}
          </ul>
          <Button variant="outline" className="mt-6" asChild>
            <Link href="/dashboard">
              <ArrowLeft aria-hidden />
              Back to dashboard
            </Link>
          </Button>
        </CardContent>
      </Card>
    </>
  );
}
