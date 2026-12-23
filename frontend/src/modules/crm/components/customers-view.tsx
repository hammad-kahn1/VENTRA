"use client";

import { Download, Plus, UsersRound } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { RequirePermission } from "@/components/shared/require-permission";
import { StatCard } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/sonner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAction } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import { keys, useCustomers, useInvalidate, useInvoices, useQuotations, useSalesOrders } from "@/lib/api/resources";
import type { Customer } from "@/lib/api/types";
import { downloadCsv, formatCurrency, formatDate, formatMoney, humanize, sumMoney } from "@/lib/utils";

import { CustomerFormDialog } from "./customer-form-dialog";

type CustomerRow = Customer & { outstanding: number; order_count: number };

const helper = dataTableColumnHelper<CustomerRow>();

const baseColumns = [
  helper.accessor("name", {
    header: "Customer",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  helper.accessor("contact_person", { header: "Contact", cell: (info) => info.getValue() || "—" }),
  helper.accessor("email", { header: "Email", cell: (info) => info.getValue() || "—" }),
  helper.accessor("phone", { header: "Phone", cell: (info) => info.getValue() || "—" }),
  helper.accessor("order_count", { header: "Orders", meta: { align: "right" } }),
];
const outstandingColumn = helper.accessor("outstanding", {
  header: "Outstanding",
  cell: (info) => formatCurrency(info.getValue()),
  meta: { align: "right" },
});
const statusColumn = helper.accessor((row) => (row.is_active ? "true" : "false"), {
  id: "is_active",
  header: "Status",
  cell: (info) => <StatusBadge status={info.getValue() === "true" ? "Active" : "Inactive"} />,
  filterFn: "equalsString",
});

export function CustomersView() {
  return (
    <>
      <PageHeader
        title="CRM"
        description="Customer records, contacts and each customer’s quotations, orders and invoices."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "CRM" }]}
        actions={<CustomerActions />}
      />
      <RequirePermission any={["customers:read"]}>
        <CustomersContent />
      </RequirePermission>
    </>
  );
}

function CustomerActions() {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const invalidate = useInvalidate();
  if (!can("customers:create")) return null;
  return (
    <>
      <Button onClick={() => setOpen(true)}>
        <Plus aria-hidden /> Add customer
      </Button>
      <CustomerFormDialog
        key={open ? "new-open" : "new-closed"}
        open={open}
        customer={null}
        onOpenChange={setOpen}
        onSaved={(saved) => {
          void invalidate(keys.customers);
          toast.success("Customer added", { description: saved.name });
          setOpen(false);
        }}
      />
    </>
  );
}

function CustomersContent() {
  const { can } = useAuth();
  const customersQuery = useCustomers();
  const ordersQuery = useSalesOrders();
  const invoicesQuery = useInvoices();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const rows: CustomerRow[] = useMemo(() => {
    const outstanding = new Map<string, string[]>();
    for (const invoice of invoicesQuery.data ?? []) {
      if (invoice.status === "issued" || invoice.status === "partially_paid") {
        outstanding.set(invoice.customer_id, [...(outstanding.get(invoice.customer_id) ?? []), invoice.outstanding_amount]);
      }
    }
    const orderCounts = new Map<string, number>();
    for (const order of ordersQuery.data ?? []) {
      orderCounts.set(order.customer_id, (orderCounts.get(order.customer_id) ?? 0) + 1);
    }
    return (customersQuery.data ?? []).map((customer) => ({
      ...customer,
      outstanding: sumMoney(outstanding.get(customer.id) ?? []),
      order_count: orderCounts.get(customer.id) ?? 0,
    }));
  }, [customersQuery.data, invoicesQuery.data, ordersQuery.data]);

  const showFinance = can("invoices:read");
  const columns = useMemo(
    () => helper.columns([...baseColumns, ...(showFinance ? [outstandingColumn] : []), statusColumn]),
    [showFinance],
  );

  const active = rows.filter((row) => row.is_active).length;
  const totalOutstanding = sumMoney(rows.map((row) => row.outstanding));
  const selected = rows.find((row) => row.id === selectedId) ?? null;

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard label="Active customers" value={String(active)} icon={UsersRound} />
        <StatCard label="Inactive customers" value={String(rows.length - active)} />
        {showFinance ? <StatCard label="Outstanding receivables" value={formatCurrency(totalOutstanding)} /> : null}
      </div>
      <DataTable
        label="Customers"
        columns={columns}
        data={rows}
        isLoading={customersQuery.isPending}
        error={customersQuery.error}
        onRetry={() => void customersQuery.refetch()}
        isRetrying={customersQuery.isRefetching}
        searchPlaceholder="Search name, contact, email or phone…"
        filters={[{ columnId: "is_active", label: "Status", options: [{ label: "Active", value: "true" }, { label: "Inactive", value: "false" }] }]}
        initialSorting={[{ id: "name", desc: false }]}
        onRowClick={(row) => setSelectedId(row.id)}
        getRowLabel={(row) => row.name}
        toolbarActions={
          <Button
            variant="outline"
            size="sm"
            disabled={rows.length === 0}
            onClick={() =>
              downloadCsv("customers", [
                { header: "Name", value: (row: CustomerRow) => row.name },
                { header: "Contact", value: (row) => row.contact_person },
                { header: "Email", value: (row) => row.email },
                { header: "Phone", value: (row) => row.phone },
                { header: "Tax ID", value: (row) => row.tax_id },
                { header: "Status", value: (row) => (row.is_active ? "Active" : "Inactive") },
                ...(showFinance ? [{ header: "Outstanding", value: (row: CustomerRow) => row.outstanding.toFixed(2) }] : []),
              ], rows)
            }
          >
            <Download aria-hidden /> Export
          </Button>
        }
        emptyState={
          <EmptyState
            icon={UsersRound}
            title="No customers yet"
            description={can("customers:create") ? "Add your first customer to start quoting." : "Customers will appear here once they are added."}
          />
        }
      />
      <CustomerDetail customer={selected} onClose={() => setSelectedId(null)} />
    </div>
  );
}

function CustomerDetail({ customer, onClose }: { customer: CustomerRow | null; onClose: () => void }) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [editing, setEditing] = useState(false);
  const [confirmDeactivate, setConfirmDeactivate] = useState(false);
  const quotations = useQuotations();
  const orders = useSalesOrders();
  const invoices = useInvoices();

  const history = useMemo(() => {
    if (!customer) return { quotations: [], orders: [], invoices: [] };
    return {
      quotations: (quotations.data ?? []).filter((row) => row.customer_id === customer.id),
      orders: (orders.data ?? []).filter((row) => row.customer_id === customer.id),
      invoices: (invoices.data ?? []).filter((row) => row.customer_id === customer.id),
    };
  }, [customer, quotations.data, orders.data, invoices.data]);

  async function deactivate() {
    if (!customer) return;
    const ok = await run(() => apiFetch(`customers/${customer.id}/deactivate`, { method: "PATCH" }), {
      success: "Customer deactivated",
      description: customer.name,
      error: "The customer could not be deactivated",
    });
    if (ok) await invalidate(keys.customers);
    else throw new Error("not deactivated");
  }

  const invoiced = sumMoney(history.invoices.filter((row) => row.status !== "cancelled" && row.status !== "draft").map((row) => row.total_amount));

  return (
    <>
      <DetailPanel
        open={customer !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={customer?.name ?? "Customer"}
        description={customer?.contact_person ?? "Customer record"}
        meta={customer ? <StatusBadge status={customer.is_active ? "Active" : "Inactive"} /> : null}
        footer={
          customer ? (
            <>
              {customer.is_active && can("customers:deactivate") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirmDeactivate(true)}>
                  Deactivate
                </Button>
              ) : null}
              {can("customers:update") ? <Button variant="outline" onClick={() => setEditing(true)}>Edit</Button> : null}
              {can("quotations:create") && customer.is_active ? (
                <Button asChild><Link href="/sales">New quotation</Link></Button>
              ) : null}
            </>
          ) : null
        }
      >
        {customer ? (
          <Tabs defaultValue="profile">
            <TabsList aria-label="Customer sections">
              <TabsTrigger value="profile">Profile</TabsTrigger>
              <TabsTrigger value="history">History</TabsTrigger>
            </TabsList>
            <TabsContent value="profile">
              <DetailList items={[
                { label: "Contact", value: customer.contact_person || "—" },
                { label: "Email", value: customer.email ? <a className="text-primary hover:underline" href={`mailto:${customer.email}`}>{customer.email}</a> : "—" },
                { label: "Phone", value: customer.phone || "—" },
                { label: "Billing address", value: <span className="whitespace-pre-line">{customer.billing_address || "—"}</span> },
                { label: "Shipping address", value: <span className="whitespace-pre-line">{customer.shipping_address || "—"}</span> },
                { label: "Tax ID", value: customer.tax_id || "—" },
                { label: "Registration no.", value: customer.registration_number || "—" },
                { label: "Notes", value: <span className="whitespace-pre-line">{customer.notes || "—"}</span> },
                { label: "Customer since", value: formatDate(customer.created_at) },
              ]} />
            </TabsContent>
            <TabsContent value="history" className="space-y-5">
              {can("invoices:read") ? (
                <div className="grid grid-cols-2 gap-3">
                  <Metric label="Invoiced" value={formatCurrency(invoiced)} />
                  <Metric label="Outstanding" value={formatCurrency(customer.outstanding)} />
                </div>
              ) : null}
              {can("quotations:read") ? (
                <HistoryList title="Quotations" empty="No quotations." rows={history.quotations.map((row) => ({
                  id: row.id, label: row.quote_number, date: row.created_at, status: row.status, amount: row.total_amount,
                }))} />
              ) : null}
              {can("sales_orders:read") ? (
                <HistoryList title="Sales orders" empty="No sales orders." rows={history.orders.map((row) => ({
                  id: row.id, label: row.order_number, date: row.created_at, status: row.status, amount: row.total_amount,
                }))} />
              ) : null}
              {can("invoices:read") ? (
                <HistoryList title="Invoices" empty="No invoices." rows={history.invoices.map((row) => ({
                  id: row.id, label: row.invoice_number, date: row.invoice_date, status: row.status, amount: row.total_amount,
                  extra: row.status === "issued" || row.status === "partially_paid" ? `${formatMoney(row.outstanding_amount)} due ${formatDate(row.due_date, "short")}` : undefined,
                }))} />
              ) : null}
            </TabsContent>
          </Tabs>
        ) : null}
      </DetailPanel>
      {customer ? (
        <CustomerFormDialog
          key={editing ? `edit-${customer.id}` : "edit-closed"}
          open={editing}
          customer={customer}
          onOpenChange={setEditing}
          onSaved={(saved) => {
            void invalidate(keys.customers);
            toast.success("Customer updated", { description: saved.name });
            setEditing(false);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={confirmDeactivate}
        onOpenChange={setConfirmDeactivate}
        title="Deactivate this customer?"
        description={`${customer?.name ?? "This customer"} will no longer be available for new quotations. Existing records are kept.`}
        confirmLabel="Deactivate customer"
        destructive
        onConfirm={deactivate}
      />
    </>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums">{value}</p>
    </div>
  );
}

function HistoryList({
  title,
  empty,
  rows,
}: {
  title: string;
  empty: string;
  rows: { id: string; label: string; date: string; status: string; amount: string; extra?: string }[];
}) {
  return (
    <section aria-label={title}>
      <h3 className="mb-2 text-sm font-semibold">{title} <span className="font-normal text-muted-foreground">({rows.length})</span></h3>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{empty}</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border">
          {rows.slice(0, 20).map((row) => (
            <li key={row.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
              <div className="min-w-0">
                <p className="font-medium">{row.label}</p>
                <p className="text-xs text-muted-foreground">{formatDate(row.date, "short")}{row.extra ? ` · ${row.extra}` : ""}</p>
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <StatusBadge status={humanize(row.status)} />
                <span className="tabular-nums">{formatMoney(row.amount)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
      {rows.length > 20 ? <p className="mt-1 text-xs text-muted-foreground">Showing the 20 most recent of {rows.length}.</p> : null}
    </section>
  );
}
