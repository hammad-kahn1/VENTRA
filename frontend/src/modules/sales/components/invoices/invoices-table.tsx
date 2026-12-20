"use client";

import { ReceiptText } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toNumber } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";

import { useInvoiceList } from "../../api";
import { useListState } from "../../hooks/use-list-state";
import type { Invoice } from "../../types";
import { CustomerName } from "../names";
import { InvoiceStatusBadge, invoiceStatusLabels, toFilterOptions } from "../status";

const helper = dataTableColumnHelper<Invoice>();

/** Customer invoices, optionally limited to one customer. Overdue is worked out from the due date. */
export function InvoicesTable({ customerId }: { customerId?: string }) {
  const router = useRouter();
  const list = useListState();
  const query = useInvoiceList({ ...list.params, customerId });

  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("invoice_number", {
          header: "Invoice",
          enableHiding: false,
          cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
        }),
        ...(customerId
          ? []
          : [helper.accessor("customer_id", { header: "Customer", cell: (info) => <CustomerName id={info.getValue()} /> })]),
        helper.accessor("status", { header: "Status", cell: (info) => <InvoiceStatusBadge invoice={info.row.original} /> }),
        helper.accessor("invoice_date", { header: "Invoice date", cell: (info) => formatDate(info.getValue()) }),
        helper.accessor("due_date", { header: "Due", cell: (info) => formatDate(info.getValue()) }),
        helper.accessor("total_amount", {
          header: "Total",
          meta: { align: "right" },
          cell: (info) => formatCurrency(toNumber(info.getValue())),
        }),
        helper.accessor("outstanding_amount", {
          header: "Owed",
          meta: { align: "right" },
          cell: (info) => formatCurrency(toNumber(info.getValue())),
        }),
      ]),
    [customerId],
  );

  return (
    <DataTable
      label="Invoices"
      columns={columns}
      data={query.data?.rows}
      isLoading={query.isPending}
      error={query.error}
      onRetry={() => void query.refetch()}
      isRetrying={query.isRefetching}
      filters={[{ columnId: "status", label: "Statuses", options: toFilterOptions(invoiceStatusLabels) }]}
      server={list.server(query.data, query.isPlaceholderData && query.isFetching)}
      getRowId={(invoice) => invoice.id}
      onRowClick={(invoice) => router.push(`/sales/invoices/${invoice.id}`)}
      getRowLabel={(invoice) => `invoice ${invoice.invoice_number}`}
      emptyState={
        <EmptyState
          icon={ReceiptText}
          title="No invoices yet"
          description="Invoices are created from fulfilled sales orders."
          action={
            <Button asChild variant="outline">
              <Link href="/sales/orders">Go to sales orders</Link>
            </Button>
          }
        />
      }
    />
  );
}
