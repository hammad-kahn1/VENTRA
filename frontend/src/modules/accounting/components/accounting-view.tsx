"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Banknote, Download, FileText, HandCoins, Plus, Receipt, Wallet } from "lucide-react";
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
  useCustomers,
  useGoodsReceipts,
  useInvalidate,
  useInvoices,
  usePayments,
  useProducts,
  usePurchaseOrders,
  useSalesOrders,
  useSupplierBills,
  useSupplierPayments,
  useSuppliers,
} from "@/lib/api/resources";
import type { DocumentStatus, Invoice, InvoiceLine, Payment, SupplierBill, SupplierBillLine, SupplierPayment } from "@/lib/api/types";
import {
  addDaysIso,
  downloadCsv,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatMoney,
  formatQuantity,
  humanize,
  sumMoney,
  todayIso,
} from "@/lib/utils";

import { BillFormDialog } from "./bill-form-dialog";
import { PaymentDialog } from "./payment-dialog";

type InvoiceRow = Invoice & { customer_name: string; order_number: string; overdue: boolean };
type BillRow = SupplierBill & { supplier_name: string; overdue: boolean };
type PaymentRow = Payment & { document_number: string; party: string };
type SupplierPaymentRow = SupplierPayment & { document_number: string; party: string };

const OPEN_STATUSES: DocumentStatus[] = ["issued", "partially_paid"];
const DOCUMENT_STATUSES: DocumentStatus[] = ["draft", "issued", "partially_paid", "paid", "cancelled"];

function isOverdue(row: { status: DocumentStatus; due_date: string }) {
  return OPEN_STATUSES.includes(row.status) && row.due_date < todayIso();
}

function statusLabel(row: { status: DocumentStatus; overdue: boolean }) {
  return row.overdue ? "Overdue" : humanize(row.status);
}

const invoiceHelper = dataTableColumnHelper<InvoiceRow>();
const billHelper = dataTableColumnHelper<BillRow>();
const paymentHelper = dataTableColumnHelper<PaymentRow>();
const supplierPaymentHelper = dataTableColumnHelper<SupplierPaymentRow>();

const invoiceColumns = invoiceHelper.columns([
  invoiceHelper.accessor("invoice_number", { header: "Invoice", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  invoiceHelper.accessor("customer_name", { header: "Customer" }),
  invoiceHelper.accessor("order_number", { header: "Sales order" }),
  invoiceHelper.accessor((row) => statusLabel(row), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  invoiceHelper.accessor("invoice_date", { header: "Date", cell: (info) => formatDate(info.getValue(), "short") }),
  invoiceHelper.accessor("due_date", { header: "Due", cell: (info) => formatDate(info.getValue(), "short") }),
  invoiceHelper.accessor((row) => Number(row.total_amount), { id: "total", header: "Total", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
  invoiceHelper.accessor((row) => Number(row.outstanding_amount), { id: "outstanding", header: "Outstanding", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
]);

const billColumns = billHelper.columns([
  billHelper.accessor("bill_number", { header: "Bill", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  billHelper.accessor("supplier_name", { header: "Supplier" }),
  billHelper.accessor("supplier_invoice_reference", { header: "Supplier ref.", cell: (info) => info.getValue() || "—" }),
  billHelper.accessor((row) => statusLabel(row), { id: "status", header: "Status", cell: (info) => <StatusBadge status={info.getValue()} />, filterFn: "equalsString" }),
  billHelper.accessor("bill_date", { header: "Date", cell: (info) => formatDate(info.getValue(), "short") }),
  billHelper.accessor("due_date", { header: "Due", cell: (info) => formatDate(info.getValue(), "short") }),
  billHelper.accessor((row) => Number(row.total_amount), { id: "total", header: "Total", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
  billHelper.accessor((row) => Number(row.outstanding_amount), { id: "outstanding", header: "Outstanding", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
]);

const paymentColumns = paymentHelper.columns([
  paymentHelper.accessor("payment_date", { header: "Date", cell: (info) => formatDate(info.getValue(), "short") }),
  paymentHelper.accessor("document_number", { header: "Invoice", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  paymentHelper.accessor("party", { header: "Customer" }),
  paymentHelper.accessor("reference", { header: "Reference", cell: (info) => info.getValue() || "—" }),
  paymentHelper.accessor((row) => Number(row.amount), { id: "amount", header: "Amount", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
]);

const supplierPaymentColumns = supplierPaymentHelper.columns([
  supplierPaymentHelper.accessor("payment_date", { header: "Date", cell: (info) => formatDate(info.getValue(), "short") }),
  supplierPaymentHelper.accessor("document_number", { header: "Bill", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  supplierPaymentHelper.accessor("party", { header: "Supplier" }),
  supplierPaymentHelper.accessor("reference", { header: "Reference", cell: (info) => info.getValue() || "—" }),
  supplierPaymentHelper.accessor((row) => Number(row.amount), { id: "amount", header: "Amount", cell: (info) => formatCurrency(info.getValue()), meta: { align: "right" } }),
]);

const statusFilter = {
  columnId: "status",
  label: "Status",
  options: [...DOCUMENT_STATUSES.map((value) => humanize(value)), "Overdue"].map((label) => ({ value: label, label })),
};

type AccountingTab = "invoices" | "payments" | "bills" | "supplier-payments";

export function AccountingView() {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const firstTab = (["invoices", "bills", "payments", "supplier-payments"] as const).find((tab) =>
    can({ invoices: "invoices:read", bills: "supplier_bills:read", payments: "payments:read", "supplier-payments": "supplier_payments:read" }[tab]),
  );
  const [tab, setTab] = useState<AccountingTab>(firstTab ?? "invoices");
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<string | null>(null);
  const [selectedBillId, setSelectedBillId] = useState<string | null>(null);
  const [recordingBill, setRecordingBill] = useState(false);

  const invoicesQuery = useInvoices();
  const billsQuery = useSupplierBills();
  const paymentsQuery = usePayments();
  const supplierPaymentsQuery = useSupplierPayments();
  const customersQuery = useCustomers();
  const suppliersQuery = useSuppliers();
  const salesOrdersQuery = useSalesOrders();
  const purchaseOrdersQuery = usePurchaseOrders();
  const receiptsQuery = useGoodsReceipts();
  const productsQuery = useProducts();

  const customerNames = useMemo(() => new Map((customersQuery.data ?? []).map((row) => [row.id, row.name])), [customersQuery.data]);
  const supplierNames = useMemo(() => new Map((suppliersQuery.data ?? []).map((row) => [row.id, row.name])), [suppliersQuery.data]);
  const orderNumbers = useMemo(() => new Map((salesOrdersQuery.data ?? []).map((row) => [row.id, row.order_number])), [salesOrdersQuery.data]);

  const invoices = useMemo<InvoiceRow[]>(
    () =>
      (invoicesQuery.data ?? []).map((row) => ({
        ...row,
        customer_name: customerNames.get(row.customer_id) ?? "Customer",
        order_number: orderNumbers.get(row.sales_order_id) ?? "—",
        overdue: isOverdue(row),
      })),
    [invoicesQuery.data, customerNames, orderNumbers],
  );
  const bills = useMemo<BillRow[]>(
    () =>
      (billsQuery.data ?? []).map((row) => ({
        ...row,
        supplier_name: supplierNames.get(row.supplier_id) ?? "Supplier",
        overdue: isOverdue(row),
      })),
    [billsQuery.data, supplierNames],
  );
  const invoiceById = useMemo(() => new Map(invoices.map((row) => [row.id, row])), [invoices]);
  const billById = useMemo(() => new Map(bills.map((row) => [row.id, row])), [bills]);
  const payments = useMemo<PaymentRow[]>(
    () =>
      (paymentsQuery.data ?? []).map((row) => ({
        ...row,
        document_number: invoiceById.get(row.invoice_id)?.invoice_number ?? "Invoice",
        party: invoiceById.get(row.invoice_id)?.customer_name ?? "—",
      })),
    [paymentsQuery.data, invoiceById],
  );
  const supplierPayments = useMemo<SupplierPaymentRow[]>(
    () =>
      (supplierPaymentsQuery.data ?? []).map((row) => ({
        ...row,
        document_number: billById.get(row.bill_id)?.bill_number ?? "Bill",
        party: billById.get(row.bill_id)?.supplier_name ?? "—",
      })),
    [supplierPaymentsQuery.data, billById],
  );

  const openInvoices = invoices.filter((row) => OPEN_STATUSES.includes(row.status));
  const openBills = bills.filter((row) => OPEN_STATUSES.includes(row.status));
  const dueSoonLimit = addDaysIso(todayIso(), 7);

  return (
    <>
      <PageHeader
        title="Accounting"
        description="Issue customer invoices, record supplier bills and post the payments that settle them."
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Accounting" }]}
        actions={
          can("supplier_bills:create") ? (
            <Button onClick={() => setRecordingBill(true)}><Plus aria-hidden /> Record supplier bill</Button>
          ) : null
        }
      />
      <RequirePermission any={["invoices:read", "supplier_bills:read", "payments:read", "supplier_payments:read"]}>
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {can("invoices:read") ? (
            <>
              <StatCard label="Receivables outstanding" value={formatCurrency(sumMoney(openInvoices.map((row) => row.outstanding_amount)))} icon={HandCoins} />
              <StatCard label="Overdue invoices" value={String(openInvoices.filter((row) => row.overdue).length)} icon={AlertTriangle} />
            </>
          ) : null}
          {can("supplier_bills:read") ? (
            <>
              <StatCard label="Payables outstanding" value={formatCurrency(sumMoney(openBills.map((row) => row.outstanding_amount)))} icon={Wallet} />
              <StatCard label="Bills due within 7 days" value={String(openBills.filter((row) => row.due_date <= dueSoonLimit).length)} icon={Receipt} />
            </>
          ) : null}
        </div>
        <Tabs value={tab} onValueChange={(value) => setTab(value as AccountingTab)}>
          <TabsList aria-label="Accounting records">
            {can("invoices:read") ? <TabsTrigger value="invoices">Invoices <span className="text-xs text-muted-foreground">{invoices.length}</span></TabsTrigger> : null}
            {can("payments:read") ? <TabsTrigger value="payments">Customer payments</TabsTrigger> : null}
            {can("supplier_bills:read") ? <TabsTrigger value="bills">Supplier bills <span className="text-xs text-muted-foreground">{bills.length}</span></TabsTrigger> : null}
            {can("supplier_payments:read") ? <TabsTrigger value="supplier-payments">Supplier payments</TabsTrigger> : null}
          </TabsList>
          <TabsContent value="invoices">
            <DataTable
              label="Customer invoices"
              columns={invoiceColumns}
              data={invoices}
              isLoading={invoicesQuery.isPending}
              error={invoicesQuery.error}
              onRetry={() => void invoicesQuery.refetch()}
              searchPlaceholder="Search invoices or customers…"
              filters={[statusFilter]}
              initialSorting={[{ id: "invoice_date", desc: true }]}
              onRowClick={(row) => setSelectedInvoiceId(row.id)}
              getRowLabel={(row) => row.invoice_number}
              toolbarActions={
                <Button variant="outline" size="sm" disabled={!invoices.length} onClick={() => downloadCsv("invoices", [
                  { header: "Invoice", value: (row: InvoiceRow) => row.invoice_number },
                  { header: "Customer", value: (row) => row.customer_name },
                  { header: "Sales order", value: (row) => row.order_number },
                  { header: "Status", value: (row) => statusLabel(row) },
                  { header: "Invoice date", value: (row) => row.invoice_date },
                  { header: "Due date", value: (row) => row.due_date },
                  { header: "Total", value: (row) => row.total_amount },
                  { header: "Paid", value: (row) => row.amount_paid },
                  { header: "Outstanding", value: (row) => row.outstanding_amount },
                ], invoices)}><Download aria-hidden /> Export</Button>
              }
              emptyState={<EmptyState icon={FileText} title="No invoices yet" description="Invoices are created from confirmed sales orders in Sales." />}
            />
          </TabsContent>
          <TabsContent value="payments">
            <DataTable
              label="Customer payments"
              columns={paymentColumns}
              data={payments}
              isLoading={paymentsQuery.isPending}
              error={paymentsQuery.error}
              onRetry={() => void paymentsQuery.refetch()}
              searchPlaceholder="Search payments…"
              initialSorting={[{ id: "payment_date", desc: true }]}
              onRowClick={can("invoices:read") ? (row) => setSelectedInvoiceId(row.invoice_id) : undefined}
              getRowLabel={(row) => `${row.document_number} payment`}
              toolbarActions={
                <Button variant="outline" size="sm" disabled={!payments.length} onClick={() => downloadCsv("customer-payments", [
                  { header: "Date", value: (row: PaymentRow) => row.payment_date },
                  { header: "Invoice", value: (row) => row.document_number },
                  { header: "Customer", value: (row) => row.party },
                  { header: "Reference", value: (row) => row.reference },
                  { header: "Amount", value: (row) => row.amount },
                ], payments)}><Download aria-hidden /> Export</Button>
              }
              emptyState={<EmptyState icon={Banknote} title="No customer payments yet" description="Payments recorded against issued invoices appear here." />}
            />
          </TabsContent>
          <TabsContent value="bills">
            <DataTable
              label="Supplier bills"
              columns={billColumns}
              data={bills}
              isLoading={billsQuery.isPending}
              error={billsQuery.error}
              onRetry={() => void billsQuery.refetch()}
              searchPlaceholder="Search bills, suppliers or references…"
              filters={[statusFilter]}
              initialSorting={[{ id: "bill_date", desc: true }]}
              onRowClick={(row) => setSelectedBillId(row.id)}
              getRowLabel={(row) => row.bill_number}
              toolbarActions={
                <Button variant="outline" size="sm" disabled={!bills.length} onClick={() => downloadCsv("supplier-bills", [
                  { header: "Bill", value: (row: BillRow) => row.bill_number },
                  { header: "Supplier", value: (row) => row.supplier_name },
                  { header: "Supplier reference", value: (row) => row.supplier_invoice_reference },
                  { header: "Status", value: (row) => statusLabel(row) },
                  { header: "Bill date", value: (row) => row.bill_date },
                  { header: "Due date", value: (row) => row.due_date },
                  { header: "Total", value: (row) => row.total_amount },
                  { header: "Paid", value: (row) => row.amount_paid },
                  { header: "Outstanding", value: (row) => row.outstanding_amount },
                ], bills)}><Download aria-hidden /> Export</Button>
              }
              emptyState={<EmptyState icon={Receipt} title="No supplier bills yet" description="Record a bill when a supplier invoices you, usually after goods are received." />}
            />
          </TabsContent>
          <TabsContent value="supplier-payments">
            <DataTable
              label="Supplier payments"
              columns={supplierPaymentColumns}
              data={supplierPayments}
              isLoading={supplierPaymentsQuery.isPending}
              error={supplierPaymentsQuery.error}
              onRetry={() => void supplierPaymentsQuery.refetch()}
              searchPlaceholder="Search payments…"
              initialSorting={[{ id: "payment_date", desc: true }]}
              onRowClick={can("supplier_bills:read") ? (row) => setSelectedBillId(row.bill_id) : undefined}
              getRowLabel={(row) => `${row.document_number} payment`}
              toolbarActions={
                <Button variant="outline" size="sm" disabled={!supplierPayments.length} onClick={() => downloadCsv("supplier-payments", [
                  { header: "Date", value: (row: SupplierPaymentRow) => row.payment_date },
                  { header: "Bill", value: (row) => row.document_number },
                  { header: "Supplier", value: (row) => row.party },
                  { header: "Reference", value: (row) => row.reference },
                  { header: "Amount", value: (row) => row.amount },
                ], supplierPayments)}><Download aria-hidden /> Export</Button>
              }
              emptyState={<EmptyState icon={Wallet} title="No supplier payments yet" description="Payments made against issued supplier bills appear here." />}
            />
          </TabsContent>
        </Tabs>
      </RequirePermission>

      <InvoiceDetail invoice={selectedInvoiceId ? invoiceById.get(selectedInvoiceId) ?? null : null} onClose={() => setSelectedInvoiceId(null)} />
      <BillDetail
        bill={selectedBillId ? billById.get(selectedBillId) ?? null : null}
        purchaseOrderNumber={(id) => purchaseOrdersQuery.data?.find((row) => row.id === id)?.order_number}
        receiptNumber={(id) => receiptsQuery.data?.find((row) => row.id === id)?.receipt_number}
        onClose={() => setSelectedBillId(null)}
      />
      {recordingBill ? (
        <BillFormDialog
          open={recordingBill}
          suppliers={suppliersQuery.data ?? []}
          purchaseOrders={purchaseOrdersQuery.data ?? []}
          receipts={receiptsQuery.data ?? []}
          products={productsQuery.data ?? []}
          onOpenChange={setRecordingBill}
          onSaved={(bill) => {
            void invalidate(keys.supplierBills);
            toast.success("Draft bill recorded", { description: `${bill.bill_number} — issue it when it is ready to pay.` });
            setRecordingBill(false);
            setTab("bills");
            setSelectedBillId(bill.id);
          }}
        />
      ) : null}
    </>
  );
}

function PaymentHistory({ rows, loading }: { rows: { id: string; payment_date: string; amount: string; reference: string | null; created_at: string }[] | undefined; loading: boolean }) {
  return (
    <section className="mt-6">
      <h3 className="mb-2 text-sm font-semibold">Payments</h3>
      {loading ? (
        <p className="text-sm text-muted-foreground">Loading payments…</p>
      ) : !rows?.length ? (
        <p className="text-sm text-muted-foreground">No payments recorded.</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border text-sm">
          {rows.map((row) => (
            <li key={row.id} className="flex justify-between gap-3 px-3 py-2">
              <span>
                <span className="font-medium">{formatDate(row.payment_date)}</span>
                {row.reference ? <span className="text-muted-foreground"> · {row.reference}</span> : null}
              </span>
              <span className="tabular-nums font-medium">{formatMoney(row.amount)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function InvoiceDetail({ invoice, onClose }: { invoice: InvoiceRow | null; onClose: () => void }) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [confirm, setConfirm] = useState<"issue" | "cancel" | null>(null);
  const [paying, setPaying] = useState(false);
  const paymentsQuery = useQuery({
    queryKey: [...keys.payments, "invoice", invoice?.id],
    queryFn: () => apiFetch<Payment[]>(`invoices/${invoice?.id}/payments`, { cache: "no-store" }),
    enabled: Boolean(invoice) && can("payments:read"),
  });

  async function transition(action: "issue" | "cancel") {
    if (!invoice) return;
    const ok = await run(() => apiFetch(`invoices/${invoice.id}/${action}`, { method: "POST" }), {
      success: action === "issue" ? "Invoice issued" : "Invoice cancelled",
      description: invoice.invoice_number,
      error: `The invoice could not be ${action === "issue" ? "issued" : "cancelled"}`,
    });
    if (!ok) throw new Error("not changed");
    await invalidate(keys.invoices, keys.dashboard, keys.reports);
  }

  const payable = invoice && OPEN_STATUSES.includes(invoice.status) && Number(invoice.outstanding_amount) > 0;
  const cancellable = invoice && (invoice.status === "draft" || invoice.status === "issued") && Number(invoice.amount_paid) === 0;

  return (
    <>
      <DetailPanel
        open={invoice !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={invoice?.invoice_number ?? "Invoice"}
        description={invoice?.customer_name}
        meta={invoice ? <StatusBadge status={statusLabel(invoice)} /> : null}
        footer={
          invoice ? (
            <>
              {cancellable && can("invoices:cancel") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirm("cancel")}>Cancel invoice</Button>
              ) : null}
              {invoice.status === "draft" && can("invoices:issue") ? <Button disabled={busy} onClick={() => setConfirm("issue")}>Issue invoice</Button> : null}
              {payable && can("payments:create") ? <Button onClick={() => setPaying(true)}><Banknote aria-hidden /> Record payment</Button> : null}
            </>
          ) : null
        }
      >
        {invoice ? (
          <>
            <DetailList items={[
              { label: "Customer", value: invoice.customer_name },
              { label: "Sales order", value: invoice.order_number },
              { label: "Invoice date", value: formatDate(invoice.invoice_date) },
              { label: "Due date", value: formatDate(invoice.due_date) },
              { label: "Total", value: formatMoney(invoice.total_amount) },
              { label: "Paid", value: formatMoney(invoice.amount_paid) },
              { label: "Outstanding", value: <span className="font-semibold">{formatMoney(invoice.outstanding_amount)}</span> },
              { label: "Created", value: formatDateTime(invoice.created_at) },
            ]} />
            <DocumentLines
              rows={invoice.lines}
              rowKey={(line) => String(line.line_number)}
              columns={[
                { header: "Product", cell: (line: InvoiceLine) => `${line.sku} · ${line.product_name}` },
                { header: "Qty", cell: (line) => formatQuantity(line.quantity), align: "right" },
                { header: "Unit price", cell: (line) => formatMoney(line.unit_price), align: "right" },
                { header: "Total", cell: (line) => <span className="font-medium">{formatMoney(line.line_total)}</span>, align: "right" },
              ]}
            />
            {can("payments:read") ? <PaymentHistory rows={paymentsQuery.data} loading={paymentsQuery.isPending} /> : null}
          </>
        ) : null}
      </DetailPanel>
      <ConfirmDialog
        open={confirm !== null}
        onOpenChange={(open) => (open ? undefined : setConfirm(null))}
        title={confirm === "issue" ? `Issue ${invoice?.invoice_number}?` : `Cancel ${invoice?.invoice_number}?`}
        description={
          confirm === "issue"
            ? "The invoice becomes final: its lines can no longer change and it counts towards receivables."
            : "The invoice is voided and no longer counts towards receivables. This cannot be undone."
        }
        confirmLabel={confirm === "issue" ? "Issue invoice" : "Cancel invoice"}
        destructive={confirm === "cancel"}
        onConfirm={() => transition(confirm ?? "issue")}
      />
      {invoice && paying ? (
        <PaymentDialog<Payment>
          open={paying}
          title="Record customer payment"
          documentNumber={invoice.invoice_number}
          outstanding={invoice.outstanding_amount}
          path={`invoices/${invoice.id}/payments`}
          onOpenChange={setPaying}
          onSaved={(payment) => {
            void invalidate(keys.invoices, keys.payments, keys.dashboard, keys.reports);
            toast.success("Payment recorded", { description: `${formatMoney(payment.amount)} against ${invoice.invoice_number}` });
            setPaying(false);
          }}
        />
      ) : null}
    </>
  );
}

function BillDetail({
  bill,
  purchaseOrderNumber,
  receiptNumber,
  onClose,
}: {
  bill: BillRow | null;
  purchaseOrderNumber: (id: string) => string | undefined;
  receiptNumber: (id: string) => string | undefined;
  onClose: () => void;
}) {
  const { can } = useAuth();
  const invalidate = useInvalidate();
  const { busy, run } = useAction();
  const [confirm, setConfirm] = useState<"issue" | "cancel" | null>(null);
  const [paying, setPaying] = useState(false);
  const paymentsQuery = useQuery({
    queryKey: [...keys.supplierPayments, "bill", bill?.id],
    queryFn: () => apiFetch<SupplierPayment[]>(`supplier-bills/${bill?.id}/payments`, { cache: "no-store" }),
    enabled: Boolean(bill) && can("supplier_payments:read"),
  });

  async function transition(action: "issue" | "cancel") {
    if (!bill) return;
    const ok = await run(() => apiFetch(`supplier-bills/${bill.id}/${action}`, { method: "POST" }), {
      success: action === "issue" ? "Bill issued" : "Bill cancelled",
      description: bill.bill_number,
      error: `The bill could not be ${action === "issue" ? "issued" : "cancelled"}`,
    });
    if (!ok) throw new Error("not changed");
    await invalidate(keys.supplierBills, keys.dashboard, keys.reports);
  }

  const payable = bill && OPEN_STATUSES.includes(bill.status) && Number(bill.outstanding_amount) > 0;
  const cancellable = bill && (bill.status === "draft" || bill.status === "issued") && Number(bill.amount_paid) === 0;

  return (
    <>
      <DetailPanel
        open={bill !== null}
        onOpenChange={(open) => (open ? undefined : onClose())}
        title={bill?.bill_number ?? "Supplier bill"}
        description={bill?.supplier_name}
        meta={bill ? <StatusBadge status={statusLabel(bill)} /> : null}
        footer={
          bill ? (
            <>
              {cancellable && can("supplier_bills:cancel") ? (
                <Button variant="outline" className="text-danger hover:bg-danger-soft" disabled={busy} onClick={() => setConfirm("cancel")}>Cancel bill</Button>
              ) : null}
              {bill.status === "draft" && can("supplier_bills:issue") ? <Button disabled={busy} onClick={() => setConfirm("issue")}>Issue bill</Button> : null}
              {payable && can("supplier_payments:create") ? <Button onClick={() => setPaying(true)}><Banknote aria-hidden /> Record payment</Button> : null}
            </>
          ) : null
        }
      >
        {bill ? (
          <>
            <DetailList items={[
              { label: "Supplier", value: bill.supplier_name },
              { label: "Supplier reference", value: bill.supplier_invoice_reference || "—" },
              { label: "Purchase order", value: bill.purchase_order_id ? purchaseOrderNumber(bill.purchase_order_id) ?? "Linked" : "—" },
              { label: "Goods receipt", value: bill.goods_receipt_id ? receiptNumber(bill.goods_receipt_id) ?? "Linked" : "—" },
              { label: "Bill date", value: formatDate(bill.bill_date) },
              { label: "Due date", value: formatDate(bill.due_date) },
              { label: "Total", value: formatMoney(bill.total_amount) },
              { label: "Paid", value: formatMoney(bill.amount_paid) },
              { label: "Outstanding", value: <span className="font-semibold">{formatMoney(bill.outstanding_amount)}</span> },
            ]} />
            <DocumentLines
              rows={bill.lines}
              rowKey={(line) => String(line.line_number)}
              columns={[
                { header: "Description", cell: (line: SupplierBillLine) => line.description },
                { header: "Qty", cell: (line) => formatQuantity(line.quantity), align: "right" },
                { header: "Unit price", cell: (line) => formatMoney(line.unit_price), align: "right" },
                { header: "Total", cell: (line) => <span className="font-medium">{formatMoney(line.line_total)}</span>, align: "right" },
              ]}
            />
            {can("supplier_payments:read") ? <PaymentHistory rows={paymentsQuery.data} loading={paymentsQuery.isPending} /> : null}
          </>
        ) : null}
      </DetailPanel>
      <ConfirmDialog
        open={confirm !== null}
        onOpenChange={(open) => (open ? undefined : setConfirm(null))}
        title={confirm === "issue" ? `Issue ${bill?.bill_number}?` : `Cancel ${bill?.bill_number}?`}
        description={
          confirm === "issue"
            ? "The bill becomes final and counts towards payables, ready to be paid."
            : "The bill is voided and no longer counts towards payables. This cannot be undone."
        }
        confirmLabel={confirm === "issue" ? "Issue bill" : "Cancel bill"}
        destructive={confirm === "cancel"}
        onConfirm={() => transition(confirm ?? "issue")}
      />
      {bill && paying ? (
        <PaymentDialog<SupplierPayment>
          open={paying}
          title="Record supplier payment"
          documentNumber={bill.bill_number}
          outstanding={bill.outstanding_amount}
          path={`supplier-bills/${bill.id}/payments`}
          onOpenChange={setPaying}
          onSaved={(payment) => {
            void invalidate(keys.supplierBills, keys.supplierPayments, keys.dashboard, keys.reports);
            toast.success("Payment recorded", { description: `${formatMoney(payment.amount)} against ${bill.bill_number}` });
            setPaying(false);
          }}
        />
      ) : null}
    </>
  );
}
