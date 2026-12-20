"use client";

import { FileText, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toNumber } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";

import { useQuotationList } from "../../api";
import { useListState } from "../../hooks/use-list-state";
import type { Quotation } from "../../types";
import { CustomerName } from "../names";
import { QuotationStatusBadge, quotationStatusLabels, toFilterOptions } from "../status";

const helper = dataTableColumnHelper<Quotation>();

/** Quotations, optionally limited to one customer (then the customer column is left out). */
export function QuotationsTable({ customerId }: { customerId?: string }) {
  const router = useRouter();
  const list = useListState();
  const query = useQuotationList({ ...list.params, customerId });
  const newHref = customerId ? `/sales/quotations/new?customer=${customerId}` : "/sales/quotations/new";

  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("quote_number", {
          header: "Quotation",
          enableHiding: false,
          cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
        }),
        ...(customerId
          ? []
          : [helper.accessor("customer_id", { header: "Customer", cell: (info) => <CustomerName id={info.getValue()} /> })]),
        helper.accessor("status", { header: "Status", cell: (info) => <QuotationStatusBadge status={info.getValue()} /> }),
        helper.accessor("valid_until", {
          header: "Valid until",
          cell: (info) => (info.getValue() ? formatDate(info.getValue() as string) : "—"),
        }),
        helper.accessor("created_at", { header: "Created", cell: (info) => formatDate(info.getValue()) }),
        helper.accessor("total_amount", {
          header: "Total",
          meta: { align: "right" },
          cell: (info) => formatCurrency(toNumber(info.getValue())),
        }),
      ]),
    [customerId],
  );

  return (
    <DataTable
      label="Quotations"
      columns={columns}
      data={query.data?.rows}
      isLoading={query.isPending}
      error={query.error}
      onRetry={() => void query.refetch()}
      isRetrying={query.isRefetching}
      filters={[{ columnId: "status", label: "Statuses", options: toFilterOptions(quotationStatusLabels) }]}
      server={list.server(query.data, query.isPlaceholderData && query.isFetching)}
      getRowId={(quotation) => quotation.id}
      onRowClick={(quotation) => router.push(`/sales/quotations/${quotation.id}`)}
      getRowLabel={(quotation) => `quotation ${quotation.quote_number}`}
      emptyState={
        <EmptyState
          icon={FileText}
          title="No quotations yet"
          description="A quotation is a price offer. Once the customer accepts it, convert it into a sales order."
          action={
            <Button asChild>
              <Link href={newHref}>
                <Plus aria-hidden />
                New quotation
              </Link>
            </Button>
          }
        />
      }
    />
  );
}
