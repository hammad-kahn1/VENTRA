"use client";

import { ClipboardList, Download, PackageOpen, Plus, Receipt, Truck } from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { DetailList, DetailPanel } from "@/components/shared/detail-panel";
import { DocumentLines } from "@/components/shared/document-lines";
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
import {
  keys,
  useGoodsReceipts,
  useInvalidate,
  useProducts,
  usePurchaseOrders,
  useSupplierBills,
  useSuppliers,
} from "@/lib/api/resources";
import type { GoodsReceipt, Product, PurchaseOrder, PurchaseOrderLine, Supplier } from "@/lib/api/types";
import {
  downloadCsv,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatMoney,
  formatQuantity,
  humanize,
  sumMoney,
} from "@/lib/utils";
import { BillFormDialog } from "@/modules/accounting/components/bill-form-dialog";

import { PurchaseOrderFormDialog } from "./purchase-order-form-dialog";
import { ReceiveGoodsDialog } from "./receive-goods-dialog";
import { SupplierFormDialog } from "./supplier-form-dialog";

type OrderRow = PurchaseOrder & { supplier_name: string };
type ReceiptRow = GoodsReceipt & { order_number: string; supplier_name: string; total_quantity: number };

const orderHelper = dataTableColumnHelper<OrderRow>();
const receiptHelper = dataTableColumnHelper<ReceiptRow>();
const supplierHelper = dataTableColumnHelper<Supplier>();

const orderColumns = orderHelper.columns([
  orderHelper.accessor("order_number", { header: "PO", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  orderHelper.accessor("supplier_name", { header: "Supplier" }),
  orderHelper.accessor("status", { header: "Status", cell: (info) => <StatusBadge status={humanize(info.getValue())} />, filterFn: "equalsString" }),
  orderHelper.accessor("order_date", { header: "Ordered", cell: (info) => formatDate(info.getValue(), "short") }),
  orderHelper.accessor("expected_date", { header: "Expected", cell: (info) => (info.getValue() ? formatDate(info.getValue() as string, "short") : "—") }),
  orderHelper.accessor((row) => Number(row.total_amount), { id: "total", header: "Total", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
]);

const receiptColumns = receiptHelper.columns([
  receiptHelper.accessor("receipt_number", { header: "Receipt", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  receiptHelper.accessor("order_number", { header: "PO" }),
  receiptHelper.accessor("supplier_name", { header: "Supplier" }),
  receiptHelper.accessor("received_at", { header: "Received", cell: (info) => formatDateTime(info.getValue()) }),
  receiptHelper.accessor("reference", { header: "Reference", cell: (info) => info.getValue() || "—" }),
  receiptHelper.accessor("total_quantity", { header: "Units", cell: (info) => formatQuantity(info.getValue()), meta: { align: "right" } }),
]);

const supplierColumns = supplierHelper.columns([
  supplierHelper.accessor("name", { header: "Supplier", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  supplierHelper.accessor("contact_person", { header: "Contact", cell: (info) => info.getValue() || "—" }),
  supplierHelper.accessor("email", { header: "Email", cell: (info) => info.getValue() || "—" }),
  supplierHelper.accessor("phone", { header: "Phone", cell: (info) => info.getValue() || "—" }),
  supplierHelper.accessor((row) => (row.is_active ? "true" : "false"), {
    id: "is_active",
    header: "Status",
    cell: (info) => <StatusBadge status={info.getValue() === "true" ? "Active" : "Inactive"} />,
    filterFn: "equalsString",
  }),
]);

const PO_STATUSES = ["draft", "submitted", "approved", "partially_received", "received", "cancelled"];
type PurchasesTab = "orders" | "receipts" | "suppliers";

export function PurchasesView() {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const defaultTab: PurchasesTab = can("purchase_orders:read") ? "orders" : can("goods_receipts:read") ? "receipts" : "suppliers";
  const [tab, setTab] = useState<PurchasesTab>(defaultTab);
  const [orderForm, setOrderForm] = useState<{ open: boolean; order: PurchaseOrder | null }>({ open: false, order: null });
  const [supplierForm, setSupplierForm] = useState<{ open: boolean; supplier: Supplier | null }>({ open: false, supplier: null });
  const [selectedOrderId, setSelectedOrderId] = useState<string | null>(null);
  const [selectedReceiptId, setSelectedReceiptId] = useState<string | null>(null);
  const [selectedSupplierId, setSelectedSupplierId] = useState<string | null>(null);

  const suppliersQuery = useSuppliers();
  const ordersQuery = usePurchaseOrders();
  const receiptsQuery = useGoodsReceipts();
  const productsQuery = useProducts();

  const supplierNames = useMemo(() => new Map((suppliersQuery.data ?? []).map((row) => [row.id, row.name])), [suppliersQuery.data]);
  const orders = useMemo<OrderRow[]>(
    () => (ordersQuery.data ?? []).map((row) => ({ ...row, supplier_name: supplierNames.get(row.supplier_id) ?? "Supplier" })),
    [ordersQuery.data, supplierNames],
  );
  const orderById = useMemo(() => new Map(orders.map((row) => [row.id, row])), [orders]);
  const receipts = useMemo<ReceiptRow[]>(
    () =>
      (receiptsQuery.data ?? []).map((row) => {
        const order = orderById.get(row.purchase_order_id);
        return {
          ...row,
          order_number: order?.order_number ?? "—",
          supplier_name: order?.supplier_name ?? "—",
          total_quantity: row.lines.reduce((sum, line) => sum + Number(line.quantity), 0),
        };
      }),
    [receiptsQuery.data, orderById],
  );

  const awaitingApproval = orders.filter((row) => row.status === "submitted");
  const awaitingReceipt = orders.filter((row) => row.status === "approved" || row.status === "partially_received");
  const openValue = sumMoney(orders.filter((row) => !["received", "cancelled"].includes(row.status)).map((row) => row.total_amount));

  return (
    <>
      <PageHeader
        title="Purchasing"
        description="Order from suppliers, approve purchases, receive goods into stock and hand receipts to accounts payable."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Purchasing" }]}
        actions={
          <>
            {can("suppliers:create") ? (
              <Button variant="outline" onClick={() => setSupplierForm({ open: true, supplier: null })}><Truck aria-hidden /> Add supplier</Button>
            ) : null}
            {can("purchase_orders:create") ? (
              <Button onClick={() => setOrderForm({ open: true, order: null })}><Plus aria-hidden /> New purchase order</Button>
            ) : null}
          </>
        }
      />
      <RequirePermission any={["suppliers:read", "purchase_orders:read", "goods_receipts:read"]}>
        {can("purchase_orders:read") ? (
          <div className="mb-6 grid gap-4 sm:grid-cols-3">
            <StatCard label="Awaiting approval" value={String(awaitingApproval.length)} icon={ClipboardList} />
            <StatCard label="Awaiting delivery" value={String(awaitingReceipt.length)} icon={PackageOpen} />
            <StatCard label="Open order value" value={formatCurrency(openValue)} icon={Receipt} />
          </div>
        ) : null}
        <Tabs value={tab} onValueChange={(value) => setTab(value as PurchasesTab)}>
          <TabsList aria-label="Purchasing records">
            {can("purchase_orders:read") ? <TabsTrigger value="orders">Purchase orders <span className="text-xs text-muted-foreground">{orders.length}</span></TabsTrigger> : null}
            {can("goods_receipts:read") ? <TabsTrigger value="receipts">Goods receipts <span className="text-xs text-muted-foreground">{receipts.length}</span></TabsTrigger> : null}
            {can("suppliers:read") ? <TabsTrigger value="suppliers">Suppliers <span className="text-xs text-muted-foreground">{suppliersQuery.data?.length ?? 0}</span></TabsTrigger> : null}
          </TabsList>
          <TabsContent value="orders">
            <DataTable
              label="Purchase orders"
              columns={orderColumns}
              data={orders}
              isLoading={ordersQuery.isPending}
              error={ordersQuery.error}
              onRetry={() => void ordersQuery.refetch()}
              searchPlaceholder="Search POs or suppliers…"
              filters={[{ columnId: "status", label: "Status", options: PO_STATUSES.map((value) => ({ value, label: humanize(value) })) }]}
              initialSorting={[{ id: "order_date", desc: true }]}
              onRowClick={(row) => setSelectedOrderId(row.id)}
              getRowLabel={(row) => row.order_number}
              toolbarActions={
                <Button variant="outline" size="sm" disabled={!orders.length} onClick={() => downloadCsv("purchase-orders", [
                  { header: "PO", value: (row: OrderRow) => row.order_number },
                  { header: "Supplier", value: (row) => row.supplier_name },
                  { header: "Status", value: (row) => humanize(row.status) },
                  { header: "Order date", value: (row) => row.order_date },
                  { header: "Expected", value: (row) => row.expected_date },
                  { header: "Total", value: (row) => row.total_amount },
                ], orders)}><Download aria-hidden /> Export</Button>
              }
              emptyState={<EmptyState icon={ClipboardList} title="No purchase orders yet" description="Create a purchase order to buy stock from a supplier." />}
            />
          </TabsContent>
          <TabsContent value="receipts">
            <DataTable
              label="Goods receipts"
              columns={receiptColumns}
              data={receipts}
              isLoading={receiptsQuery.isPending}
              error={receiptsQuery.error}
              onRetry={() => void receiptsQuery.refetch()}
              searchPlaceholder="Search receipts, POs or references…"
              initialSorting={[{ id: "received_at", desc: true }]}
              onRowClick={(row) => setSelectedReceiptId(row.id)}
              getRowLabel={(row) => row.receipt_number}
              emptyState={<EmptyState icon={PackageOpen} title="No goods received yet" description="Receipts appear when goods are received against an approved purchase order." />}
            />
          </TabsContent>
          <TabsContent value="suppliers">
            <DataTable
              label="Suppliers"
              columns={supplierColumns}
              data={suppliersQuery.data}
              isLoading={suppliersQuery.isPending}
              error={suppliersQuery.error}
              onRetry={() => void suppliersQuery.refetch()}
              searchPlaceholder="Search suppliers…"
              filters={[{ columnId: "is_active", label: "Status", options: [{ label: "Active", value: "true" }, { label: "Inactive", value: "false" }] }]}
              initialSorting={[{ id: "name", desc: false }]}
              onRowClick={(row) => setSelectedSupplierId(row.id)}
              getRowLabel={(row) => row.name}
              emptyState={<EmptyState icon={Truck} title="No suppliers yet" description="Add the companies you buy from." />}
            />
          </TabsContent>
        </Tabs>
      </RequirePermission>

      <PurchaseOrderFormDialog
        key={orderForm.open ? `po-${orderForm.order?.id ?? "new"}` : "po-closed"}
        open={orderForm.open}
        order={orderForm.order}
        suppliers={suppliersQuery.data ?? []}
        products={productsQuery.data ?? []}
        onOpenChange={(open) => setOrderForm((current) => ({ ...current, open }))}
        onSaved={(order) => {
          void invalidate(keys.purchaseOrders);
          toast.success(orderForm.order ? "Purchase order saved" : "Draft purchase order created", { description: order.order_number });
          setOrderForm({ open: false, order: null });
          setSelectedOrderId(order.id);
        }}
      />
      <SupplierFormDialog
        key={supplierForm.open ? `supplier-${supplierForm.supplier?.id ?? "new"}` : "supplier-closed"}
        open={supplierForm.open}
        supplier={supplierForm.supplier}
        onOpenChange={(open) => setSupplierForm((current) => ({ ...current, open }))}
        onSaved={(supplier) => {
          void invalidate(keys.suppliers);
          toast.success(supplierForm.supplier ? "Supplier updated" : "Supplier added", { description: supplier.name });
          setSupplierForm({ open: false, supplier: null });
        }}
      />
      <OrderDetail
        order={orders.find((row) => row.id === selectedOrderId) ?? null}
        receipts={receipts.filter((row) => row.purchase_order_id === selectedOrderId)}
        products={productsQuery.data ?? []}
        onClose={() => setSelectedOrderId(null)}
        onEdit={(order) => setOrderForm({ open: true, order })}
      />
      <ReceiptDetail
        receipt={receipts.find((row) => row.id === selectedReceiptId) ?? null}
        order={orderById.get(receipts.find((row) => row.id === selectedReceiptId)?.purchase_order_id ?? "") ?? null}
        products={productsQuery.data ?? []}
        onClose={() => setSelectedReceiptId(null)}
      />
      <SupplierDetail
        supplier={suppliersQuery.data?.find((row) => row.id === selectedSupplierId) ?? null}
        orders={orders.filter((row) => row.supplier_id === selectedSupplierId)}
        onClose={() => setSelectedSupplierId(null)}
        onEdit={(supplier) => setSupplierForm({ open: true, supplier })}
      />
    </>
  );
}

function OrderDetail({
  order,
  receipts,
  products,
  onClose,
  onEdit,
}: {
  order: OrderRow | null;
  receipts: ReceiptRow[];
  products: Product[];
  onClose: () => void;
  onEdit: (order: PurchaseOrder) => void;
}) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [receiving, setReceiving] = useState(false);
  const [billing, setBilling] = useState(false);
  const suppliers = useSuppliers();
  const allOrders = usePurchaseOrders();
  const allReceipts = useGoodsReceipts();
  const bills = useSupplierBills();
  const names = new Map(products.map((row) => [row.id, `${row.sku} · ${row.name}`]));
  const linkedBills = (bills.data ?? []).filter((row) => row.purchase_order_id === order?.id && row.status !== "cancelled");

  async function transition(action: "submit" | "approve" | "cancel") {
    if (!order) return;
    const labels = { submit: "Submitted for approval", approve: "Purchase order approved", cancel: "Purchase order cancelled" };
    const ok = await run(() => apiFetch(`purchase-orders/${order.id}/${action}`, { method: "POST" }), {
      success: labels[action],
      description: order.order_number,
      error: `The purchase order could not be ${action === "submit" ? "submitted" : action === "approve" ? "approved" : "cancelled"}`,
    });
    if (ok) await invalidate(keys.purchaseOrders, keys.dashboard);
    if (!ok && action === "cancel") throw new Error("not cancelled");
  }

  const receivable = order && (order.status === "approved" || order.status === "partially_received");

  return (
    <>
      <DetailPanel
        open={order !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={order?.order_number ?? "Purchase order"}
        description={order?.supplier_name}
        meta={order ? <StatusBadge status={humanize(order.status)} /> : null}
        footer={
          order ? (
            <>
              {["draft", "submitted", "approved"].includes(order.status) && can("purchase_orders:cancel") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirmCancel(true)}>Cancel PO</Button>
              ) : null}
              {order.status === "draft" && can("purchase_orders:update") ? <Button variant="outline" onClick={() => onEdit(order)}>Edit draft</Button> : null}
              {order.status === "draft" && can("purchase_orders:submit") ? <Button disabled={busy} onClick={() => void transition("submit")}>Submit for approval</Button> : null}
              {order.status === "submitted" && can("purchase_orders:approve") ? <Button disabled={busy} onClick={() => void transition("approve")}>Approve</Button> : null}
              {receivable && can("goods_receipts:create") ? <Button onClick={() => setReceiving(true)}><PackageOpen aria-hidden /> Receive goods</Button> : null}
              {order.status !== "draft" && order.status !== "cancelled" && can("supplier_bills:create") ? (
                <Button variant="outline" onClick={() => setBilling(true)}><Receipt aria-hidden /> Record bill</Button>
              ) : null}
            </>
          ) : null
        }
      >
        {order ? (
          <>
            <DetailList items={[
              { label: "Supplier", value: order.supplier_name },
              { label: "Order date", value: formatDate(order.order_date) },
              { label: "Expected", value: order.expected_date ? formatDate(order.expected_date) : "—" },
              { label: "Total", value: formatMoney(order.total_amount) },
              ...(order.submitted_at ? [{ label: "Submitted", value: formatDateTime(order.submitted_at) }] : []),
              ...(order.approved_at ? [{ label: "Approved", value: formatDateTime(order.approved_at) }] : []),
              ...(order.cancelled_at ? [{ label: "Cancelled", value: formatDateTime(order.cancelled_at) }] : []),
              ...(can("supplier_bills:read") ? [{ label: "Bills", value: linkedBills.length ? linkedBills.map((row) => `${row.bill_number} (${humanize(row.status)})`).join(", ") : "None yet" }] : []),
              { label: "Notes", value: <span className="whitespace-pre-line">{order.notes || "—"}</span> },
            ]} />
            <DocumentLines
              rows={order.lines}
              rowKey={(line) => line.id}
              columns={[
                { header: "Product", cell: (line: PurchaseOrderLine) => names.get(line.product_id) ?? "Product" },
                { header: "Ordered", cell: (line) => formatQuantity(line.quantity_ordered), align: "right" },
                { header: "Received", cell: (line) => formatQuantity(line.quantity_received), align: "right" },
                { header: "Unit cost", cell: (line) => formatMoney(line.unit_cost), align: "right" },
                { header: "Total", cell: (line) => <span className="font-medium">{formatMoney(line.line_total)}</span>, align: "right" },
              ]}
            />
            {receipts.length ? (
              <section className="mt-6">
                <h3 className="mb-2 text-sm font-semibold">Receipts</h3>
                <ul className="divide-y divide-border rounded-lg border border-border text-sm">
                  {receipts.map((row) => (
                    <li key={row.id} className="flex justify-between gap-3 px-3 py-2">
                      <span className="font-medium">{row.receipt_number}</span>
                      <span className="text-muted-foreground">{formatDateTime(row.received_at)} · {formatQuantity(row.total_quantity)} units</span>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
          </>
        ) : null}
      </DetailPanel>
      <ConfirmDialog
        open={confirmCancel}
        onOpenChange={setConfirmCancel}
        title={`Cancel ${order?.order_number ?? "this purchase order"}?`}
        description="The supplier order is closed and cannot be received. This cannot be undone."
        confirmLabel="Cancel purchase order"
        destructive
        onConfirm={() => transition("cancel")}
      />
      {order && receiving ? (
        <ReceiveGoodsDialog
          open={receiving}
          order={order}
          products={products}
          onOpenChange={setReceiving}
          onReceived={(receipt) => {
            void invalidate(keys.purchaseOrders, keys.goodsReceipts, keys.balances, keys.transactions, keys.dashboard, keys.reports);
            toast.success("Goods received into stock", { description: receipt.receipt_number });
            setReceiving(false);
          }}
        />
      ) : null}
      {order && billing ? (
        <BillFormDialog
          open={billing}
          suppliers={suppliers.data ?? []}
          purchaseOrders={allOrders.data ?? []}
          receipts={allReceipts.data ?? []}
          products={products}
          initialPurchaseOrderId={order.id}
          onOpenChange={setBilling}
          onSaved={(bill) => {
            void invalidate(keys.supplierBills);
            toast.success("Draft bill recorded", { description: `${bill.bill_number} — issue it from Accounting.` });
            setBilling(false);
          }}
        />
      ) : null}
    </>
  );
}

function ReceiptDetail({ receipt, order, products, onClose }: { receipt: ReceiptRow | null; order: PurchaseOrder | null; products: Product[]; onClose: () => void }) {
  const names = new Map(products.map((row) => [row.id, `${row.sku} · ${row.name}`]));
  const orderLines = new Map((order?.lines ?? []).map((line) => [line.id, line]));
  return (
    <DetailPanel
      open={receipt !== null}
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={receipt?.receipt_number ?? "Goods receipt"}
      description={receipt ? `${receipt.order_number} · ${receipt.supplier_name}` : undefined}
    >
      {receipt ? (
        <>
          <DetailList items={[
            { label: "Received", value: formatDateTime(receipt.received_at) },
            { label: "Reference", value: receipt.reference || "—" },
            { label: "Notes", value: <span className="whitespace-pre-line">{receipt.notes || "—"}</span> },
          ]} />
          <DocumentLines
            rows={receipt.lines}
            rowKey={(line) => line.id}
            columns={[
              { header: "Product", cell: (line: GoodsReceipt["lines"][number]) => names.get(orderLines.get(line.purchase_order_line_id)?.product_id ?? "") ?? "Product" },
              { header: "Quantity", cell: (line) => formatQuantity(line.quantity), align: "right" },
            ]}
          />
        </>
      ) : null}
    </DetailPanel>
  );
}

function SupplierDetail({ supplier, orders, onClose, onEdit }: { supplier: Supplier | null; orders: OrderRow[]; onClose: () => void; onEdit: (supplier: Supplier) => void }) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [confirm, setConfirm] = useState(false);

  async function deactivate() {
    if (!supplier) return;
    const ok = await run(() => apiFetch(`suppliers/${supplier.id}/deactivate`, { method: "PATCH" }), {
      success: "Supplier deactivated",
      description: supplier.name,
      error: "The supplier could not be deactivated",
    });
    if (!ok) throw new Error("not deactivated");
    await invalidate(keys.suppliers);
  }

  return (
    <>
      <DetailPanel
        open={supplier !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={supplier?.name ?? "Supplier"}
        description={supplier?.contact_person ?? "Supplier record"}
        meta={supplier ? <StatusBadge status={supplier.is_active ? "Active" : "Inactive"} /> : null}
        footer={
          supplier ? (
            <>
              {supplier.is_active && can("suppliers:deactivate") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirm(true)}>Deactivate</Button>
              ) : null}
              {can("suppliers:update") ? <Button variant="outline" onClick={() => onEdit(supplier)}>Edit</Button> : null}
            </>
          ) : null
        }
      >
        {supplier ? (
          <>
            <DetailList items={[
              { label: "Contact", value: supplier.contact_person || "—" },
              { label: "Email", value: supplier.email || "—" },
              { label: "Phone", value: supplier.phone || "—" },
              { label: "Address", value: <span className="whitespace-pre-line">{supplier.address || "—"}</span> },
              { label: "Tax ID", value: supplier.tax_id || "—" },
              { label: "Registration no.", value: supplier.registration_number || "—" },
              { label: "Notes", value: <span className="whitespace-pre-line">{supplier.notes || "—"}</span> },
            ]} />
            {can("purchase_orders:read") ? (
              <section className="mt-6">
                <h3 className="mb-2 text-sm font-semibold">Purchase orders ({orders.length})</h3>
                {orders.length === 0 ? <p className="text-sm text-muted-foreground">No purchase orders.</p> : (
                  <ul className="divide-y divide-border rounded-lg border border-border text-sm">
                    {orders.slice(0, 20).map((row) => (
                      <li key={row.id} className="flex items-center justify-between gap-3 px-3 py-2">
                        <span className="font-medium">{row.order_number}</span>
                        <span className="flex items-center gap-3"><StatusBadge status={humanize(row.status)} /><span className="tabular-nums">{formatMoney(row.total_amount)}</span></span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ) : null}
          </>
        ) : null}
      </DetailPanel>
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title="Deactivate this supplier?"
        description={`${supplier?.name ?? "This supplier"} can no longer be used on new purchase orders. History is kept.`}
        confirmLabel="Deactivate supplier"
        destructive
        onConfirm={deactivate}
      />
    </>
  );
}
