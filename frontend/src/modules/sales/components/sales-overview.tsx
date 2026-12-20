"use client";

import { ArrowRight, ClipboardList, Contact, FileText, Plus, ReceiptText, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState } from "@/components/shared/error-state";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { formatCurrency, formatNumber } from "@/lib/utils";

import { useSalesOverview, type Count } from "../api/overview";
import { isOverdue } from "./status";

const show = (count: Count) => `${formatNumber(count.value)}${count.atLeast ? "+" : ""}`;

const sections: { href: string; title: string; description: string; icon: LucideIcon }[] = [
  { href: "/sales/customers", title: "Customers", description: "Who you sell to and what they owe.", icon: Contact },
  { href: "/sales/quotations", title: "Quotations", description: "Price offers, from draft to accepted.", icon: FileText },
  { href: "/sales/orders", title: "Sales orders", description: "Confirm, fulfil and track orders.", icon: ClipboardList },
  { href: "/sales/invoices", title: "Invoices", description: "Issue invoices and record payments.", icon: ReceiptText },
];

export function SalesOverview() {
  const overview = useSalesOverview();
  const overdue = overview.data?.open.filter(isOverdue).length ?? 0;

  return (
    <>
      <PageHeader
        title="Sales"
        description="Quotation → sales order → fulfilment → invoice → payment."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales" }]}
        actions={
          <Button asChild>
            <Link href="/sales/quotations/new">
              <Plus aria-hidden />
              New quotation
            </Link>
          </Button>
        }
      />

      <section aria-label="Waiting for action" className="mb-8">
        {overview.isPending ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, i) => (
              <StatCardSkeleton key={i} />
            ))}
          </div>
        ) : overview.isError ? (
          <Card>
            <ErrorState
              compact
              error={overview.error}
              onRetry={() => void overview.refetch()}
              retrying={overview.isRefetching}
            />
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Quotations awaiting a reply" value={show(overview.data.awaitingReply)} icon={FileText} />
            <StatCard label="Orders to confirm" value={show(overview.data.toConfirm)} icon={ClipboardList} />
            <StatCard label="Orders to fulfil" value={show(overview.data.toFulfil)} icon={ClipboardList} />
            <StatCard
              label={overdue > 0 ? `Owed by customers · ${overdue} overdue` : "Owed by customers"}
              value={formatCurrency(overview.data.owed)}
              icon={ReceiptText}
            />
          </div>
        )}
      </section>

      <nav aria-label="Sales sections" className="grid gap-4 sm:grid-cols-2">
        {sections.map((section) => (
          <Link
            key={section.href}
            href={section.href}
            className="group rounded-xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            <Card className="flex h-full items-start gap-4 p-5 transition-colors group-hover:border-subtle group-hover:bg-muted/50">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-secondary text-primary">
                <section.icon className="size-5" aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-semibold text-foreground">{section.title}</span>
                <span className="mt-0.5 block text-sm text-muted-foreground">{section.description}</span>
              </span>
              <ArrowRight
                className="mt-1 size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                aria-hidden
              />
            </Card>
          </Link>
        ))}
      </nav>
    </>
  );
}
