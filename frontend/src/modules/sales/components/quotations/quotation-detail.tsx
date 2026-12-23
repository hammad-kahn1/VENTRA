"use client";

import { ArrowRightLeft, Check, Pencil, Printer, Send, TimerOff, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList } from "@/components/shared/detail-panel";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { errorMessage, toNumber } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";

import { useChangeQuotationStatus, useConvertQuotation, useOrderForQuotation, useQuotation } from "../../api";
import { toIsoDate, today } from "../../schemas";
import type { QuotationStatus } from "../../types";
import { DocumentError, DocumentLayout, DocumentLines, DocumentSkeleton, SummaryCard } from "../document";
import { CustomerName } from "../names";
import { QuotationStatusBadge, quotationStatusLabels } from "../status";

type PendingAction = { kind: "status"; status: QuotationStatus } | { kind: "convert" };

const statusCopy: Partial<Record<QuotationStatus, { title: string; description: string; label: string }>> = {
  sent: {
    title: "Mark as sent?",
    description: "Sent quotations can no longer be edited. Do this once the customer has it.",
    label: "Mark as sent",
  },
  accepted: {
    title: "Mark as accepted?",
    description: "The customer agreed to this offer. You can then convert it into a sales order.",
    label: "Mark as accepted",
  },
  rejected: {
    title: "Mark as rejected?",
    description: "The customer turned this offer down. This can't be undone.",
    label: "Mark as rejected",
  },
  expired: {
    title: "Mark as expired?",
    description: "The offer is no longer valid. This can't be undone.",
    label: "Mark as expired",
  },
};

export function QuotationDetail({ id }: { id: string }) {
  const router = useRouter();
  const query = useQuotation(id);
  const changeStatus = useChangeQuotationStatus(id);
  const convert = useConvertQuotation(id);
  const [pending, setPending] = useState<PendingAction | null>(null);
  const quotation = query.data;
  const existingOrder = useOrderForQuotation(id, quotation?.customer_id, quotation?.status === "accepted");

  if (query.isPending) return <DocumentSkeleton />;
  if (query.isError || !quotation) {
    return (
      <DocumentError
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isRefetching}
        backHref="/sales/quotations"
        backLabel="Back to quotations"
      />
    );
  }

  const pastValidity = quotation.valid_until !== null && quotation.valid_until < toIsoDate(today());
  const order = existingOrder.data;

  async function runPending() {
    if (!pending) return;
    try {
      if (pending.kind === "convert") {
        const created = await convert.mutateAsync();
        toast.success("Sales order created", { description: created.order_number });
        router.push(`/sales/orders/${created.id}`);
      } else {
        await changeStatus.mutateAsync(pending.status);
        toast.success(`Quotation ${quotationStatusLabels[pending.status].toLowerCase()}`, {
          description: quotation?.quote_number,
        });
      }
    } catch (error) {
      toast.error("That didn't work", { description: errorMessage(error) });
      throw error;
    }
  }

  const actions = (
    <>
      <Button variant="outline" asChild>
        <Link href={`/print/quotations/${quotation.id}`} target="_blank" rel="noopener">
          <Printer aria-hidden />
          Print or PDF
          <span className="sr-only">(opens in a new tab)</span>
        </Link>
      </Button>
      {quotation.status === "draft" ? (
        <>
          <Button variant="outline" asChild>
            <Link href={`/sales/quotations/${quotation.id}/edit`}>
              <Pencil aria-hidden />
              Edit
            </Link>
          </Button>
          <Button onClick={() => setPending({ kind: "status", status: "sent" })}>
            <Send aria-hidden />
            Mark as sent
          </Button>
        </>
      ) : null}
      {quotation.status === "sent" ? (
        <>
          <Button variant="outline" onClick={() => setPending({ kind: "status", status: "expired" })}>
            <TimerOff aria-hidden />
            Expired
          </Button>
          <Button variant="outline" onClick={() => setPending({ kind: "status", status: "rejected" })}>
            <X aria-hidden />
            Rejected
          </Button>
          <Button disabled={pastValidity} onClick={() => setPending({ kind: "status", status: "accepted" })}>
            <Check aria-hidden />
            Accepted
          </Button>
        </>
      ) : null}
      {quotation.status === "accepted" ? (
        order ? (
          <Button asChild>
            <Link href={`/sales/orders/${order.id}`}>View order {order.order_number}</Link>
          </Button>
        ) : (
          <Button
            disabled={pastValidity || existingOrder.isPending}
            onClick={() => setPending({ kind: "convert" })}
          >
            <ArrowRightLeft aria-hidden />
            Convert to sales order
          </Button>
        )
      ) : null}
    </>
  );

  const copy =
    pending?.kind === "convert"
      ? {
          title: "Convert to a sales order?",
          description: "A draft sales order is created with these lines. A quotation can be converted only once.",
          label: "Create sales order",
        }
      : pending
        ? statusCopy[pending.status]
        : undefined;

  return (
    <>
      <PageHeader
        title={`Quotation ${quotation.quote_number}`}
        description={<CustomerName id={quotation.customer_id} />}
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Sales", href: "/sales" },
          { label: "Quotations", href: "/sales/quotations" },
          { label: quotation.quote_number },
        ]}
        actions={actions}
      />

      {pastValidity && (quotation.status === "sent" || quotation.status === "accepted") ? (
        <Alert tone="warning" title="This quotation's validity date has passed" className="mb-6">
          It can no longer be accepted or converted. Mark it as expired, or create a new quotation.
        </Alert>
      ) : null}

      <DocumentLayout
        main={
          <>
            <DocumentLines lines={quotation.lines} total={quotation.total_amount} />
            {quotation.notes ? (
              <SummaryCard title="Notes">
                <p className="whitespace-pre-line text-sm text-foreground">{quotation.notes}</p>
              </SummaryCard>
            ) : null}
          </>
        }
        aside={
          <SummaryCard>
            <DetailList
              items={[
                { label: "Status", value: <QuotationStatusBadge status={quotation.status} /> },
                { label: "Customer", value: <CustomerName id={quotation.customer_id} link /> },
                { label: "Valid until", value: quotation.valid_until ? formatDate(quotation.valid_until) : "No expiry" },
                { label: "Created", value: formatDate(quotation.created_at) },
                { label: "Lines", value: quotation.lines.length },
                { label: "Total", value: formatCurrency(toNumber(quotation.total_amount)) },
                ...(order
                  ? [{ label: "Sales order", value: <Link className="text-primary underline-offset-4 hover:underline" href={`/sales/orders/${order.id}`}>{order.order_number}</Link> }]
                  : []),
              ]}
            />
          </SummaryCard>
        }
      />

      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => (open ? undefined : setPending(null))}
        title={copy?.title ?? ""}
        description={copy?.description ?? ""}
        confirmLabel={copy?.label}
        destructive={pending?.kind === "status" && (pending.status === "rejected" || pending.status === "expired")}
        onConfirm={runPending}
      />
    </>
  );
}
