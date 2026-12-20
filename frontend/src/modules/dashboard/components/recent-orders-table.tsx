"use client";

import { ShoppingCart } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { formatCurrency, formatDate } from "@/lib/utils";

import type { RecentOrder } from "../types";

const helper = dataTableColumnHelper<RecentOrder>();

const columns = helper.columns([
  helper.accessor("number", {
    header: "Order",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  helper.accessor("customer", { header: "Customer" }),
  helper.accessor("date", {
    header: "Date",
    cell: (info) => formatDate(info.getValue()),
    sortFn: "text",
  }),
  helper.accessor("status", {
    header: "Status",
    cell: (info) => <StatusBadge status={info.getValue()} />,
    filterFn: "equalsString",
  }),
  helper.accessor("total", {
    header: "Total",
    cell: (info) => formatCurrency(info.getValue()),
    meta: { align: "right" },
  }),
]);

const statusOptions = ["Draft", "Confirmed", "Fulfilled", "Cancelled"].map((status) => ({
  label: status,
  value: status,
}));

interface RecentOrdersTableProps {
  data: RecentOrder[] | undefined;
  isLoading: boolean;
  error: unknown;
  onRetry: () => void;
  isRetrying: boolean;
  onCreateOrder: () => void;
}

export function RecentOrdersTable({
  data,
  isLoading,
  error,
  onRetry,
  isRetrying,
  onCreateOrder,
}: RecentOrdersTableProps) {
  const [selected, setSelected] = useState<RecentOrder | null>(null);

  return (
    <>
      <DataTable
        label="Recent sales orders"
        columns={columns}
        data={data}
        isLoading={isLoading}
        error={error}
        onRetry={onRetry}
        isRetrying={isRetrying}
        searchPlaceholder="Search orders or customers…"
        filters={[{ columnId: "status", label: "Statuses", options: statusOptions }]}
        initialSorting={[{ id: "date", desc: true }]}
        pageSize={5}
        onRowClick={setSelected}
        getRowLabel={(order) => `order ${order.number}`}
        emptyState={
          <EmptyState
            icon={ShoppingCart}
            title="No sales orders yet"
            description="Orders you create will show up here with their status and totals."
            action={<Button onClick={onCreateOrder}>Create a sales order</Button>}
          />
        }
      />
      <DetailPanel
        open={selected !== null}
        onOpenChange={(open) => (open ? undefined : setSelected(null))}
        title={selected ? `Sales order ${selected.number}` : "Sales order"}
        description={selected?.customer}
        meta={selected ? <StatusBadge status={selected.status} /> : null}
        footer={
          <>
            <Button variant="outline" onClick={() => setSelected(null)}>
              Close
            </Button>
            <Button asChild>
              <Link href="/sales">Open in Sales</Link>
            </Button>
          </>
        }
      >
        {selected ? (
          <DetailList
            items={[
              { label: "Order number", value: selected.number },
              { label: "Customer", value: selected.customer },
              { label: "Order date", value: formatDate(selected.date) },
              { label: "Status", value: selected.status },
              { label: "Total", value: formatCurrency(selected.total) },
            ]}
          />
        ) : null}
      </DetailPanel>
    </>
  );
}
