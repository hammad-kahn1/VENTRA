import { StatusBadge } from "@/components/shared/status-badge";
import { toNumber } from "@/lib/api";

import { toIsoDate, today } from "../schemas";
import type { Invoice, InvoiceStatus, QuotationStatus, SalesOrderStatus } from "../types";

export const quotationStatusLabels: Record<QuotationStatus, string> = {
  draft: "Draft",
  sent: "Sent",
  accepted: "Accepted",
  rejected: "Rejected",
  expired: "Expired",
};

/** The API's order statuses, in the words used on screen. */
export const orderStatusLabels: Record<SalesOrderStatus, string> = {
  pending: "Draft",
  confirmed: "Confirmed",
  completed: "Fulfilled",
  cancelled: "Cancelled",
};

export const invoiceStatusLabels: Record<InvoiceStatus, string> = {
  draft: "Draft",
  issued: "Unpaid",
  partially_paid: "Partly paid",
  paid: "Paid",
  cancelled: "Cancelled",
};

export const toFilterOptions = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }));

/** Issued or partly paid, past its due date, with money still owed. */
export function isOverdue(invoice: Pick<Invoice, "status" | "due_date" | "outstanding_amount">): boolean {
  return (
    (invoice.status === "issued" || invoice.status === "partially_paid") &&
    toNumber(invoice.outstanding_amount) > 0 &&
    invoice.due_date < toIsoDate(today())
  );
}

export function QuotationStatusBadge({ status }: { status: QuotationStatus }) {
  return <StatusBadge status={quotationStatusLabels[status]} />;
}

export function OrderStatusBadge({ status }: { status: SalesOrderStatus }) {
  return <StatusBadge status={orderStatusLabels[status]} />;
}

export function InvoiceStatusBadge({ invoice }: { invoice: Pick<Invoice, "status" | "due_date" | "outstanding_amount"> }) {
  return <StatusBadge status={isOverdue(invoice) ? "Overdue" : invoiceStatusLabels[invoice.status]} />;
}
