"use client";

import { AlertTriangle, Boxes, Download, FileText, HandCoins, PackageX, Receipt, ShoppingCart, TrendingUp, Truck, Wallet } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/shared/auth-provider";
import { DateRangeFilter, rangeForPreset, type DateRange } from "@/components/shared/date-range-filter";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { RequirePermission } from "@/components/shared/require-permission";
import { StatCard, StatCardSkeleton } from "@/components/shared/stat-card";
import { StatusBadge } from "@/components/shared/status-badge";
import { DataTable } from "@/components/tables/data-table";
import { dataTableColumnHelper } from "@/components/tables/table-features";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useInventoryReport, useReport } from "@/lib/api/resources";
import type { BalanceReport, InventoryReport, PurchasesReport, SalesReport } from "@/lib/api/types";
import { downloadCsv, formatCurrency, formatDate, formatQuantity } from "@/lib/utils";

export const REPORT_PERMISSIONS = [
  "reports:sales:read",
  "reports:purchases:read",
  "reports:receivables:read",
  "reports:payables:read",
  "reports:inventory:read",
];

type SalesDay = SalesReport["by_date"][number];
type PurchasesDay = PurchasesReport["by_date"][number];
type StockItem = InventoryReport["stock_items"][number];
type Movement = InventoryReport["movements"][number];

const salesHelper = dataTableColumnHelper<SalesDay>();
const purchasesHelper = dataTableColumnHelper<PurchasesDay>();
const stockHelper = dataTableColumnHelper<StockItem>();
const movementHelper = dataTableColumnHelper<Movement>();

const money = (value: string | number) => formatCurrency(Number(value));

const salesColumns = salesHelper.columns([
  salesHelper.accessor("date", { header: "Date", cell: (info) => formatDate(info.getValue()) }),
  salesHelper.accessor("fulfilled_order_count", { header: "Orders fulfilled", meta: { align: "right" } }),
  salesHelper.accessor((row) => Number(row.fulfilled_order_revenue), { id: "revenue", header: "Revenue", cell: (info) => money(info.getValue()), meta: { align: "right" } }),
  salesHelper.accessor("invoice_count", { header: "Invoices", meta: { align: "right" } }),
  salesHelper.accessor((row) => Number(row.invoice_total), { id: "invoice_total", header: "Invoiced", cell: (info) => money(info.getValue()), meta: { align: "right" } }),
]);

const purchasesColumns = purchasesHelper.columns([
  purchasesHelper.accessor("date", { header: "Date", cell: (info) => formatDate(info.getValue()) }),
  purchasesHelper.accessor("purchase_order_count", { header: "Purchase orders", meta: { align: "right" } }),
  purchasesHelper.accessor((row) => Number(row.purchase_order_total), { id: "po_total", header: "Ordered", cell: (info) => money(info.getValue()), meta: { align: "right" } }),
  purchasesHelper.accessor("supplier_bill_count", { header: "Bills", meta: { align: "right" } }),
  purchasesHelper.accessor((row) => Number(row.supplier_bill_total), { id: "bill_total", header: "Billed", cell: (info) => money(info.getValue()), meta: { align: "right" } }),
]);

const stockColumns = stockHelper.columns([
  stockHelper.accessor("sku", { header: "SKU", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  stockHelper.accessor("name", { header: "Product" }),
  stockHelper.accessor((row) => Number(row.quantity), { id: "quantity", header: "On hand", cell: (info) => `${formatQuantity(info.getValue())} ${info.row.original.unit_code}`, meta: { align: "right" } }),
  stockHelper.accessor((row) => (row.reorder_level === null ? -1 : Number(row.reorder_level)), { id: "reorder", header: "Reorder at", cell: (info) => (info.getValue() < 0 ? "—" : formatQuantity(info.getValue())), meta: { align: "right" } }),
  stockHelper.accessor((row) => (Number(row.quantity) <= 0 ? "Out of stock" : row.is_low_stock ? "Low stock" : "In stock"), {
    id: "level",
    header: "Level",
    cell: (info) => <StatusBadge status={info.getValue()} />,
    filterFn: "equalsString",
  }),
]);

const movementColumns = movementHelper.columns([
  movementHelper.accessor("sku", { header: "SKU", cell: (info) => <span className="font-medium text-foreground">{info.getValue()}</span> }),
  movementHelper.accessor("name", { header: "Product" }),
  movementHelper.accessor((row) => Number(row.stock_in_quantity), { id: "in", header: "Stock in", cell: (info) => formatQuantity(info.getValue()), meta: { align: "right" } }),
  movementHelper.accessor((row) => Number(row.stock_out_quantity), { id: "out", header: "Stock out", cell: (info) => formatQuantity(info.getValue()), meta: { align: "right" } }),
  movementHelper.accessor((row) => Number(row.stock_in_quantity) - Number(row.stock_out_quantity), { id: "net", header: "Net change", cell: (info) => formatQuantity(info.getValue()), meta: { align: "right" } }),
  movementHelper.accessor((row) => row.stock_in_count + row.stock_out_count, { id: "count", header: "Movements", meta: { align: "right" } }),
]);

function rangeLabel(range: DateRange) {
  if (!range.start_date && !range.end_date) return "all time";
  return `${range.start_date ? formatDate(range.start_date) : "the beginning"} – ${range.end_date ? formatDate(range.end_date) : "today"}`;
}

function fileSuffix(range: DateRange) {
  return range.start_date || range.end_date ? `${range.start_date || "start"}_${range.end_date || "today"}` : "all-time";
}

function StatGrid({ loading, children }: { loading: boolean; children: React.ReactNode }) {
  return (
    <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {loading ? Array.from({ length: 4 }, (_, index) => <StatCardSkeleton key={index} />) : children}
    </div>
  );
}

type ReportTab = "sales" | "purchases" | "balances" | "inventory";

export function ReportsView() {
  const { can } = useAuth();
  const [preset, setPreset] = useState("30");
  const [range, setRange] = useState<DateRange>(() => rangeForPreset("30"));
  const tabs: { value: ReportTab; label: string; visible: boolean }[] = [
    { value: "sales", label: "Sales", visible: can("reports:sales:read") },
    { value: "purchases", label: "Purchasing", visible: can("reports:purchases:read") },
    { value: "balances", label: "Receivables & payables", visible: can("reports:receivables:read", "reports:payables:read") },
    { value: "inventory", label: "Inventory", visible: can("reports:inventory:read") },
  ];
  const [tab, setTab] = useState<ReportTab>(tabs.find((item) => item.visible)?.value ?? "sales");

  return (
    <>
      <PageHeader
        title="Reports"
        description={`Figures for ${rangeLabel(range)}, calculated from posted business records.`}
        breadcrumbs={[{ label: "Home", href: "/dashboard" }, { label: "Reports" }]}
        actions={<DateRangeFilter preset={preset} range={range} onChange={(nextPreset, nextRange) => { setPreset(nextPreset); setRange(nextRange); }} />}
      />
      <RequirePermission any={REPORT_PERMISSIONS}>
        <Tabs value={tab} onValueChange={(value) => setTab(value as ReportTab)}>
          <TabsList aria-label="Reports">
            {tabs.filter((item) => item.visible).map((item) => <TabsTrigger key={item.value} value={item.value}>{item.label}</TabsTrigger>)}
          </TabsList>
          <TabsContent value="sales"><SalesTab range={range} /></TabsContent>
          <TabsContent value="purchases"><PurchasesTab range={range} /></TabsContent>
          <TabsContent value="balances"><BalancesTab range={range} /></TabsContent>
          <TabsContent value="inventory"><InventoryTab range={range} /></TabsContent>
        </Tabs>
      </RequirePermission>
    </>
  );
}

function SalesTab({ range }: { range: DateRange }) {
  const query = useReport<SalesReport>("sales", "reports:sales:read", range);
  const report = query.data;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <StatGrid loading={query.isPending}>
        <StatCard label="Revenue (fulfilled orders)" value={money(report?.revenue ?? 0)} icon={TrendingUp} />
        <StatCard label="Orders fulfilled" value={String(report?.fulfilled_orders ?? 0)} icon={ShoppingCart} />
        <StatCard label="Invoiced" value={money(report?.invoice_total ?? 0)} icon={FileText} />
        <StatCard label="Invoices raised" value={String(report?.invoice_count ?? 0)} icon={Receipt} />
      </StatGrid>
      <DataTable
        label="Sales by day"
        columns={salesColumns}
        data={report?.by_date}
        isLoading={query.isPending}
        initialSorting={[{ id: "date", desc: true }]}
        toolbarActions={
          <Button variant="outline" size="sm" disabled={!report?.by_date.length} onClick={() => report && downloadCsv(`sales-report_${fileSuffix(range)}`, [
            { header: "Date", value: (row: SalesDay) => row.date },
            { header: "Orders fulfilled", value: (row) => row.fulfilled_order_count },
            { header: "Revenue", value: (row) => row.fulfilled_order_revenue },
            { header: "Invoices", value: (row) => row.invoice_count },
            { header: "Invoiced", value: (row) => row.invoice_total },
          ], report.by_date)}><Download aria-hidden /> Export</Button>
        }
        emptyState={<EmptyState icon={TrendingUp} title="No sales in this period" description="Fulfilled orders and invoices appear here by day." />}
      />
    </>
  );
}

function PurchasesTab({ range }: { range: DateRange }) {
  const query = useReport<PurchasesReport>("purchases", "reports:purchases:read", range);
  const report = query.data;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <StatGrid loading={query.isPending}>
        <StatCard label="Purchase order value" value={money(report?.purchase_order_total ?? 0)} icon={Truck} />
        <StatCard label="Purchase orders" value={String(report?.purchase_order_count ?? 0)} icon={ShoppingCart} />
        <StatCard label="Supplier bills" value={money(report?.supplier_bill_total ?? 0)} icon={Receipt} />
        <StatCard label="Bills recorded" value={String(report?.supplier_bill_count ?? 0)} icon={FileText} />
      </StatGrid>
      <DataTable
        label="Purchasing by day"
        columns={purchasesColumns}
        data={report?.by_date}
        isLoading={query.isPending}
        initialSorting={[{ id: "date", desc: true }]}
        toolbarActions={
          <Button variant="outline" size="sm" disabled={!report?.by_date.length} onClick={() => report && downloadCsv(`purchasing-report_${fileSuffix(range)}`, [
            { header: "Date", value: (row: PurchasesDay) => row.date },
            { header: "Purchase orders", value: (row) => row.purchase_order_count },
            { header: "Ordered", value: (row) => row.purchase_order_total },
            { header: "Bills", value: (row) => row.supplier_bill_count },
            { header: "Billed", value: (row) => row.supplier_bill_total },
          ], report.by_date)}><Download aria-hidden /> Export</Button>
        }
        emptyState={<EmptyState icon={Truck} title="No purchasing in this period" description="Purchase orders and supplier bills appear here by day." />}
      />
    </>
  );
}

function BalanceCard({ title, icon: Icon, report, loading, error, onRetry }: {
  title: string;
  icon: typeof HandCoins;
  report: BalanceReport | undefined;
  loading: boolean;
  error: unknown;
  onRetry: () => void;
}) {
  return (
    <section className="rounded-xl border border-border bg-card p-5">
      <h2 className="mb-4 flex items-center gap-2 text-base font-semibold"><Icon className="size-4 text-muted-foreground" aria-hidden /> {title}</h2>
      {error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : loading || !report ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <dl className="grid grid-cols-2 gap-4 text-sm">
          <div><dt className="text-muted-foreground">Documents</dt><dd className="text-lg font-semibold tabular-nums">{report.document_count}</dd></div>
          <div><dt className="text-muted-foreground">Total billed</dt><dd className="text-lg font-semibold tabular-nums">{money(report.invoiced)}</dd></div>
          <div><dt className="text-muted-foreground">Paid</dt><dd className="text-lg font-semibold tabular-nums">{money(report.paid)}</dd></div>
          <div><dt className="text-muted-foreground">Outstanding</dt><dd className="text-lg font-semibold tabular-nums">{money(report.outstanding)}</dd></div>
          <div className="col-span-2 flex items-center gap-2 rounded-lg bg-danger-soft/50 px-3 py-2">
            <AlertTriangle className="size-4 text-danger" aria-hidden />
            <span>Overdue</span>
            <span className="ml-auto font-semibold tabular-nums">{money(report.overdue)}</span>
          </div>
        </dl>
      )}
    </section>
  );
}

function BalancesTab({ range }: { range: DateRange }) {
  const { can } = useAuth();
  const receivables = useReport<BalanceReport>("accounts-receivable", "reports:receivables:read", range);
  const payables = useReport<BalanceReport>("accounts-payable", "reports:payables:read", range);
  const rows = [
    ...(receivables.data ? [{ name: "Accounts receivable", ...receivables.data }] : []),
    ...(payables.data ? [{ name: "Accounts payable", ...payables.data }] : []),
  ];
  return (
    <>
      <div className="mb-4 flex justify-end">
        <Button variant="outline" size="sm" disabled={!rows.length} onClick={() => downloadCsv(`balances-report_${fileSuffix(range)}`, [
          { header: "Ledger", value: (row: (typeof rows)[number]) => row.name },
          { header: "Documents", value: (row) => row.document_count },
          { header: "Total billed", value: (row) => row.invoiced },
          { header: "Paid", value: (row) => row.paid },
          { header: "Outstanding", value: (row) => row.outstanding },
          { header: "Overdue", value: (row) => row.overdue },
        ], rows)}><Download aria-hidden /> Export</Button>
      </div>
      <p className="mb-4 text-sm text-muted-foreground">Issued documents dated in the period; outstanding and overdue amounts are as of today.</p>
      <div className="grid gap-4 lg:grid-cols-2">
        {can("reports:receivables:read") ? (
          <BalanceCard title="Accounts receivable" icon={HandCoins} report={receivables.data} loading={receivables.isPending} error={receivables.error} onRetry={() => void receivables.refetch()} />
        ) : null}
        {can("reports:payables:read") ? (
          <BalanceCard title="Accounts payable" icon={Wallet} report={payables.data} loading={payables.isPending} error={payables.error} onRetry={() => void payables.refetch()} />
        ) : null}
      </div>
    </>
  );
}

function InventoryTab({ range }: { range: DateRange }) {
  const query = useInventoryReport(range);
  const report = query.data;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      <StatGrid loading={query.isPending}>
        <StatCard label="Stock-tracked products" value={String(report?.total_products ?? 0)} icon={Boxes} />
        <StatCard label="Low stock" value={String(report?.low_stock_products ?? 0)} icon={AlertTriangle} />
        <StatCard label="Out of stock" value={String(report?.out_of_stock_products ?? 0)} icon={PackageX} />
        <StatCard label="Products moved in period" value={String(report?.movements.length ?? 0)} icon={TrendingUp} />
      </StatGrid>
      <div className="grid gap-6">
        <DataTable
          label="Stock on hand (today)"
          columns={stockColumns}
          data={report?.stock_items}
          isLoading={query.isPending}
          searchPlaceholder="Search products…"
          filters={[{ columnId: "level", label: "Level", options: ["In stock", "Low stock", "Out of stock"].map((value) => ({ value, label: value })) }]}
          initialSorting={[{ id: "sku", desc: false }]}
          toolbarActions={
            <Button variant="outline" size="sm" disabled={!report?.stock_items.length} onClick={() => report && downloadCsv("stock-on-hand", [
              { header: "SKU", value: (row: StockItem) => row.sku },
              { header: "Product", value: (row) => row.name },
              { header: "Unit", value: (row) => row.unit_code },
              { header: "On hand", value: (row) => row.quantity },
              { header: "Reorder level", value: (row) => row.reorder_level },
              { header: "Low stock", value: (row) => (row.is_low_stock ? "Yes" : "No") },
            ], report.stock_items)}><Download aria-hidden /> Export stock</Button>
          }
          emptyState={<EmptyState icon={Boxes} title="No stock-tracked products" description="Active products that track stock are listed here." />}
        />
        <DataTable
          label="Stock movements in period"
          columns={movementColumns}
          data={report?.movements}
          isLoading={query.isPending}
          searchPlaceholder="Search products…"
          initialSorting={[{ id: "out", desc: true }]}
          toolbarActions={
            <Button variant="outline" size="sm" disabled={!report?.movements.length} onClick={() => report && downloadCsv(`stock-movements_${fileSuffix(range)}`, [
              { header: "SKU", value: (row: Movement) => row.sku },
              { header: "Product", value: (row) => row.name },
              { header: "Unit", value: (row) => row.unit_code },
              { header: "Stock in", value: (row) => row.stock_in_quantity },
              { header: "Stock out", value: (row) => row.stock_out_quantity },
              { header: "Stock in count", value: (row) => row.stock_in_count },
              { header: "Stock out count", value: (row) => row.stock_out_count },
            ], report.movements)}><Download aria-hidden /> Export movements</Button>
          }
          emptyState={<EmptyState icon={TrendingUp} title="No stock movements in this period" />}
        />
      </div>
    </>
  );
}
