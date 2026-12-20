"use client";

import { Ban, Banknote, Printer, Send } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { TableSkeleton } from "@/components/shared/skeletons";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle } from "@/components/ui/card";
import { toast } from "@/components/ui/sonner";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { errorMessage, isForbidden, toNumber } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";

import { useInvoice, useInvoiceAction, useInvoicePayments, useOrder } from "../../api";
import { DocumentError, DocumentLayout, DocumentLines, DocumentSkeleton, SummaryCard } from "../document";
import { CustomerName } from "../names";
import { InvoiceStatusBadge, isOverdue } from "../status";
import { RecordPaymentDialog } from "./record-payment-dialog";

type Action = "issue" | "cancel";

const actionCopy: Record<Action, { title: string; description: string; label: string; done: string }> = {
  issue: {
    title: "Issue this invoice?",
    description: "Issued invoices are final and can take payments. Send the printed invoice to the customer.",
    label: "Issue invoice",
    done: "Invoice issued",
  },
  cancel: {
    title: "Cancel this invoice?",
    description: "Only invoices with no payments can be cancelled. This can't be undone.",
    label: "Cancel invoice",
    done: "Invoice cancelled",
  },
};

function PaymentsCard({ invoiceId }: { invoiceId: string }) {
  const payments = useInvoicePayments(invoiceId);
  let body: React.ReactNode;
  if (payments.isPending) body = <TableSkeleton rows={2} columns={3} />;
  else if (payments.isError)
    body = isForbidden(payments.error) ? (
      <p className="px-6 pb-6 text-sm text-muted-foreground">You don&apos;t have permission to see payments.</p>
    ) : (
      <ErrorState compact error={payments.error} onRetry={() => void payments.refetch()} retrying={payments.isRefetching} />
    );
  else if (payments.data.length === 0)
    body = <EmptyState compact icon={Banknote} title="No payments yet" description="Payments you record appear here." />;
  else
    body = (
      <Table aria-label="Payments">
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Date</TableHead>
            <TableHead>Reference</TableHead>
            <TableHead className="text-right">Amount</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {payments.data.map((payment) => (
            <TableRow key={payment.id}>
              <TableCell>{formatDate(payment.payment_date)}</TableCell>
              <TableCell>{payment.reference ?? "—"}</TableCell>
              <TableCell className="text-right tabular-nums">{formatCurrency(toNumber(payment.amount))}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    );
  return (
    <Card className="overflow-hidden">
      <CardHeader>
        <CardTitle>Payments</CardTitle>
      </CardHeader>
      {body}
    </Card>
  );
}

export function InvoiceDetail({ id }: { id: string }) {
  const query = useInvoice(id);
  const action = useInvoiceAction(id);
  const [pending, setPending] = useState<Action | null>(null);
  const [paymentOpen, setPaymentOpen] = useState(false);
  const invoice = query.data;
  const order = useOrder(invoice?.sales_order_id ?? "");

  if (query.isPending) return <DocumentSkeleton />;
  if (query.isError || !invoice) {
    return (
      <DocumentError
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isRefetching}
        backHref="/sales/invoices"
        backLabel="Back to invoices"
      />
    );
  }

  const outstanding = toNumber(invoice.outstanding_amount);
  const paid = toNumber(invoice.amount_paid);
  const canPay = (invoice.status === "issued" || invoice.status === "partially_paid") && outstanding > 0;
  const canCancel = (invoice.status === "draft" || invoice.status === "issued") && paid === 0;
  const overdue = isOverdue(invoice);

  async function runPending() {
    if (!pending) return;
    try {
      await action.mutateAsync(pending);
      toast.success(actionCopy[pending].done, { description: invoice?.invoice_number });
    } catch (error) {
      toast.error("That didn't work", { description: errorMessage(error) });
      throw error;
    }
  }

  const actions = (
    <>
      <Button variant="outline" asChild>
        <Link href={`/print/invoices/${invoice.id}`} target="_blank" rel="noopener">
          <Printer aria-hidden />
          Print or PDF
          <span className="sr-only">(opens in a new tab)</span>
        </Link>
      </Button>
      {canCancel ? (
        <Button variant="outline" className="text-danger hover:bg-danger-soft" onClick={() => setPending("cancel")}>
          <Ban aria-hidden />
          Cancel
        </Button>
      ) : null}
      {invoice.status === "draft" ? (
        <Button onClick={() => setPending("issue")}>
          <Send aria-hidden />
          Issue invoice
        </Button>
      ) : null}
      {canPay ? (
        <Button onClick={() => setPaymentOpen(true)}>
          <Banknote aria-hidden />
          Record payment
        </Button>
      ) : null}
    </>
  );

  return (
    <>
      <PageHeader
        title={`Invoice ${invoice.invoice_number}`}
        description={<CustomerName id={invoice.customer_id} />}
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Sales", href: "/sales" },
          { label: "Invoices", href: "/sales/invoices" },
          { label: invoice.invoice_number },
        ]}
        actions={actions}
      />

      {overdue ? (
        <Alert tone="danger" title="This invoice is overdue" className="mb-6">
          It was due on {formatDate(invoice.due_date)} and {formatCurrency(outstanding)} is still owed.
        </Alert>
      ) : invoice.status === "draft" ? (
        <Alert tone="info" title="Draft invoice" className="mb-6">
          Issue the invoice before recording payments.
        </Alert>
      ) : null}

      <DocumentLayout
        main={
          <>
            <DocumentLines lines={invoice.lines} total={invoice.total_amount} />
            <PaymentsCard invoiceId={invoice.id} />
          </>
        }
        aside={
          <SummaryCard>
            <DetailList
              items={[
                { label: "Status", value: <InvoiceStatusBadge invoice={invoice} /> },
                { label: "Customer", value: <CustomerName id={invoice.customer_id} link /> },
                {
                  label: "Sales order",
                  value: (
                    <Link
                      className="text-primary underline-offset-4 hover:underline"
                      href={`/sales/orders/${invoice.sales_order_id}`}
                    >
                      {order.data?.order_number ?? "View order"}
                    </Link>
                  ),
                },
                { label: "Invoice date", value: formatDate(invoice.invoice_date) },
                { label: "Due date", value: formatDate(invoice.due_date) },
                { label: "Total", value: formatCurrency(toNumber(invoice.total_amount)) },
                { label: "Paid", value: formatCurrency(paid) },
                {
                  label: "Still owed",
                  value: <span className="font-semibold">{formatCurrency(outstanding)}</span>,
                },
              ]}
            />
          </SummaryCard>
        }
      />

      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => (open ? undefined : setPending(null))}
        title={pending ? actionCopy[pending].title : ""}
        description={pending ? actionCopy[pending].description : ""}
        confirmLabel={pending ? actionCopy[pending].label : undefined}
        destructive={pending === "cancel"}
        onConfirm={runPending}
      />
      <RecordPaymentDialog
        invoiceId={invoice.id}
        invoiceNumber={invoice.invoice_number}
        outstanding={outstanding}
        open={paymentOpen}
        onOpenChange={setPaymentOpen}
      />
    </>
  );
}
