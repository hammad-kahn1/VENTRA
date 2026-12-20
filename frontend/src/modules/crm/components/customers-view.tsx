"use client";

import { Download, Plus, Trash2, UsersRound } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { formatCurrency, formatDate, formatNumber } from "@/lib/utils";

import { useCustomers, useDeleteCustomer } from "../api";
import type { Customer } from "../types";
import { CustomerFormDialog } from "./customer-form-dialog";

const helper = dataTableColumnHelper<Customer>();

const columns = helper.columns([
  helper.accessor("name", {
    header: "Customer",
    cell: (info) => (
      <div>
        <p className="font-medium text-foreground">{info.getValue()}</p>
        <p className="text-xs text-muted-foreground">{info.row.original.email}</p>
      </div>
    ),
  }),
  helper.accessor("contact", { header: "Contact" }),
  helper.accessor("city", { header: "City" }),
  helper.accessor("segment", { header: "Segment", filterFn: "equalsString" }),
  helper.accessor("status", {
    header: "Status",
    cell: (info) => <StatusBadge status={info.getValue()} />,
    filterFn: "equalsString",
  }),
  helper.accessor("balance", {
    header: "Balance due",
    cell: (info) => formatCurrency(info.getValue()),
    meta: { align: "right" },
  }),
]);

const toOptions = (values: string[]) => values.map((value) => ({ label: value, value }));

function downloadCsv(rows: Customer[]) {
  const header = ["Name", "Contact", "Email", "Phone", "City", "Segment", "Status", "Balance"];
  const escape = (value: unknown) => `"${String(value).replaceAll('"', '""')}"`;
  const lines = rows.map((c) =>
    [c.name, c.contact, c.email, c.phone, c.city, c.segment, c.status, c.balance].map(escape).join(","),
  );
  const blob = new Blob([[header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "ventra-customers.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export function CustomersView() {
  const { data, isPending, error, refetch, isRefetching } = useCustomers();
  const deleteCustomer = useDeleteCustomer();
  const [formOpen, setFormOpen] = useState(false);
  const [selected, setSelected] = useState<Customer | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const active = data?.filter((c) => c.status === "Active").length ?? 0;
  const balance = data?.reduce((sum, c) => sum + c.balance, 0) ?? 0;

  async function handleDelete() {
    if (!selected) return;
    try {
      await deleteCustomer.mutateAsync(selected.id);
      toast.success("Customer deleted", { description: selected.name });
      setSelected(null);
    } catch {
      toast.error("The customer couldn't be deleted", { description: "Please try again." });
      throw new Error("Delete failed");
    }
  }

  return (
    <>
      <PageHeader
        title="Customers"
        description="Customers, contacts and the relationships behind every deal."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "CRM", href: "/crm" }, { label: "Customers" }]}
        actions={
          <>
            <Button
              variant="outline"
              disabled={!data?.length}
              onClick={() => {
                if (data) downloadCsv(data);
                toast.success("Export started", { description: "ventra-customers.csv" });
              }}
            >
              <Download aria-hidden />
              Export
            </Button>
            <Button onClick={() => setFormOpen(true)}>
              <Plus aria-hidden />
              Add customer
            </Button>
          </>
        }
      />

      <section aria-label="Customer figures" className="mb-6 grid gap-4 sm:grid-cols-3">
        {isPending ? (
          Array.from({ length: 3 }, (_, i) => <StatCardSkeleton key={i} />)
        ) : (
          <>
            <StatCard label="Customers" value={formatNumber(data?.length ?? 0)} />
            <StatCard label="Active customers" value={formatNumber(active)} />
            <StatCard label="Balance due" value={formatCurrency(balance)} />
          </>
        )}
      </section>

      <DataTable
        label="Customers"
        columns={columns}
        data={data}
        isLoading={isPending}
        error={error}
        onRetry={() => void refetch()}
        isRetrying={isRefetching}
        searchPlaceholder="Search customers…"
        filters={[
          { columnId: "segment", label: "Segments", options: toOptions(["Enterprise", "Mid-market", "Small business"]) },
          { columnId: "status", label: "Statuses", options: toOptions(["Active", "Inactive"]) },
        ]}
        initialSorting={[{ id: "name", desc: false }]}
        onRowClick={setSelected}
        getRowLabel={(customer) => customer.name}
        emptyState={
          <EmptyState
            icon={UsersRound}
            title="No customers yet"
            description="Add your first customer to start quoting and invoicing."
            action={
              <Button onClick={() => setFormOpen(true)}>
                <Plus aria-hidden />
                Add customer
              </Button>
            }
          />
        }
      />

      <CustomerFormDialog open={formOpen} onOpenChange={setFormOpen} />

      <DetailPanel
        open={selected !== null}
        onOpenChange={(open) => (open ? undefined : setSelected(null))}
        title={selected?.name ?? "Customer"}
        description={selected ? `${selected.segment} · ${selected.city}` : undefined}
        meta={selected ? <StatusBadge status={selected.status} /> : null}
        footer={
          <>
            <Button variant="outline" onClick={() => setConfirmOpen(true)} className="text-danger hover:bg-danger-soft">
              <Trash2 aria-hidden />
              Delete
            </Button>
            <Button onClick={() => setSelected(null)}>Done</Button>
          </>
        }
      >
        {selected ? (
          <DetailList
            items={[
              { label: "Contact", value: selected.contact },
              { label: "Email", value: <a className="text-primary underline-offset-4 hover:underline" href={`mailto:${selected.email}`}>{selected.email}</a> },
              { label: "Phone", value: selected.phone || "—" },
              { label: "City", value: selected.city || "—" },
              { label: "Segment", value: selected.segment },
              { label: "Balance due", value: formatCurrency(selected.balance) },
              { label: "Customer since", value: formatDate(selected.since) },
            ]}
          />
        ) : null}
      </DetailPanel>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title="Delete this customer?"
        description={`${selected?.name ?? "This customer"} will be removed from your customer list. This can't be undone.`}
        confirmLabel="Delete customer"
        destructive
        onConfirm={handleDelete}
      />
    </>
  );
}
