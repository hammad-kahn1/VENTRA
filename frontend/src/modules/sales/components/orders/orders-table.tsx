"use client";

import { ClipboardList } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toNumber } from "@/lib/api";
import { formatCurrency, formatDate } from "@/lib/utils";

import { useOrderList } from "../../api";
import { useListState } from "../../hooks/use-list-state";
import type { SalesOrder } from "../../types";
import { CustomerName } from "../names";
import { OrderStatusBadge, orderStatusLabels, toFilterOptions } from "../status";

const helper = dataTableColumnHelper<SalesOrder>();

/** Sales orders, optionally limited to one customer. */
export function OrdersTable({ customerId }: { customerId?: string }) {
  const router = useRouter();
  const list = useListState();
  const query = useOrderList({ ...list.params, customerId });

  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("order_number", {
          header: "Order",
          enableHiding: false,
          cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
        }),
        ...(customerId
          ? []
          : [helper.accessor("customer_id", { header: "Customer", cell: (info) => <CustomerName id={info.getValue()} /> })]),
        helper.accessor("status", { header: "Status", cell: (info) => <OrderStatusBadge status={info.getValue()} /> }),
        helper.accessor("lines", { header: "Lines", cell: (info) => info.getValue().length, meta: { align: "right" } }),
        helper.accessor("created_at", { header: "Ordered", cell: (info) => formatDate(info.getValue()) }),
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
      label="Sales orders"
      columns={columns}
      data={query.data?.rows}
      isLoading={query.isPending}
      error={query.error}
      onRetry={() => void query.refetch()}
      isRetrying={query.isRefetching}
      filters={[{ columnId: "status", label: "Statuses", options: toFilterOptions(orderStatusLabels) }]}
      server={list.server(query.data, query.isPlaceholderData && query.isFetching)}
      getRowId={(order) => order.id}
      onRowClick={(order) => router.push(`/sales/orders/${order.id}`)}
      getRowLabel={(order) => `order ${order.order_number}`}
      emptyState={
        <EmptyState
          icon={ClipboardList}
          title="No sales orders yet"
          description="Orders are created from accepted quotations."
          action={
            <Button asChild variant="outline">
              <Link href="/sales/quotations">Go to quotations</Link>
            </Button>
          }
        />
      }
    />
  );
}
