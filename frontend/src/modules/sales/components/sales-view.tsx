"use client";

import { ArrowRightLeft, Check, FileText, Plus, UserRound, X } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { EmptyState } from "@/components/shared/empty-state";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/shared/status-badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { toast } from "@/components/ui/sonner";
import { ApiError, apiFetch } from "@/lib/api/client";
import { formatCurrency, formatDate } from "@/lib/utils";

import {
  useQuotations,
  useSalesCustomers,
  useSalesOrders,
  useSalesProducts,
} from "../api";
import type { Customer, Quotation, SalesOrder } from "../types";
import { CustomerFormDialog } from "./customer-form-dialog";
import { QuotationFormDialog } from "./quotation-form-dialog";

type SalesTab = "quotations" | "orders" | "customers";
type QuotationRow = Quotation & { customer_name: string };
type OrderRow = SalesOrder & { customer_name: string };
const EMPTY_CUSTOMERS: Customer[] = [];
const EMPTY_QUOTATIONS: Quotation[] = [];
const EMPTY_ORDERS: SalesOrder[] = [];

const quoteHelper = dataTableColumnHelper<QuotationRow>();
const orderHelper = dataTableColumnHelper<OrderRow>();
const customerHelper = dataTableColumnHelper<Customer>();

const quotationColumns = quoteHelper.columns([
  quoteHelper.accessor("quote_number", {
    header: "Quotation",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  quoteHelper.accessor("customer_name", { header: "Customer" }),
  quoteHelper.accessor("status", { header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  quoteHelper.accessor("valid_until", { header: "Valid until", cell: (info) => info.getValue() ? formatDate(info.getValue() as string, "short") : "—" }),
  quoteHelper.accessor("total_amount", { header: "Total", cell: (info) => formatCurrency(Number(info.getValue())), meta: { align: "right" } }),
]);

const orderColumns = orderHelper.columns([
  orderHelper.accessor("order_number", {
    header: "Sales order",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  orderHelper.accessor("customer_name", { header: "Customer" }),
  orderHelper.accessor("status", { header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  orderHelper.accessor("created_at", { header: "Created", cell: (info) => formatDate(info.getValue(), "short") }),
  orderHelper.accessor("total_amount", { header: "Total", cell: (info) => formatCurrency(Number(info.getValue())), meta: { align: "right" } }),
]);

const customerColumns = customerHelper.columns([
  customerHelper.accessor("name", {
    header: "Customer",
    cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span>,
  }),
  customerHelper.accessor("contact_person", { header: "Contact", cell: (info) => info.getValue() || "—" }),
  customerHelper.accessor("email", { header: "Email", cell: (info) => info.getValue() || "—" }),
  customerHelper.accessor("phone", { header: "Phone", cell: (info) => info.getValue() || "—" }),
  customerHelper.accessor("is_active", {
    header: "Status",
    cell: (info) => <StatusBadge status={info.getValue() ? "Active" : "Inactive"} />,
    filterFn: (row, columnId, filterValue) => String(row.getValue(columnId)) === filterValue,
  }),
]);

export function SalesView() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<SalesTab>("quotations");
  const [quotationFormOpen, setQuotationFormOpen] = useState(false);
  const [editingQuotation, setEditingQuotation] = useState<Quotation | null>(null);
  const [customerFormOpen, setCustomerFormOpen] = useState(false);
  const [editingCustomer, setEditingCustomer] = useState<Customer | null>(null);
  const [selectedQuotationId, setSelectedQuotationId] = useState<string | null>(null);
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);
  const [selectedCustomerId, setSelectedCustomerId] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmCustomerDeactivate, setConfirmCustomerDeactivate] = useState(false);

  const customersQuery = useSalesCustomers();
  const productsQuery = useSalesProducts();
  const quotationsQuery = useQuotations();
  const ordersQuery = useSalesOrders();
  const selectedQuotationQuery = useQuery({
    queryKey: ["sales", "quotation", selectedQuotationId],
    queryFn: () => apiFetch<Quotation>(`quotations/${selectedQuotationId}`, { cache: "no-store" }),
    enabled: selectedQuotationId !== null,
  });
  const selectedOrderQuery = useQuery({
    queryKey: ["sales", "order", selectedOrderId],
    queryFn: () => apiFetch<SalesOrder>(`sales-orders/${selectedOrderId}`, { cache: "no-store" }),
    enabled: selectedOrderId !== null,
  });
  const selectedCustomerQuery = useQuery({
    queryKey: ["sales", "customer", selectedCustomerId],
    queryFn: () => apiFetch<Customer>(`customers/${selectedCustomerId}`, { cache: "no-store" }),
    enabled: selectedCustomerId !== null,
  });
  const customers = customersQuery.data ?? EMPTY_CUSTOMERS;
  const quotations = quotationsQuery.data ?? EMPTY_QUOTATIONS;
  const orders = ordersQuery.data ?? EMPTY_ORDERS;

  const customerNames = useMemo(() => new Map(customers.map((customer) => [customer.id, customer.name])), [customers]);
  const enrichedQuotations = useMemo(() => quotations.map((quotation) => ({
    ...quotation,
    customer_name: customerNames.get(quotation.customer_id) ?? quotation.customer_id,
  })), [customerNames, quotations]);
  const enrichedOrders = useMemo(() => orders.map((order) => ({
    ...order,
    customer_name: customerNames.get(order.customer_id) ?? order.customer_id,
  })), [customerNames, orders]);
  const selectedQuotation = selectedQuotationQuery.data
    ?? quotations.find((quotation) => quotation.id === selectedQuotationId)
    ?? null;
  const selectedOrder = selectedOrderQuery.data
    ?? orders.find((order) => order.id === selectedOrderId)
    ?? null;
  const selectedCustomer = selectedCustomerQuery.data
    ?? customers.find((customer) => customer.id === selectedCustomerId)
    ?? null;
  const existingOrder = selectedQuotation && orders.find((order) => order.quotation_id === selectedQuotation.id);

  function closeQuotationForm() {
    setQuotationFormOpen(false);
    setEditingQuotation(null);
  }

  function closeCustomerForm() {
    setCustomerFormOpen(false);
    setEditingCustomer(null);
  }

  async function updateQuotationStatus(quotation: Quotation, status: string) {
    setActionError("");
    setBusy(true);
    try {
      await apiFetch<Quotation>(`quotations/${quotation.id}/status`, { method: "PATCH", body: { status } });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["sales", "quotations"] }),
        queryClient.invalidateQueries({ queryKey: ["sales", "quotation", quotation.id] }),
      ]);
      toast.success("Quotation status updated", { description: `${quotation.quote_number} · ${status}` });
    } catch (cause) {
      setActionError(cause instanceof ApiError ? cause.message : "The quotation status could not be updated.");
    } finally {
      setBusy(false);
    }
  }

  async function convertQuotation(quotation: Quotation) {
    setActionError("");
    setBusy(true);
    try {
      await apiFetch<SalesOrder>(`quotations/${quotation.id}/convert`, { method: "POST" });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["sales", "quotations"] }),
        queryClient.invalidateQueries({ queryKey: ["sales", "orders"] }),
        queryClient.invalidateQueries({ queryKey: ["sales", "quotation", quotation.id] }),
      ]);
      setSelectedQuotationId(null);
      setTab("orders");
      toast.success("Sales order created", { description: `Converted from ${quotation.quote_number}` });
    } catch (cause) {
      setActionError(cause instanceof ApiError ? cause.message : "The quotation could not be converted.");
    } finally {
      setBusy(false);
    }
  }

  async function updateOrderStatus(order: SalesOrder, status: string) {
    setActionError("");
    setBusy(true);
    try {
      await apiFetch<SalesOrder>(`sales-orders/${order.id}/status`, { method: "PATCH", body: { status } });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["sales", "orders"] }),
        queryClient.invalidateQueries({ queryKey: ["sales", "order", order.id] }),
      ]);
      toast.success("Sales order status updated", { description: `${order.order_number} · ${status}` });
    } catch (cause) {
      setActionError(cause instanceof ApiError ? cause.message : "The sales order status could not be updated.");
    } finally {
      setBusy(false);
    }
  }

  async function deactivateCustomer() {
    if (!selectedCustomer) return;
    setActionError("");
    setBusy(true);
    try {
      await apiFetch<Customer>(`customers/${selectedCustomer.id}/deactivate`, { method: "PATCH" });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["sales", "customers"] }),
        queryClient.invalidateQueries({ queryKey: ["sales", "customer", selectedCustomer.id] }),
      ]);
      setConfirmCustomerDeactivate(false);
      toast.success("Customer deactivated", { description: selectedCustomer.name });
      setSelectedCustomerId(null);
    } catch (cause) {
      setActionError(cause instanceof ApiError ? cause.message : "The customer could not be deactivated.");
    } finally {
      setBusy(false);
    }
  }

  const loading = customersQuery.isPending || productsQuery.isPending || quotationsQuery.isPending || ordersQuery.isPending;
  const loadError = customersQuery.error || productsQuery.error || quotationsQuery.error || ordersQuery.error;

  return (
    <>
      <PageHeader
        title="Sales"
        description="Create quotations, convert accepted work into orders, and manage customer records."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Sales" }]}
        actions={(
          <>
            <Button variant="outline" onClick={() => { setEditingCustomer(null); setCustomerFormOpen(true); }}>
              <UserRound aria-hidden /> Add customer
            </Button>
            <Button onClick={() => { setEditingQuotation(null); setQuotationFormOpen(true); }}>
              <Plus aria-hidden /> New quotation
            </Button>
          </>
        )}
      />

      {loadError ? (
        <Alert tone="danger" title="Sales data could not be loaded" className="mb-5">
          {loadError instanceof ApiError ? loadError.message : "Check your connection and try again."}
        </Alert>
      ) : null}

      <Tabs value={tab} onValueChange={(value) => setTab(value as SalesTab)}>
        <TabsList aria-label="Sales records">
          <TabsTrigger value="quotations"><FileText aria-hidden /> Quotations <span className="text-xs text-muted-foreground">{quotations.length}</span></TabsTrigger>
          <TabsTrigger value="orders"><ArrowRightLeft aria-hidden /> Sales orders <span className="text-xs text-muted-foreground">{orders.length}</span></TabsTrigger>
          <TabsTrigger value="customers"><UserRound aria-hidden /> Customers <span className="text-xs text-muted-foreground">{customers.length}</span></TabsTrigger>
        </TabsList>

        <TabsContent value="quotations">
          <DataTable
            label="Quotations"
            columns={quotationColumns}
            data={enrichedQuotations}
            isLoading={loading}
            error={quotationsQuery.error}
            onRetry={() => { void quotationsQuery.refetch(); }}
            isRetrying={quotationsQuery.isRefetching}
            searchPlaceholder="Search quotations…"
            filters={[{ columnId: "status", label: "Status", options: ["draft", "sent", "accepted", "rejected", "expired"].map((value) => ({ label: value, value })) }]}
            onRowClick={(quotation) => { setActionError(""); setSelectedQuotationId(quotation.id); }}
            getRowLabel={(quotation) => quotation.quote_number}
            emptyState={<EmptyState icon={FileText} title="No quotations yet" description="Create a quotation for an active customer to start a sales conversation." action={<Button onClick={() => { setEditingQuotation(null); setQuotationFormOpen(true); }}><Plus aria-hidden /> New quotation</Button>} />}
          />
        </TabsContent>

        <TabsContent value="orders">
          <DataTable
            label="Sales orders"
            columns={orderColumns}
            data={enrichedOrders}
            isLoading={loading}
            error={ordersQuery.error}
            onRetry={() => { void ordersQuery.refetch(); }}
            isRetrying={ordersQuery.isRefetching}
            searchPlaceholder="Search sales orders…"
            filters={[{ columnId: "status", label: "Status", options: ["pending", "confirmed", "completed", "cancelled"].map((value) => ({ label: value, value })) }]}
            onRowClick={(order) => { setActionError(""); setSelectedOrderId(order.id); }}
            getRowLabel={(order) => order.order_number}
            emptyState={<EmptyState icon={ArrowRightLeft} title="No sales orders yet" description="Accept a quotation, then convert it to create a sales order." action={<Button variant="outline" onClick={() => setTab("quotations")}>View quotations</Button>} />}
          />
        </TabsContent>

        <TabsContent value="customers">
          <DataTable
            label="Customer records"
            columns={customerColumns}
            data={customers}
            isLoading={loading}
            error={customersQuery.error}
            onRetry={() => { void customersQuery.refetch(); }}
            isRetrying={customersQuery.isRefetching}
            searchPlaceholder="Search customers…"
            filters={[{ columnId: "is_active", label: "Status", options: [{ label: "Active", value: "true" }, { label: "Inactive", value: "false" }] }]}
            onRowClick={(customer) => { setActionError(""); setSelectedCustomerId(customer.id); }}
            getRowLabel={(customer) => customer.name}
            emptyState={<EmptyState icon={UserRound} title="No customers yet" description="Add a customer before creating a quotation." action={<Button onClick={() => { setEditingCustomer(null); setCustomerFormOpen(true); }}><Plus aria-hidden /> Add customer</Button>} />}
          />
        </TabsContent>
      </Tabs>

      <QuotationFormDialog
        key={quotationFormOpen ? `quotation-open-${editingQuotation?.id ?? "new"}` : "quotation-closed"}
        open={quotationFormOpen}
        quotation={editingQuotation}
        customers={customers}
        products={productsQuery.data ?? []}
        onOpenChange={(open) => (open ? setQuotationFormOpen(true) : closeQuotationForm())}
        onSaved={(quotation) => {
          void quotationsQuery.refetch();
          void queryClient.invalidateQueries({ queryKey: ["sales", "quotation", quotation.id] });
          toast.success(editingQuotation ? "Quotation updated" : "Quotation created", { description: quotation.quote_number });
          closeQuotationForm();
        }}
      />
      <CustomerFormDialog
        key={customerFormOpen ? `customer-open-${editingCustomer?.id ?? "new"}` : "customer-closed"}
        open={customerFormOpen}
        customer={editingCustomer}
        onOpenChange={(open) => (open ? setCustomerFormOpen(true) : closeCustomerForm())}
        onSaved={(customer) => {
          void customersQuery.refetch();
          void queryClient.invalidateQueries({ queryKey: ["sales", "customer", customer.id] });
          toast.success(editingCustomer ? "Customer updated" : "Customer added", { description: customer.name });
          if (selectedCustomerId === customer.id) setSelectedCustomerId(customer.id);
          closeCustomerForm();
        }}
      />

      <DetailPanel
        open={selectedQuotation !== null}
        onOpenChange={(open) => (open ? undefined : setSelectedQuotationId(null))}
        title={selectedQuotation?.quote_number ?? "Quotation"}
        description={selectedQuotation ? customerNames.get(selectedQuotation.customer_id) ?? "Customer record" : undefined}
        meta={selectedQuotation ? <StatusBadge status={selectedQuotation.status} /> : null}
        footer={selectedQuotation ? (
          <QuotationActions
            quotation={selectedQuotation}
            alreadyConverted={Boolean(existingOrder)}
            busy={busy}
            onEdit={() => { setEditingQuotation(selectedQuotation); setQuotationFormOpen(true); }}
            onStatus={(status) => void updateQuotationStatus(selectedQuotation, status)}
            onConvert={() => void convertQuotation(selectedQuotation)}
          />
        ) : null}
      >
        {selectedQuotation ? (
          <>
            {selectedQuotationQuery.isPending ? <p className="mb-3 text-sm text-muted-foreground">Loading quotation…</p> : null}
            {selectedQuotationQuery.error ? <Alert tone="danger" className="mb-4">{selectedQuotationQuery.error instanceof ApiError ? selectedQuotationQuery.error.message : "Quotation details could not be loaded."}</Alert> : null}
            {actionError ? <Alert tone="danger" className="mb-4">{actionError}</Alert> : null}
            <DetailList items={[
              { label: "Customer", value: customerNames.get(selectedQuotation.customer_id) ?? selectedQuotation.customer_id },
              { label: "Valid until", value: selectedQuotation.valid_until ? formatDate(selectedQuotation.valid_until) : "No expiry date" },
              { label: "Created", value: formatDate(selectedQuotation.created_at) },
              { label: "Total", value: formatCurrency(Number(selectedQuotation.total_amount)) },
              ...(existingOrder ? [{ label: "Sales order", value: existingOrder.order_number }] : []),
              { label: "Notes", value: selectedQuotation.notes || "—" },
            ]} />
            <LineList lines={selectedQuotation.lines} products={productsQuery.data ?? []} />
          </>
        ) : null}
      </DetailPanel>

      <DetailPanel
        open={selectedOrder !== null}
        onOpenChange={(open) => (open ? undefined : setSelectedOrderId(null))}
        title={selectedOrder?.order_number ?? "Sales order"}
        description={selectedOrder ? customerNames.get(selectedOrder.customer_id) ?? "Customer record" : undefined}
        meta={selectedOrder ? <StatusBadge status={selectedOrder.status} /> : null}
        footer={selectedOrder ? <OrderActions order={selectedOrder} busy={busy} onStatus={(status) => void updateOrderStatus(selectedOrder, status)} /> : null}
      >
        {selectedOrder ? (
          <>
            {selectedOrderQuery.isPending ? <p className="mb-3 text-sm text-muted-foreground">Loading sales order…</p> : null}
            {selectedOrderQuery.error ? <Alert tone="danger" className="mb-4">{selectedOrderQuery.error instanceof ApiError ? selectedOrderQuery.error.message : "Sales order details could not be loaded."}</Alert> : null}
            {actionError ? <Alert tone="danger" className="mb-4">{actionError}</Alert> : null}
            <DetailList items={[
              { label: "Customer", value: customerNames.get(selectedOrder.customer_id) ?? selectedOrder.customer_id },
              { label: "Quotation", value: quotations.find((quote) => quote.id === selectedOrder.quotation_id)?.quote_number ?? selectedOrder.quotation_id },
              { label: "Created", value: formatDate(selectedOrder.created_at) },
              { label: "Total", value: formatCurrency(Number(selectedOrder.total_amount)) },
            ]} />
            <LineList lines={selectedOrder.lines} products={productsQuery.data ?? []} />
          </>
        ) : null}
      </DetailPanel>

      <DetailPanel
        open={selectedCustomer !== null}
        onOpenChange={(open) => (open ? undefined : setSelectedCustomerId(null))}
        title={selectedCustomer?.name ?? "Customer"}
        description={selectedCustomer?.contact_person ?? "Customer record"}
        meta={selectedCustomer ? <StatusBadge status={selectedCustomer.is_active ? "Active" : "Inactive"} /> : null}
        footer={selectedCustomer ? (
          <>
            {selectedCustomer.is_active ? (
              <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirmCustomerDeactivate(true)}>Deactivate</Button>
            ) : null}
            <Button variant="outline" onClick={() => { setEditingCustomer(selectedCustomer); setCustomerFormOpen(true); }}>Edit</Button>
            <Button onClick={() => setSelectedCustomerId(null)}>Done</Button>
          </>
        ) : null}
      >
        {selectedCustomer ? (
          <>
            {selectedCustomerQuery.isPending ? <p className="mb-3 text-sm text-muted-foreground">Loading customer…</p> : null}
            {selectedCustomerQuery.error ? <Alert tone="danger" className="mb-4">{selectedCustomerQuery.error instanceof ApiError ? selectedCustomerQuery.error.message : "Customer details could not be loaded."}</Alert> : null}
            {actionError ? <Alert tone="danger" className="mb-4">{actionError}</Alert> : null}
            <DetailList items={[
              { label: "Contact", value: selectedCustomer.contact_person || "—" },
              { label: "Email", value: selectedCustomer.email || "—" },
              { label: "Phone", value: selectedCustomer.phone || "—" },
              { label: "Billing", value: selectedCustomer.billing_address || "—" },
              { label: "Shipping", value: selectedCustomer.shipping_address || "—" },
              { label: "Tax ID", value: selectedCustomer.tax_id || "—" },
              { label: "Registration no.", value: selectedCustomer.registration_number || "—" },
              { label: "Notes", value: selectedCustomer.notes || "—" },
            ]} />
          </>
        ) : null}
      </DetailPanel>

      <ConfirmDialog
        open={confirmCustomerDeactivate}
        onOpenChange={setConfirmCustomerDeactivate}
        title="Deactivate this customer?"
        description={`${selectedCustomer?.name ?? "This customer"} will no longer be available for new quotations. Existing sales records will remain.`}
        confirmLabel="Deactivate customer"
        destructive
        onConfirm={deactivateCustomer}
      />
    </>
  );
}

function QuotationActions({
  quotation,
  alreadyConverted,
  busy,
  onEdit,
  onStatus,
  onConvert,
}: {
  quotation: Quotation;
  alreadyConverted: boolean;
  busy: boolean;
  onEdit: () => void;
  onStatus: (status: string) => void;
  onConvert: () => void;
}) {
  return (
    <>
      {quotation.status === "draft" ? <>
        <Button variant="outline" onClick={onEdit}>Edit draft</Button>
        <Button disabled={busy} onClick={() => onStatus("sent")}>Mark sent</Button>
      </> : null}
      {quotation.status === "sent" ? <>
        <Button variant="outline" disabled={busy} onClick={() => onStatus("rejected")}><X aria-hidden /> Reject</Button>
        <Button variant="outline" disabled={busy} onClick={() => onStatus("expired")}>Expire</Button>
        <Button disabled={busy} onClick={() => onStatus("accepted")}><Check aria-hidden /> Accept</Button>
      </> : null}
      {quotation.status === "accepted" && !alreadyConverted ? <Button loading={busy} onClick={onConvert}>Convert to order</Button> : null}
    </>
  );
}

function OrderActions({ order, busy, onStatus }: { order: SalesOrder; busy: boolean; onStatus: (status: string) => void }) {
  return (
    <>
      {order.status === "pending" ? <Button disabled={busy} onClick={() => onStatus("confirmed")}>Confirm order</Button> : null}
      {order.status === "confirmed" ? <Button loading={busy} onClick={() => onStatus("completed")}>Fulfil order</Button> : null}
      {order.status === "pending" || order.status === "confirmed" ? (
        <Button variant="outline" disabled={busy} className="text-danger hover:bg-danger-soft" onClick={() => onStatus("cancelled")}>Cancel</Button>
      ) : null}
      {order.status === "completed" ? <span className="text-xs text-muted-foreground">Inventory was deducted at fulfilment.</span> : null}
    </>
  );
}

function LineList({ lines, products }: { lines: Quotation["lines"]; products: { id: string; name: string; sku: string }[] }) {
  const names = new Map(products.map((product) => [product.id, `${product.sku} · ${product.name}`]));
  return (
    <section className="mt-6" aria-label="Document line items">
      <h3 className="mb-2 text-sm font-semibold">Line items</h3>
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="w-full min-w-[30rem] text-left text-sm">
          <thead className="bg-muted text-xs uppercase text-muted-foreground">
            <tr><th className="px-3 py-2">Product</th><th className="px-3 py-2 text-right">Qty</th><th className="px-3 py-2 text-right">Unit price</th><th className="px-3 py-2 text-right">Total</th></tr>
          </thead>
          <tbody className="divide-y divide-border">
            {lines.map((line) => (
              <tr key={`${line.line_number}-${line.product_id}`}>
                <td className="px-3 py-2">{names.get(line.product_id) ?? line.product_id}</td>
                <td className="px-3 py-2 text-right tabular-nums">{line.quantity}</td>
                <td className="px-3 py-2 text-right tabular-nums">{formatCurrency(Number(line.unit_price))}</td>
                <td className="px-3 py-2 text-right font-medium tabular-nums">{formatCurrency(Number(line.line_total))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
