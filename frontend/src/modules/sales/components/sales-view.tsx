"use client";

import { ArrowRightLeft, Check, Download, FileText, PackageCheck, Plus, Receipt, X } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { DocumentLines } from "@/components/shared/document-lines";
import { EmptyState } from "@/components/shared/empty-state";
import { Field } from "@/components/shared/field";
import { FormDialog } from "@/components/shared/form-dialog";
import { RequirePermission } from "@/components/shared/require-permission";
import { StatCard } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/sonner";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { errorMessage, useAction } from "@/hooks/use-action";
import { apiFetch } from "@/lib/api/client";
import {
  keys,
  useCustomers,
  useInvalidate,
  useInvoices,
  useProducts,
  useQuotations,
  useSalesOrders,
} from "@/lib/api/resources";
import type { Invoice, Product, Quotation, SalesLine, SalesOrder } from "@/lib/api/types";
import {
  addDaysIso,
  downloadCsv,
  formatCurrency,
  formatDate,
  formatMoney,
  formatQuantity,
  humanize,
  sumMoney,
  todayIso,
} from "@/lib/utils";

import { QuotationFormDialog } from "./quotation-form-dialog";

type QuotationRow = Quotation & { customer_name: string };
type OrderRow = SalesOrder & { customer_name: string; invoice_number: string | null };

const quoteHelper = dataTableColumnHelper<QuotationRow>();
const orderHelper = dataTableColumnHelper<OrderRow>();

const quotationColumns = quoteHelper.columns([
  quoteHelper.accessor("quote_number", {
    header: "Quotation",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  quoteHelper.accessor("customer_name", { header: "Customer" }),
  quoteHelper.accessor("status", {
    header: "Status",
    cell: (info) => <StatusBadge status={humanize(info.getValue())} />,
    filterFn: "equalsString",
  }),
  quoteHelper.accessor("valid_until", {
    header: "Valid until",
    cell: (info) => (info.getValue() ? formatDate(info.getValue() as string, "short") : "—"),
  }),
  quoteHelper.accessor("created_at", { header: "Created", cell: (info) => formatDate(info.getValue(), "short") }),
  quoteHelper.accessor((row) => Number(row.total_amount), {
    id: "total",
    header: "Total",
    cell: (info) => formatCurrency(info.getValue()),
    meta: { align: "right" },
  }),
]);

const orderColumns = orderHelper.columns([
  orderHelper.accessor("order_number", {
    header: "Sales order",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  orderHelper.accessor("customer_name", { header: "Customer" }),
  orderHelper.accessor("status", {
    header: "Status",
    cell: (info) => <StatusBadge status={humanize(info.getValue())} />,
    filterFn: "equalsString",
  }),
  orderHelper.accessor("invoice_number", { header: "Invoice", cell: (info) => info.getValue() ?? "—" }),
  orderHelper.accessor("created_at", { header: "Created", cell: (info) => formatDate(info.getValue(), "short") }),
  orderHelper.accessor((row) => Number(row.total_amount), {
    id: "total",
    header: "Total",
    cell: (info) => formatCurrency(info.getValue()),
    meta: { align: "right" },
  }),
]);

const quotationStatuses = ["draft", "sent", "accepted", "rejected", "expired"];
const orderStatuses = ["pending", "confirmed", "completed", "cancelled"];

export function SalesView() {
  const { can } = useAuth();
  const [tab, setTab] = useState<"quotations" | "orders">(can("quotations:read") ? "quotations" : "orders");
  const [quotationFormOpen, setQuotationFormOpen] = useState(false);
  const [editingQuotation, setEditingQuotation] = useState<Quotation | null>(null);
  const [selectedQuotationId, setSelectedQuotationId] = useState<string | null>(null);
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);
  const invalidate = useInvalidate();

  const customersQuery = useCustomers();
  const productsQuery = useProducts();
  const quotationsQuery = useQuotations();
  const ordersQuery = useSalesOrders();
  const invoicesQuery = useInvoices();

  const customers = customersQuery.data;
  const customerNames = useMemo(() => new Map((customers ?? []).map((row) => [row.id, row.name])), [customers]);
  const invoiceByOrder = useMemo(
    () => new Map((invoicesQuery.data ?? []).filter((row) => row.status !== "cancelled").map((row) => [row.sales_order_id, row])),
    [invoicesQuery.data],
  );
  const quotations = useMemo<QuotationRow[]>(
    () => (quotationsQuery.data ?? []).map((row) => ({ ...row, customer_name: customerNames.get(row.customer_id) ?? "Unknown customer" })),
    [quotationsQuery.data, customerNames],
  );
  const orders = useMemo<OrderRow[]>(
    () =>
      (ordersQuery.data ?? []).map((row) => ({
        ...row,
        customer_name: customerNames.get(row.customer_id) ?? "Unknown customer",
        invoice_number: invoiceByOrder.get(row.id)?.invoice_number ?? null,
      })),
    [ordersQuery.data, customerNames, invoiceByOrder],
  );

  const selectedQuotation = quotations.find((row) => row.id === selectedQuotationId) ?? null;
  const selectedOrder = orders.find((row) => row.id === selectedOrderId) ?? null;

  const openQuotes = quotations.filter((row) => row.status === "draft" || row.status === "sent");
  const toFulfil = orders.filter((row) => row.status === "confirmed" || row.status === "pending");
  const completed = orders.filter((row) => row.status === "completed");

  function newQuotation() {
    setEditingQuotation(null);
    setQuotationFormOpen(true);
  }

  return (
    <>
      <PageHeader
        title="Sales"
        description="Quote customers, convert accepted quotations into orders, fulfil from stock and invoice completed work."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales" }]}
        actions={
          can("quotations:create") ? (
            <Button onClick={newQuotation}>
              <Plus aria-hidden /> New quotation
            </Button>
          ) : null
        }
      />
      <RequirePermission any={["quotations:read", "sales_orders:read"]}>
        <div className="mb-6 grid gap-4 sm:grid-cols-3">
          <StatCard label="Open quotations" value={`${openQuotes.length} · ${formatCurrency(sumMoney(openQuotes.map((row) => row.total_amount)), "USD", true)}`} icon={FileText} />
          <StatCard label="Orders to fulfil" value={String(toFulfil.length)} icon={PackageCheck} />
          <StatCard label="Completed sales" value={formatCurrency(sumMoney(completed.map((row) => row.total_amount)))} icon={Receipt} />
        </div>

        <Tabs value={tab} onValueChange={(value) => setTab(value as "quotations" | "orders")}>
          <TabsList aria-label="Sales records">
            {can("quotations:read") ? (
              <TabsTrigger value="quotations"><FileText aria-hidden /> Quotations <span className="text-xs text-muted-foreground">{quotations.length}</span></TabsTrigger>
            ) : null}
            {can("sales_orders:read") ? (
              <TabsTrigger value="orders"><ArrowRightLeft aria-hidden /> Sales orders <span className="text-xs text-muted-foreground">{orders.length}</span></TabsTrigger>
            ) : null}
          </TabsList>

          <TabsContent value="quotations">
            <DataTable
              label="Quotations"
              columns={quotationColumns}
              data={quotations}
              isLoading={quotationsQuery.isPending}
              error={quotationsQuery.error}
              onRetry={() => void quotationsQuery.refetch()}
              isRetrying={quotationsQuery.isRefetching}
              searchPlaceholder="Search quotations or customers…"
              filters={[{ columnId: "status", label: "Status", options: quotationStatuses.map((value) => ({ label: humanize(value), value })) }]}
              initialSorting={[{ id: "created_at", desc: true }]}
              onRowClick={(row) => setSelectedQuotationId(row.id)}
              getRowLabel={(row) => row.quote_number}
              toolbarActions={<ExportButton name="quotations" rows={quotations} kind="quotation" />}
              emptyState={
                <EmptyState
                  icon={FileText}
                  title="No quotations yet"
                  description="Create a quotation for an active customer to start a sale."
                  action={can("quotations:create") ? <Button onClick={newQuotation}><Plus aria-hidden /> New quotation</Button> : null}
                />
              }
            />
          </TabsContent>

          <TabsContent value="orders">
            <DataTable
              label="Sales orders"
              columns={orderColumns}
              data={orders}
              isLoading={ordersQuery.isPending}
              error={ordersQuery.error}
              onRetry={() => void ordersQuery.refetch()}
              isRetrying={ordersQuery.isRefetching}
              searchPlaceholder="Search orders, customers or invoices…"
              filters={[{ columnId: "status", label: "Status", options: orderStatuses.map((value) => ({ label: humanize(value), value })) }]}
              initialSorting={[{ id: "created_at", desc: true }]}
              onRowClick={(row) => setSelectedOrderId(row.id)}
              getRowLabel={(row) => row.order_number}
              toolbarActions={<ExportButton name="sales-orders" rows={orders} kind="order" />}
              emptyState={
                <EmptyState
                  icon={ArrowRightLeft}
                  title="No sales orders yet"
                  description="Sales orders are created by converting an accepted quotation."
                />
              }
            />
          </TabsContent>
        </Tabs>
      </RequirePermission>

      <QuotationFormDialog
        key={quotationFormOpen ? `quotation-${editingQuotation?.id ?? "new"}` : "quotation-closed"}
        open={quotationFormOpen}
        quotation={editingQuotation}
        customers={customers ?? []}
        products={productsQuery.data ?? []}
        onOpenChange={(open) => {
          setQuotationFormOpen(open);
          if (!open) setEditingQuotation(null);
        }}
        onSaved={(quotation) => {
          void invalidate(keys.quotations);
          toast.success(editingQuotation ? "Quotation updated" : "Quotation created", { description: quotation.quote_number });
          setQuotationFormOpen(false);
          setEditingQuotation(null);
        }}
      />

      <QuotationDetail
        quotation={selectedQuotation}
        products={productsQuery.data ?? []}
        convertedOrder={selectedQuotation ? orders.find((row) => row.quotation_id === selectedQuotation.id) ?? null : null}
        onClose={() => setSelectedQuotationId(null)}
        onEdit={(quotation) => {
          setEditingQuotation(quotation);
          setQuotationFormOpen(true);
        }}
        onConverted={(order) => {
          setSelectedQuotationId(null);
          setTab("orders");
          setSelectedOrderId(order.id);
        }}
      />
      <OrderDetail
        order={selectedOrder}
        products={productsQuery.data ?? []}
        quotationNumber={selectedOrder ? quotations.find((row) => row.id === selectedOrder.quotation_id)?.quote_number ?? null : null}
        invoice={selectedOrder ? invoiceByOrder.get(selectedOrder.id) ?? null : null}
        onClose={() => setSelectedOrderId(null)}
      />
    </>
  );
}

function ExportButton({ name, rows, kind }: { name: string; rows: (QuotationRow | OrderRow)[]; kind: "quotation" | "order" }) {
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={rows.length === 0}
      onClick={() =>
        downloadCsv(name, [
          { header: kind === "quotation" ? "Quotation" : "Sales order", value: (row: QuotationRow | OrderRow) => ("quote_number" in row ? row.quote_number : row.order_number) },
          { header: "Customer", value: (row) => row.customer_name },
          { header: "Status", value: (row) => humanize(row.status) },
          { header: "Created", value: (row) => row.created_at.slice(0, 10) },
          { header: "Total", value: (row) => row.total_amount },
        ], rows)
      }
    >
      <Download aria-hidden /> Export
    </Button>
  );
}

function lineColumns(products: Product[]) {
  const names = new Map(products.map((product) => [product.id, `${product.sku} · ${product.name}`]));
  return [
    { header: "Product", cell: (line: SalesLine) => names.get(line.product_id) ?? "Product" },
    { header: "Qty", cell: (line: SalesLine) => formatQuantity(line.quantity), align: "right" as const },
    { header: "Unit price", cell: (line: SalesLine) => formatMoney(line.unit_price), align: "right" as const },
    { header: "Total", cell: (line: SalesLine) => <span className="font-medium">{formatMoney(line.line_total)}</span>, align: "right" as const },
  ];
}

function QuotationDetail({
  quotation,
  products,
  convertedOrder,
  onClose,
  onEdit,
  onConverted,
}: {
  quotation: QuotationRow | null;
  products: Product[];
  convertedOrder: SalesOrder | null;
  onClose: () => void;
  onEdit: (quotation: Quotation) => void;
  onConverted: (order: SalesOrder) => void;
}) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();

  async function setStatus(status: string) {
    if (!quotation) return;
    const ok = await run(
      () => apiFetch(`quotations/${quotation.id}/status`, { method: "PATCH", body: { status } }),
      { success: `Quotation ${humanize(status).toLowerCase()}`, description: quotation.quote_number, error: "The quotation status could not be changed" },
    );
    if (ok) await invalidate(keys.quotations);
  }

  async function convert() {
    if (!quotation) return;
    const result: { order?: SalesOrder } = {};
    const ok = await run(
      async () => {
        result.order = await apiFetch<SalesOrder>(`quotations/${quotation.id}/convert`, { method: "POST" });
      },
      { success: "Sales order created", description: `Converted from ${quotation.quote_number}`, error: "The quotation could not be converted" },
    );
    if (ok && result.order) {
      await invalidate(keys.quotations, keys.salesOrders);
      onConverted(result.order);
    }
  }

  const canChange = can("quotations:change_status");

  return (
    <DetailPanel
      open={quotation !== null}
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={quotation?.quote_number ?? "Quotation"}
      description={quotation?.customer_name}
      meta={quotation ? <StatusBadge status={humanize(quotation.status)} /> : null}
      footer={
        quotation ? (
          <>
            {quotation.status === "draft" && can("quotations:update") ? (
              <Button variant="outline" onClick={() => onEdit(quotation)}>Edit draft</Button>
            ) : null}
            {quotation.status === "draft" && canChange ? (
              <Button disabled={busy} onClick={() => void setStatus("sent")}>Mark sent</Button>
            ) : null}
            {quotation.status === "sent" && canChange ? (
              <>
                <Button variant="outline" disabled={busy} onClick={() => void setStatus("rejected")}><X aria-hidden /> Rejected</Button>
                <Button variant="outline" disabled={busy} onClick={() => void setStatus("expired")}>Expired</Button>
                <Button disabled={busy} onClick={() => void setStatus("accepted")}><Check aria-hidden /> Accepted</Button>
              </>
            ) : null}
            {quotation.status === "accepted" && !convertedOrder && can("quotations:convert") && can("sales_orders:create") ? (
              <Button loading={busy} onClick={() => void convert()}>Convert to sales order</Button>
            ) : null}
          </>
        ) : null
      }
    >
      {quotation ? (
        <>
          <DetailList items={[
            { label: "Customer", value: quotation.customer_name },
            { label: "Valid until", value: quotation.valid_until ? formatDate(quotation.valid_until) : "No expiry date" },
            { label: "Created", value: formatDate(quotation.created_at) },
            { label: "Total", value: formatMoney(quotation.total_amount) },
            ...(convertedOrder ? [{ label: "Sales order", value: convertedOrder.order_number }] : []),
            { label: "Notes", value: <span className="whitespace-pre-line">{quotation.notes || "—"}</span> },
          ]} />
          <DocumentLines rows={quotation.lines} columns={lineColumns(products)} rowKey={(line) => String(line.line_number)} />
        </>
      ) : null}
    </DetailPanel>
  );
}

function OrderDetail({
  order,
  products,
  quotationNumber,
  invoice,
  onClose,
}: {
  order: OrderRow | null;
  products: Product[];
  quotationNumber: string | null;
  invoice: Invoice | null;
  onClose: () => void;
}) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [confirm, setConfirm] = useState<"fulfil" | "cancel" | null>(null);
  const [invoiceOpen, setInvoiceOpen] = useState(false);

  async function act(action: "confirm" | "fulfil" | "cancel") {
    if (!order) return;
    const request =
      action === "confirm"
        ? () => apiFetch(`sales-orders/${order.id}/status`, { method: "PATCH", body: { status: "confirmed" } })
        : () => apiFetch(`sales-orders/${order.id}/${action}`, { method: "POST" });
    const labels = { confirm: "Order confirmed", fulfil: "Order fulfilled", cancel: "Order cancelled" };
    const ok = await run(request, { success: labels[action], description: order.order_number, error: `The order could not be ${action === "confirm" ? "confirmed" : action === "fulfil" ? "fulfilled" : "cancelled"}` });
    if (ok) await invalidate(keys.salesOrders, keys.balances, keys.transactions, keys.dashboard, keys.reports);
    if (!ok && action !== "confirm") throw new Error("action failed");
  }

  return (
    <>
      <DetailPanel
        open={order !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={order?.order_number ?? "Sales order"}
        description={order?.customer_name}
        meta={order ? <StatusBadge status={humanize(order.status)} /> : null}
        footer={
          order ? (
            <>
              {(order.status === "pending" || order.status === "confirmed") && can("sales_orders:cancel") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirm("cancel")}>Cancel order</Button>
              ) : null}
              {order.status === "pending" && can("sales_orders:change_status") ? (
                <Button disabled={busy} onClick={() => void act("confirm")}>Confirm order</Button>
              ) : null}
              {order.status === "confirmed" && can("sales_orders:fulfil") ? (
                <Button disabled={busy} onClick={() => setConfirm("fulfil")}><PackageCheck aria-hidden /> Fulfil from stock</Button>
              ) : null}
              {order.status === "completed" && !invoice && can("invoices:create") ? (
                <Button onClick={() => setInvoiceOpen(true)}><Receipt aria-hidden /> Create invoice</Button>
              ) : null}
              {invoice && can("invoices:read") ? (
                <Button variant="outline" asChild><Link href="/accounting">View invoice {invoice.invoice_number}</Link></Button>
              ) : null}
            </>
          ) : null
        }
      >
        {order ? (
          <>
            {order.status === "completed" ? (
              <Alert tone="success" className="mb-4">Fulfilled: stock for tracked products was deducted.</Alert>
            ) : null}
            <DetailList items={[
              { label: "Customer", value: order.customer_name },
              { label: "Quotation", value: quotationNumber ?? "—" },
              { label: "Created", value: formatDate(order.created_at) },
              { label: "Total", value: formatMoney(order.total_amount) },
              ...(invoice ? [{ label: "Invoice", value: `${invoice.invoice_number} · ${humanize(invoice.status)}` }] : []),
            ]} />
            <DocumentLines rows={order.lines} columns={lineColumns(products)} rowKey={(line) => String(line.line_number)} />
          </>
        ) : null}
      </DetailPanel>
      <ConfirmDialog
        open={confirm === "fulfil"}
        onOpenChange={(open) => setConfirm(open ? "fulfil" : null)}
        title={`Fulfil ${order?.order_number ?? "this order"}?`}
        description="Stock for every tracked product on the order is deducted now. If any product is short, nothing is deducted and the order stays confirmed."
        confirmLabel="Fulfil order"
        onConfirm={() => act("fulfil")}
      />
      <ConfirmDialog
        open={confirm === "cancel"}
        onOpenChange={(open) => setConfirm(open ? "cancel" : null)}
        title={`Cancel ${order?.order_number ?? "this order"}?`}
        description="The order can no longer be fulfilled or invoiced. This cannot be undone."
        confirmLabel="Cancel order"
        destructive
        onConfirm={() => act("cancel")}
      />
      {order ? (
        <InvoiceFromOrderDialog key={invoiceOpen ? order.id : "closed"} open={invoiceOpen} order={order} onOpenChange={setInvoiceOpen} />
      ) : null}
    </>
  );
}

function InvoiceFromOrderDialog({ open, order, onOpenChange }: { open: boolean; order: OrderRow; onOpenChange: (open: boolean) => void }) {
  const invalidate = useInvalidate();
  const [invoiceDate, setInvoiceDate] = useState(todayIso());
  const [dueDate, setDueDate] = useState(addDaysIso(todayIso(), 30));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit() {
    setError("");
    if (!invoiceDate || !dueDate) return setError("Enter an invoice date and a due date.");
    if (dueDate < invoiceDate) return setError("The due date cannot be before the invoice date.");
    setSaving(true);
    try {
      const invoice = await apiFetch<Invoice>(`invoices/from-sales-order/${order.id}`, {
        method: "POST",
        body: { invoice_date: invoiceDate, due_date: dueDate },
      });
      await invalidate(keys.invoices);
      toast.success("Draft invoice created", { description: `${invoice.invoice_number} — issue it from Accounting.` });
      onOpenChange(false);
    } catch (cause) {
      setError(errorMessage(cause, "The invoice could not be created."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      title={`Invoice ${order.order_number}`}
      description={`Creates a draft invoice for ${order.customer_name} totalling ${formatMoney(order.total_amount)}.`}
      submitLabel="Create draft invoice"
      submitting={saving}
      error={error}
      onSubmit={submit}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Invoice date" required>
          <Input type="date" value={invoiceDate} onChange={(event) => setInvoiceDate(event.target.value)} />
        </Field>
        <Field label="Due date" required>
          <Input type="date" min={invoiceDate} value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}
