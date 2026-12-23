"use client";

import { Ban, CheckCircle2, PackageCheck, ReceiptText } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList } from "@/components/shared/detail-panel";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { errorMessage, toNumber } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";

import { useInvoiceForOrder, useOrder, useOrderAction, useQuotation } from "../../api";
import { DocumentError, DocumentLayout, DocumentLines, DocumentSkeleton, SummaryCard } from "../document";
import { CreateInvoiceDialog } from "../invoices/create-invoice-dialog";
import { CustomerName } from "../names";
import { OrderStatusBadge, orderStatusLabels } from "../status";

type Action = "confirm" | "fulfil" | "cancel";

const actionCopy: Record<Action, { title: string; description: string; label: string; done: string }> = {
  confirm: {
    title: "Confirm this order?",
    description: "Confirmed orders are ready to fulfil.",
    label: "Confirm order",
    done: "Order confirmed",
  },
  fulfil: {
    title: "Fulfil this order?",
    description:
      "Marks every line as delivered and takes the quantities out of stock for products that track inventory. Partial deliveries aren't supported yet.",
    label: "Fulfil order",
    done: "Order fulfilled",
  },
  cancel: {
    title: "Cancel this order?",
    description:
      "The order can't be reopened. If it was already fulfilled, the stock it took out is put back.",
    label: "Cancel order",
    done: "Order cancelled",
  },
};

export function OrderDetail({ id }: { id: string }) {
  const query = useOrder(id);
  const action = useOrderAction(id);
  const [pending, setPending] = useState<Action | null>(null);
  const [invoiceOpen, setInvoiceOpen] = useState(false);
  const order = query.data;
  const quotation = useQuotation(order?.quotation_id ?? "");
  const invoice = useInvoiceForOrder(id, order?.customer_id, order?.status === "completed");

  if (query.isPending) return <DocumentSkeleton />;
  if (query.isError || !order) {
    return (
      <DocumentError
        error={query.error}
        onRetry={() => void query.refetch()}
        retrying={query.isRefetching}
        backHref="/sales/orders"
        backLabel="Back to sales orders"
      />
    );
  }

  const existingInvoice = invoice.data;

  async function runPending() {
    if (!pending) return;
    try {
      await action.mutateAsync(pending);
      toast.success(actionCopy[pending].done, { description: order?.order_number });
    } catch (error) {
      toast.error("That didn't work", { description: errorMessage(error) });
      throw error;
    }
  }

  const actions = (
    <>
      {order.status === "pending" || order.status === "confirmed" || order.status === "completed" ? (
        <Button
          variant="outline"
          className="text-danger hover:bg-danger-soft"
          disabled={order.status === "completed" && Boolean(existingInvoice)}
          onClick={() => setPending("cancel")}
        >
          <Ban aria-hidden />
          Cancel order
        </Button>
      ) : null}
      {order.status === "pending" ? (
        <Button onClick={() => setPending("confirm")}>
          <CheckCircle2 aria-hidden />
          Confirm
        </Button>
      ) : null}
      {order.status === "confirmed" ? (
        <Button onClick={() => setPending("fulfil")}>
          <PackageCheck aria-hidden />
          Fulfil order
        </Button>
      ) : null}
      {order.status === "completed" ? (
        existingInvoice ? (
          <Button asChild>
            <Link href={`/sales/invoices/${existingInvoice.id}`}>
              <ReceiptText aria-hidden />
              View invoice {existingInvoice.invoice_number}
            </Link>
          </Button>
        ) : (
          <Button disabled={invoice.isPending} onClick={() => setInvoiceOpen(true)}>
            <ReceiptText aria-hidden />
            Create invoice
          </Button>
        )
      ) : null}
    </>
  );

  return (
    <>
      <PageHeader
        title={`Sales order ${order.order_number}`}
        description={<CustomerName id={order.customer_id} />}
        breadcrumbs={[
          { label: "Home", href: "/dashboard" },
          { label: "Sales", href: "/sales" },
          { label: "Sales orders", href: "/sales/orders" },
          { label: order.order_number },
        ]}
        actions={actions}
      />

      {order.status === "completed" && existingInvoice ? (
        <Alert tone="info" title="This order has an invoice" className="mb-6">
          To cancel the order, cancel invoice {existingInvoice.invoice_number} first.
        </Alert>
      ) : null}

      <DocumentLayout
        main={<DocumentLines lines={order.lines} total={order.total_amount} />}
        aside={
          <SummaryCard>
            <DetailList
              items={[
                { label: "Status", value: <OrderStatusBadge status={order.status} /> },
                { label: "Customer", value: <CustomerName id={order.customer_id} link /> },
                {
                  label: "From quotation",
                  value: (
                    <Link
                      className="text-primary underline-offset-4 hover:underline"
                      href={`/sales/quotations/${order.quotation_id}`}
                    >
                      {quotation.data?.quote_number ?? "View quotation"}
                    </Link>
                  ),
                },
                { label: "Ordered", value: formatDate(order.created_at) },
                { label: "Last change", value: formatDate(order.updated_at) },
                { label: "Total", value: formatCurrency(toNumber(order.total_amount)) },
              ]}
            />
            <p className="mt-4 text-xs text-muted-foreground">
              Flow: {orderStatusLabels.pending} → {orderStatusLabels.confirmed} → {orderStatusLabels.completed} → invoice.
            </p>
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
      <CreateInvoiceDialog
        orderId={order.id}
        orderNumber={order.order_number}
        open={invoiceOpen}
        onOpenChange={setInvoiceOpen}
      />
    </>
  );
}
